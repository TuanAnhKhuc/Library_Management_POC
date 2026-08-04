"""Sinh sơ đồ ERD dạng Mermaid từ SQLAlchemy metadata — không cần cài thêm
dependency hay kết nối DB, chỉ đọc trực tiếp từ model đã import.

Usage: python -m scripts.generate_erd > erd.mmd
"""

from app.core.db import Base
from app.models import *  # noqa: F401,F403  (đăng ký toàn bộ model vào Base.metadata)


def _column_line(column) -> str:
    type_name = column.type.__class__.__name__
    tags = []
    if column.primary_key:
        tags.append("PK")
    if column.foreign_keys:
        tags.append("FK")
    tag_str = f" {','.join(tags)}" if tags else ""
    return f"        {type_name} {column.name}{tag_str}"


def main() -> None:
    print("erDiagram")
    for table in Base.metadata.sorted_tables:
        print(f"    {table.name} {{")
        for column in table.columns:
            print(_column_line(column))
        print("    }")

    seen = set()
    for table in Base.metadata.sorted_tables:
        for fk in table.foreign_keys:
            parent = fk.column.table.name
            child = table.name
            key = (parent, child, fk.parent.name)
            if key in seen:
                continue
            seen.add(key)
            print(f'    {parent} ||--o{{ {child} : "{fk.parent.name}"')


if __name__ == "__main__":
    main()
