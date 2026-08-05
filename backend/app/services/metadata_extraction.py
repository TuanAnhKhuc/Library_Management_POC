import io
import re
from dataclasses import dataclass, field

import httpx
import pytesseract
from pdf2image import convert_from_bytes
from pypdf import PdfReader
from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.catalog import Author
from app.models.user import User
from app.services.audit import log_action
from app.services.authors import get_or_create_author
from app.services.text_normalize import normalize_vi

# Chỉ cần chuỗi bắt đầu "10." — đúng chuẩn DOI (Digital Object Identifier),
# dừng ở khoảng trắng/ngoặc/nháy kế tiếp.
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>)]+")
# Bắt gần đúng 1 dãy 10-13 chữ số (có thể ngăn cách bằng - hoặc khoảng
# trắng, ký tự cuối ISBN-10 có thể là X) — lọc lại độ dài chính xác sau khi
# bỏ dấu ngăn cách, không cần regex hoàn hảo vì có Open Library xác minh lại.
_ISBN_CANDIDATE_RE = re.compile(r"(?:97[89][-\s]?)?(?:\d[-\s]?){9,12}[\dXx]")

# rapidfuzz trả điểm giống nhau 0-100 — 85 là ngưỡng tương đối chặt, chấp
# nhận lệch vài ký tự do OCR/khác cách viết hoa nhưng không khớp nhầm 2 tên
# thật sự khác nhau.
_FUZZY_MATCH_THRESHOLD = 85

_XML_TAG_RE = re.compile(r"<[^>]+>")


class MetadataExtractionError(Exception):
    pass


@dataclass
class ExtractedMetadata:
    title: str | None = None
    isbn: str | None = None
    doi: str | None = None
    publisher: str | None = None
    published_year: int | None = None
    abstract: str | None = None
    matched_author_ids: list[int] = field(default_factory=list)
    suggested_author_names: list[str] = field(default_factory=list)
    # Tác giả được TỰ ĐỘNG TẠO mới (chỉ xảy ra khi source == "doi_lookup") —
    # rỗng cho mọi nguồn khác.
    created_author_names: list[str] = field(default_factory=list)
    # "doi_lookup" | "isbn_lookup" | "pdf_metadata" | "ocr_fallback" — frontend
    # dùng để báo độ tin cậy (2 cái sau nên nhắc admin kiểm tra kỹ hơn).
    source: str = "pdf_metadata"


def _read_pdf_text_and_meta(data: bytes, max_pages: int) -> tuple[str, dict]:
    reader = PdfReader(io.BytesIO(data))
    pages_text = [page.extract_text() or "" for page in reader.pages[:max_pages]]
    text = "\n".join(pages_text)

    meta = reader.metadata
    published_year = None
    if meta is not None and meta.creation_date is not None:
        published_year = meta.creation_date.year

    return text, {
        "title": (meta.title if meta else None) or None,
        "author": (meta.author if meta else None) or None,
        "published_year": published_year,
    }


def _ocr_pdf(data: bytes, max_pages: int) -> str:
    """OCR fallback cho PDF scan (không có text layer). Chỉ hỗ trợ tiếng Anh
    (lang="eng") trong lượt này — TODO cố ý: thêm "vie" khi cần OCR tiếng
    Việt, xem Containerfile."""
    images = convert_from_bytes(data, first_page=1, last_page=max_pages)
    texts = [pytesseract.image_to_string(img, lang="eng") for img in images]
    return "\n".join(texts)


def find_doi(text: str) -> str | None:
    match = _DOI_RE.search(text)
    if not match:
        return None
    return match.group(0).rstrip(".,;")


def find_isbn(text: str) -> str | None:
    for match in _ISBN_CANDIDATE_RE.finditer(text):
        digits = re.sub(r"[-\s]", "", match.group(0))
        if len(digits) in (10, 13):
            return digits
    return None


def lookup_doi_crossref(doi: str) -> dict | None:
    try:
        resp = httpx.get(f"https://api.crossref.org/works/{doi}", timeout=10)
    except httpx.HTTPError:
        return None
    if resp.status_code != 200:
        return None

    message = resp.json().get("message", {})
    titles = message.get("title") or []
    authors = [
        " ".join(filter(None, [a.get("given"), a.get("family")]))
        for a in message.get("author", [])
    ]
    year = None
    date_parts = (message.get("published") or message.get("published-print") or {}).get(
        "date-parts"
    )
    if date_parts and date_parts[0]:
        year = date_parts[0][0]
    abstract = message.get("abstract")
    if abstract:
        abstract = _XML_TAG_RE.sub("", abstract).strip()

    return {
        "title": titles[0] if titles else None,
        "publisher": message.get("publisher"),
        "published_year": year,
        "authors": [a for a in authors if a],
        "abstract": abstract or None,
    }


def lookup_isbn_openlibrary(isbn: str) -> dict | None:
    try:
        resp = httpx.get(
            "https://openlibrary.org/api/books",
            params={"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"},
            timeout=10,
        )
    except httpx.HTTPError:
        return None
    if resp.status_code != 200:
        return None

    data = resp.json().get(f"ISBN:{isbn}")
    if not data:
        return None

    year_match = re.search(r"\d{4}", data.get("publish_date", ""))
    publishers = data.get("publishers") or []

    return {
        "title": data.get("title"),
        "publisher": publishers[0]["name"] if publishers else None,
        "published_year": int(year_match.group(0)) if year_match else None,
        "authors": [a["name"] for a in data.get("authors", []) if a.get("name")],
        "abstract": None,
    }


