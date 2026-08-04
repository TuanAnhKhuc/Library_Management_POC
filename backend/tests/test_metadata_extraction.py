import io

from pypdf import PdfWriter
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.catalog import Author
from app.services import metadata_extraction as me
from app.services.text_normalize import normalize_vi


def _minimal_pdf_bytes(title: str | None = None, author: str | None = None) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    metadata = {}
    if title:
        metadata["/Title"] = title
    if author:
        metadata["/Author"] = author
    if metadata:
        writer.add_metadata(metadata)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class _FakeResponse:
    def __init__(self, status_code: int, json_data: dict):
        self.status_code = status_code
        self._json = json_data

    def json(self) -> dict:
        return self._json


# ---- regex helpers ----------------------------------------------------


def test_find_doi_extracts_from_surrounding_text():
    assert me.find_doi("See https://doi.org/10.1234/abcd.5678 for details") == "10.1234/abcd.5678"
    assert me.find_doi("no doi in this text") is None


def test_find_isbn_extracts_isbn13_and_isbn10():
    assert me.find_isbn("ISBN: 978-3-16-148410-0") == "9783161484100"
    assert me.find_isbn("ISBN 0136091814") == "0136091814"
    assert me.find_isbn("nothing resembling an isbn here") is None


# ---- PDF metadata (không cần OCR) -------------------------------------


def test_read_pdf_text_and_meta_reads_embedded_metadata():
    data = _minimal_pdf_bytes(title="Tiêu đề mẫu", author="Nguyễn Văn A")
    text, meta = me._read_pdf_text_and_meta(data, max_pages=2)
    assert meta["title"] == "Tiêu đề mẫu"
    assert meta["author"] == "Nguyễn Văn A"
    assert text == ""  # trang trắng, không có text layer thật


# ---- orchestration (mock OCR + lookup, không cần Tesseract thật) ------


def test_extract_falls_back_to_ocr_when_text_layer_empty(db_session, monkeypatch):
    data = _minimal_pdf_bytes(title="Ignored", author="Ignored")

    monkeypatch.setattr(me, "_ocr_pdf", lambda data, max_pages: "OCR text mentioning 10.9999/ocr.doi here")
    monkeypatch.setattr(
        me,
        "lookup_doi_crossref",
        lambda doi: {
            "title": "OCR Paper",
            "publisher": "OCR Pub",
            "published_year": 2021,
            "authors": ["A B"],
            "abstract": None,
        },
    )

    result = me.extract_item_metadata(db_session, data)
    assert result.source == "doi_lookup"
    assert result.doi == "10.9999/ocr.doi"
    assert result.title == "OCR Paper"
    assert result.published_year == 2021


def test_extract_uses_pdf_metadata_when_no_doi_isbn_found(db_session, monkeypatch):
    monkeypatch.setattr(
        me,
        "_read_pdf_text_and_meta",
        lambda data, max_pages: (
            "x" * 100,
            {"title": "Fallback Title", "author": "Fallback Author", "published_year": 2019},
        ),
    )
    result = me.extract_item_metadata(db_session, b"irrelevant")
    assert result.source == "pdf_metadata"
    assert result.title == "Fallback Title"
    assert result.published_year == 2019


def test_extract_prefers_doi_over_isbn_and_skips_isbn_lookup(db_session, monkeypatch):
    # Đủ dài (>=40 ký tự) để không vô tình rơi vào nhánh OCR fallback.
    text = "See DOI 10.1234/abcd and also ISBN 0136091814 in this paper"
    monkeypatch.setattr(
        me,
        "_read_pdf_text_and_meta",
        lambda data, max_pages: (text, {"title": None, "author": None, "published_year": None}),
    )
    monkeypatch.setattr(
        me,
        "lookup_doi_crossref",
        lambda doi: {"title": "DOI wins", "publisher": None, "published_year": None, "authors": [], "abstract": None},
    )
    isbn_calls = []
    monkeypatch.setattr(me, "lookup_isbn_openlibrary", lambda isbn: isbn_calls.append(isbn))

    result = me.extract_item_metadata(db_session, b"irrelevant")
    assert result.source == "doi_lookup"
    assert result.title == "DOI wins"
    assert isbn_calls == []


# ---- external lookups (mock httpx, không gọi mạng thật) ----------------


def test_lookup_doi_crossref_parses_response(monkeypatch):
    fake_json = {
        "message": {
            "title": ["Great Paper"],
            "publisher": "Great Press",
            "published": {"date-parts": [[2020, 5]]},
            "author": [{"given": "Ada", "family": "Lovelace"}],
            "abstract": "<jats:p>An abstract</jats:p>",
        }
    }
    monkeypatch.setattr(me.httpx, "get", lambda *a, **k: _FakeResponse(200, fake_json))

    result = me.lookup_doi_crossref("10.1234/abcd")
    assert result["title"] == "Great Paper"
    assert result["authors"] == ["Ada Lovelace"]
    assert result["published_year"] == 2020
    assert result["abstract"] == "An abstract"


def test_lookup_doi_crossref_returns_none_on_error(monkeypatch):
    monkeypatch.setattr(me.httpx, "get", lambda *a, **k: _FakeResponse(404, {}))
    assert me.lookup_doi_crossref("10.0000/missing") is None


