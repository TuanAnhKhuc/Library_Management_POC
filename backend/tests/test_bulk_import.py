from io import BytesIO

from openpyxl import Workbook, load_workbook

from app.services.bulk_import import HEADERS

_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _build_xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for row in rows:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _upload(client, headers, rows: list[list]):
    content = _build_xlsx(rows)
    return client.post(
        "/items/bulk-import",
        files={"file": ("import.xlsx", content, _XLSX_MEDIA_TYPE)},
        headers=headers,
    )


def test_template_download_has_correct_headers(client, librarian_headers):
    resp = client.get("/items/bulk-import/template", headers=librarian_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == _XLSX_MEDIA_TYPE

    wb = load_workbook(BytesIO(resp.content))
    ws = wb.active
    header_row = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
    assert header_row == HEADERS


def test_template_forbidden_for_student(client, student_headers):
    resp = client.get("/items/bulk-import/template", headers=student_headers)
    assert resp.status_code == 403


def test_import_valid_rows_creates_items_and_copies(client, admin_headers):
    rows = [
        [
            "book",
            "Sách nhập hàng loạt 1",
            "",
            "978-1-11111-111-1",
            "",
            "NXB Test",
            2023,
            "vi",
            "",
            "Nguyễn Văn X; Trần Thị Y",
            "Toán học",
            2,
            "",
        ],
        [
            "thesis",
            "Luận án nhập hàng loạt 2",
            "",
            "",
            "10.1234/abcd",
            "",
            2022,
            "en",
            "",
            "Nguyễn Văn X",
            "Vật lý",
            1,
            "BC-CUSTOM-01",
        ],
    ]
    resp = _upload(client, admin_headers, rows)
    assert resp.status_code == 201
    body = resp.json()
    assert body["created"] == 2
    assert body["failed"] == 0
    assert len(body["created_item_ids"]) == 2

    item1 = client.get(f"/items/{body['created_item_ids'][0]}", headers=admin_headers).json()
    assert item1["title"] == "Sách nhập hàng loạt 1"
    assert len(item1["copies"]) == 2
    assert {a["full_name"] for a in item1["authors"]} == {"Nguyễn Văn X", "Trần Thị Y"}
    assert item1["categories"][0]["name"] == "Toán học"

    item2 = client.get(f"/items/{body['created_item_ids'][1]}", headers=admin_headers).json()
    assert item2["copies"][0]["barcode"] == "BC-CUSTOM-01"


def test_import_reuses_existing_author_by_name(client, admin_headers):
    first = _upload(
        client,
        admin_headers,
        [["book", "Sách A", "", "", "", "", "", "", "", "Tác Giả Chung", "", 1, ""]],
    )
    second = _upload(
        client,
        admin_headers,
        [["book", "Sách B", "", "", "", "", "", "", "", "Tác Giả Chung", "", 1, ""]],
    )
    assert first.json()["created"] == 1
    assert second.json()["created"] == 1

    item_a = client.get(
        f"/items/{first.json()['created_item_ids'][0]}", headers=admin_headers
    ).json()
    item_b = client.get(
        f"/items/{second.json()['created_item_ids'][0]}", headers=admin_headers
    ).json()
    assert item_a["authors"][0]["id"] == item_b["authors"][0]["id"]


def test_import_best_effort_bad_row_does_not_block_good_rows(client, admin_headers):
    rows = [
        ["book", "Sách hợp lệ", "", "", "", "", "", "", "", "", "", 1, ""],
        ["invalid-type", "Dòng sai loại", "", "", "", "", "", "", "", "", "", 1, ""],
        ["book", "", "", "", "", "", "", "", "", "", "", 1, ""],  # thiếu tieu_de
        ["book", "Sách hợp lệ 2", "", "", "", "", "", "", "", "", "", 1, ""],
    ]
    resp = _upload(client, admin_headers, rows)
    assert resp.status_code == 201
    body = resp.json()
    assert body["created"] == 2
    assert body["failed"] == 2
    error_rows = {e["row"] for e in body["errors"]}
    assert error_rows == {3, 4}


def test_import_duplicate_isbn_reported_as_row_error(client, admin_headers):
    rows = [
        ["book", "Sách gốc", "", "978-9-99999-999-9", "", "", "", "", "", "", "", 1, ""],
        ["book", "Sách trùng ISBN", "", "978-9-99999-999-9", "", "", "", "", "", "", "", 1, ""],
    ]
    resp = _upload(client, admin_headers, rows)
    body = resp.json()
    assert body["created"] == 1
    assert body["failed"] == 1
    assert body["errors"][0]["row"] == 3


def test_import_row_limit_rejects_whole_file(client, admin_headers, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_BULK_IMPORT_ROWS", 2)
    rows = [["book", f"Sách {i}", "", "", "", "", "", "", "", "", "", 1, ""] for i in range(3)]
    resp = _upload(client, admin_headers, rows)
    assert resp.status_code == 400


def test_import_forbidden_for_student(client, student_headers):
    resp = _upload(
        client, student_headers, [["book", "Sách", "", "", "", "", "", "", "", "", "", 1, ""]]
    )
    assert resp.status_code == 403