def _best_match(existing: list, normalized: str) -> int | None:
    best_id, best_score = None, 0
    for author_id, author_normalized in existing:
        score = fuzz.ratio(normalized, author_normalized)
        if score > best_score:
            best_id, best_score = author_id, score
    return best_id if best_score >= _FUZZY_MATCH_THRESHOLD else None


def match_authors(db: Session, names: list[str]) -> tuple[list[int], list[str]]:
    """So khớp gần đúng tên tác giả trích xuất với Author đã có — CHỈ gợi ý,
    không tự tạo Author mới cho tên không khớp (tránh OCR đọc sai tên/dấu
    tạo rác vào bảng tác giả). Dùng cho các nguồn độ tin cậy thấp hơn (OCR,
    metadata PDF nhúng sẵn, ISBN). Với DOI đã xác minh qua CrossRef, xem
    match_or_create_authors bên dưới."""
    existing = db.execute(select(Author.id, Author.name_normalized)).all()
    matched_ids: list[int] = []
    unmatched: list[str] = []
    for name in names:
        if not name or not name.strip():
            continue
        author_id = _best_match(existing, normalize_vi(name))
        if author_id is not None:
            matched_ids.append(author_id)
        else:
            unmatched.append(name)
    return matched_ids, unmatched


def match_or_create_authors(db: Session, names: list[str]) -> tuple[list[int], list[tuple[int, str]]]:
    """Giống match_authors, nhưng tên không khớp thì TỰ TẠO Author mới ngay
    thay vì chỉ gợi ý — chỉ gọi khi nguồn dữ liệu là DOI đã xác minh qua
    CrossRef (source == "doi_lookup"). Khác với OCR/metadata PDF tự khai
    (không có cấu trúc, dễ đọc sai), tên tác giả từ CrossRef được tách sẵn
    theo given/family name có cấu trúc rõ ràng từ 1 nguồn dữ liệu học thuật
    đáng tin — đủ tin cậy để không cần admin xác nhận thủ công.

    Trả về (matched_ids gồm cả author vừa tạo, [(author_id, tên) vừa tạo])."""
    existing = db.execute(select(Author.id, Author.name_normalized)).all()
    matched_ids: list[int] = []
    created: list[tuple[int, str]] = []
    for name in names:
        if not name or not name.strip():
            continue
        normalized = normalize_vi(name)
        author_id = _best_match(existing, normalized)
        if author_id is not None:
            matched_ids.append(author_id)
            continue
        author = get_or_create_author(db, name)
        matched_ids.append(author.id)
        created.append((author.id, name))
        existing.append((author.id, author.name_normalized))
    return matched_ids, created


def extract_item_metadata(
    db: Session, data: bytes, actor: User | None = None, max_pages: int | None = None
) -> ExtractedMetadata:
    max_pages = max_pages or settings.PDF_EXTRACT_MAX_PAGES
    try:
        text, pdf_meta = _read_pdf_text_and_meta(data, max_pages)
    except Exception as exc:
        raise MetadataExtractionError(f"Không đọc được file PDF: {exc}") from exc

    source = "pdf_metadata"
    if len(text.strip()) < 40:
        # Gần như không có text layer -> khả năng cao là PDF scan (ảnh).
        try:
            text = _ocr_pdf(data, max_pages)
        except Exception as exc:
            raise MetadataExtractionError(f"OCR thất bại: {exc}") from exc
        source = "ocr_fallback"

    doi_candidate = find_doi(text)
    isbn_candidate = None if doi_candidate else find_isbn(text)

    # Chỉ đưa doi/isbn vào kết quả khi ĐÃ xác minh được qua CrossRef/Open
    # Library — text lấy từ PDF (nhất là qua OCR) hay bị lẫn khoảng trắng/
    # ngắt dòng lạc giữa chuỗi DOI/ISBN thật (lỗi kerning khi trích xuất),
    # kết quả regex khớp được có thể bị cắt cụt/sai. Tự tin sai còn nguy
    # hiểm hơn không tìm thấy — thà bỏ trống để admin tự kiểm tra, còn hơn
    # điền nhầm DOI/ISBN vào form mà không ai để ý.
    doi, isbn = None, None
    lookup = None
    if doi_candidate:
        lookup = lookup_doi_crossref(doi_candidate)
        if lookup:
            doi = doi_candidate
            source = "doi_lookup"
    if not lookup and isbn_candidate:
        lookup = lookup_isbn_openlibrary(isbn_candidate)
        if lookup:
            isbn = isbn_candidate
            source = "isbn_lookup"

    author_names: list[str] = []
    result = ExtractedMetadata(doi=doi, isbn=isbn, source=source)

    if lookup:
        result.title = lookup.get("title")
        result.publisher = lookup.get("publisher")
        result.published_year = lookup.get("published_year")
        result.abstract = lookup.get("abstract")
        author_names = lookup.get("authors") or []
    else:
        result.title = pdf_meta.get("title")
        result.published_year = pdf_meta.get("published_year")
        if pdf_meta.get("author"):
            author_names = [pdf_meta["author"]]

    if source == "doi_lookup":
        result.matched_author_ids, created = match_or_create_authors(db, author_names)
        result.created_author_names = [name for _, name in created]
        if actor is not None:
            for author_id, name in created:
                log_action(
                    db,
                    actor,
                    "author.create",
                    target_type="author",
                    target_id=author_id,
                    detail=f"{name} (tự động, trích xuất từ DOI {doi})",
                )
    else:
        result.matched_author_ids, result.suggested_author_names = match_authors(db, author_names)
    return result
