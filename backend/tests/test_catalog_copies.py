def _make_item(client, headers, title="Sách copy test"):
    return client.post(
        "/items",
        json={"type": "book", "title": title, "author_ids": [], "category_ids": []},
        headers=headers,
    ).json()


def test_create_copy_as_librarian(client, librarian_headers):
    item = _make_item(client, librarian_headers)
    resp = client.post(
        f"/items/{item['id']}/copies",
        json={"barcode": "BC-001", "shelf_location": "A1"},
        headers=librarian_headers,
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "available"


def test_create_copy_duplicate_barcode_conflict(client, admin_headers):
    item = _make_item(client, admin_headers)
    payload = {"barcode": "BC-DUP"}
    assert (
        client.post(f"/items/{item['id']}/copies", json=payload, headers=admin_headers).status_code
        == 201
    )
    resp = client.post(f"/items/{item['id']}/copies", json=payload, headers=admin_headers)
    assert resp.status_code == 409


def test_list_copies_any_role(client, admin_headers, student_headers):
    item = _make_item(client, admin_headers)
    client.post(
        f"/items/{item['id']}/copies", json={"barcode": "BC-LIST"}, headers=admin_headers
    )
    resp = client.get(f"/items/{item['id']}/copies", headers=student_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_update_copy_status_as_admin(client, admin_headers):
    item = _make_item(client, admin_headers)
    copy = client.post(
        f"/items/{item['id']}/copies", json={"barcode": "BC-UPD"}, headers=admin_headers
    ).json()
    resp = client.patch(
        f"/copies/{copy['id']}", json={"status": "borrowed"}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "borrowed"


def test_update_copy_as_student_forbidden(client, admin_headers, student_headers):
    item = _make_item(client, admin_headers)
    copy = client.post(
        f"/items/{item['id']}/copies", json={"barcode": "BC-FORBID"}, headers=admin_headers
    ).json()
    resp = client.patch(
        f"/copies/{copy['id']}", json={"status": "lost"}, headers=student_headers
    )
    assert resp.status_code == 403


def test_delete_copy(client, admin_headers):
    item = _make_item(client, admin_headers)
    copy = client.post(
        f"/items/{item['id']}/copies", json={"barcode": "BC-DEL"}, headers=admin_headers
    ).json()
    resp = client.delete(f"/copies/{copy['id']}", headers=admin_headers)
    assert resp.status_code == 204
