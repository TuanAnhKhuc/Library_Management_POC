import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class ItemType(str, enum.Enum):
    book = "book"
    thesis = "thesis"
    paper = "paper"


class CopyStatus(str, enum.Enum):
    available = "available"
    borrowed = "borrowed"
    lost = "lost"
    damaged = "damaged"
    reserved = "reserved"
    # Đang giữ riêng cho người đầu hàng đợi đặt trước đến lấy — khác với
    # "reserved" (hold tạm trong lúc phiếu mượn chờ duyệt). Chỉ hệ thống mới
    # được chuyển sang trạng thái này (services/reservations.py), không cho
    # staff tự set tay. Xem Architecture wiki mục thiết kế reservation.
    on_hold = "on_hold"


class Author(Base):
    __tablename__ = "authors"
    __table_args__ = (
        # Trùng với migration raw SQL 91c586bf7123 — khai báo lại ở đây để
        # alembic autogenerate "thấy" index này trong ORM metadata, không còn
        # tự đề xuất DROP nhầm mỗi lần tạo migration mới.
        Index(
            "ix_authors_name_normalized_trgm",
            "name_normalized",
            postgresql_using="gin",
            postgresql_ops={"name_normalized": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_normalized: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    item_links: Mapped[list["ItemAuthor"]] = relationship(
        back_populates="author", cascade="all, delete-orphan"
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    item_links: Mapped[list["ItemCategory"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint(
            "published_year IS NULL OR (published_year BETWEEN 1000 AND 2100)",
            name="ck_items_published_year_range",
        ),
        # Trùng với migration raw SQL 91c586bf7123 — xem comment ở Author phía trên.
        Index(
            "ix_items_title_trgm",
            text("lower(immutable_unaccent(title)) gin_trgm_ops"),
            postgresql_using="gin",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[ItemType] = mapped_column(
        Enum(ItemType, name="item_type", native_enum=False, create_constraint=True, length=20),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(500), nullable=True)
    isbn: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    doi: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str | None] = mapped_column(String(50), nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    author_links: Mapped[list["ItemAuthor"]] = relationship(
        back_populates="item", cascade="all, delete-orphan", order_by="ItemAuthor.author_order"
    )
    category_links: Mapped[list["ItemCategory"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )
    copies: Mapped[list["Copy"]] = relationship(back_populates="item", cascade="all, delete-orphan")
    digital_resources: Mapped[list["DigitalResource"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )

    @property
    def authors(self) -> list["Author"]:
        return [link.author for link in sorted(self.author_links, key=lambda l: l.author_order)]

    @property
    def categories(self) -> list["Category"]:
        return [link.category for link in self.category_links]


class ItemAuthor(Base):
    __tablename__ = "item_authors"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("authors.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    author_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    item: Mapped["Item"] = relationship(back_populates="author_links")
    author: Mapped["Author"] = relationship(back_populates="item_links")


class ItemCategory(Base):
    __tablename__ = "item_categories"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True, index=True
    )

    item: Mapped["Item"] = relationship(back_populates="category_links")
    category: Mapped["Category"] = relationship(back_populates="item_links")


class Copy(Base):
    __tablename__ = "copies"
    __table_args__ = (
        # Trùng với migration raw SQL 91c586bf7123 — xem comment ở Author phía trên.
        Index(
            "ix_copies_item_available",
            "item_id",
            postgresql_where=text("status = 'available'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    barcode: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    shelf_location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[CopyStatus] = mapped_column(
        Enum(CopyStatus, name="copy_status", native_enum=False, create_constraint=True, length=20),
        default=CopyStatus.available,
        nullable=False,
    )
    acquired_at: Mapped[date | None] = mapped_column(nullable=True)

    item: Mapped["Item"] = relationship(back_populates="copies")
    loans: Mapped[list["Loan"]] = relationship(back_populates="copy")  # noqa: F821


class DigitalResource(Base):
    __tablename__ = "digital_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    item: Mapped["Item"] = relationship(back_populates="digital_resources")