def test_lookup_isbn_openlibrary_parses_response(monkeypatch):
    fake_json = {
        "ISBN:0136091814": {
            "title": "Some Book",
            "publish_date": "March 2005",
            "publishers": [{"name": "Prentice Hall"}],
            "authors": [{"name": "John Doe"}],
        }
    }
    monkeypatch.setattr(me.httpx, "get", lambda *a, **k: _FakeResponse(200, fake_json))

    result = me.lookup_isbn_openlibrary("0136091814")
    assert result["title"] == "Some Book"
    assert result["published_year"] == 2005
    assert result["publisher"] == "Prentice Hall"
    assert result["authors"] == ["John Doe"]


# ---- author matching ----------------------------------------------------


def test_match_authors_splits_matched_and_unmatched(db_session):
    author = Author(full_name="Nguyễn Văn A", name_normalized=normalize_vi("Nguyễn Văn A"))
    db_session.add(author)
    db_session.commit()

    matched_ids, unmatched = me.match_authors(db_session, ["Nguyen Van A", "Someone Else Entirely"])
    assert matched_ids == [author.id]
    assert unmatched == ["Someone Else Entirely"]


def test_match_authors_never_creates_new_author_rows(db_session):
    me.match_authors(db_session, ["Brand New Name Not In DB"])
    count = db_session.execute(select(Author)).scalars().all()
    assert count == []


def test_match_or_create_authors_reuses_matched_and_creates_unmatched(db_session):
    existing = Author(full_name="Nguyễn Văn A", name_normalized=normalize_vi("Nguyễn Văn A"))
    db_session.add(existing)
    db_session.commit()

    matched_ids, created = me.match_or_create_authors(db_session, ["Nguyen Van A", "Brand New Author"])

    assert matched_ids[0] == existing.id
    assert [name for _, name in created] == ["Brand New Author"]
    new_id = created[0][0]
    assert matched_ids[1] == new_id

    rows = db_session.execute(select(Author)).scalars().all()
    assert {a.full_name for a in rows} == {"Nguyễn Văn A", "Brand New Author"}


# ---- endpoint -------------------------------------------------------------


def test_extract_metadata_endpoint_forbidden_for_student(client, student_headers):
    files = {"file": ("test.pdf", _minimal_pdf_bytes(), "application/pdf")}
    resp = client.post("/items/extract-metadata", files=files, headers=student_headers)
    assert resp.status_code == 403


def test_extract_metadata_endpoint_succeeds_for_admin(client, admin_headers, monkeypatch):
    monkeypatch.setattr(
        "app.services.metadata_extraction._ocr_pdf",
        lambda data, max_pages: "plain text, no doi or isbn here",
    )
    files = {"file": ("test.pdf", _minimal_pdf_bytes(title="T", author="A"), "application/pdf")}
    resp = client.post("/items/extract-metadata", files=files, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["source"] == "ocr_fallback"


def test_extract_metadata_endpoint_succeeds_for_librarian(client, librarian_headers, monkeypatch):
    monkeypatch.setattr("app.services.metadata_extraction._ocr_pdf", lambda data, max_pages: "text")
    files = {"file": ("test.pdf", _minimal_pdf_bytes(), "application/pdf")}
    resp = client.post("/items/extract-metadata", files=files, headers=librarian_headers)
    assert resp.status_code == 200


def test_extract_metadata_endpoint_rejects_oversized_file(client, admin_headers, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_PDF_EXTRACT_SIZE_MB", 0)
    files = {"file": ("test.pdf", _minimal_pdf_bytes(), "application/pdf")}
    resp = client.post("/items/extract-metadata", files=files, headers=admin_headers)
    assert resp.status_code == 400


def test_extract_metadata_endpoint_auto_creates_author_for_doi_source(
    client, admin_headers, db_session, monkeypatch
):
    text = "See DOI 10.1234/auto.author in this paper"
    monkeypatch.setattr(
        me,
        "_read_pdf_text_and_meta",
        lambda data, max_pages: (text, {"title": None, "author": None, "published_year": None}),
    )
    monkeypatch.setattr(
        me,
        "lookup_doi_crossref",
        lambda doi: {
            "title": "Auto Author Paper",
            "publisher": None,
            "published_year": 2022,
            "authors": ["Brand New Author"],
            "abstract": None,
        },
    )

    files = {"file": ("test.pdf", _minimal_pdf_bytes(), "application/pdf")}
    resp = client.post("/items/extract-metadata", files=files, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "doi_lookup"
    assert body["created_author_names"] == ["Brand New Author"]
    assert body["suggested_author_names"] == []

    author = db_session.execute(
        select(Author).where(Author.full_name == "Brand New Author")
    ).scalar_one()
    assert body["matched_author_ids"] == [author.id]

    log = db_session.execute(
        select(AuditLog).where(AuditLog.action == "author.create", AuditLog.target_id == author.id)
    ).scalar_one()
    assert "Brand New Author" in log.detail


def test_extract_metadata_endpoint_does_not_auto_create_for_ocr_source(
    client, admin_headers, db_session, monkeypatch
):
    monkeypatch.setattr(
        me, "_ocr_pdf", lambda data, max_pages: "plain scanned text, no doi or isbn in here"
    )
    files = {
        "file": ("test.pdf", _minimal_pdf_bytes(author="Some New Author"), "application/pdf")
    }
    resp = client.post("/items/extract-metadata", files=files, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "ocr_fallback"
    assert body["created_author_names"] == []
    assert body["suggested_author_names"] == ["Some New Author"]

    rows = db_session.execute(select(Author)).scalars().all()
    assert rows == []
