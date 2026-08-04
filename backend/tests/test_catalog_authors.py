def test_create_author_as_admin(client, admin_headers):
    resp = client.post("/authors", json={"full_name": "Nguyễn Văn A"}, headers=admin_headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["full_name"] == "Nguyễn Văn A"
    assert body["name_normalized"] == "nguyen van a"


def test_create_author_as_student_forbidden(client, student_headers):
    resp = client.post("/authors", json={"full_name": "Ai Do"}, headers=student_headers)
    assert resp.status_code == 403


def test_list_authors_matches_without_diacritics(client, admin_headers, student_headers):
    client.post("/authors", json={"full_name": "Nguyễn Văn A"}, headers=admin_headers)
    resp = client.get("/authors?q=nguyen van a", headers=student_headers)
    assert resp.status_code == 200
    names = [a["full_name"] for a in resp.json()]
    assert "Nguyễn Văn A" in names


def test_get_missing_author_404(client, student_headers):
    resp = client.get("/authors/999999", headers=student_headers)
    assert resp.status_code == 404


def test_update_author_as_student_forbidden(client, admin_headers, student_headers):
    created = client.post(
        "/authors", json={"full_name": "Trần Thị B"}, headers=admin_headers
    ).json()
    resp = client.patch(
        f"/authors/{created['id']}", json={"full_name": "Trần Thị C"}, headers=student_headers
    )
    assert resp.status_code == 403


def test_delete_referenced_author_conflict(client, admin_headers):
    author = client.post(
        "/authors", json={"full_name": "Lê Văn D"}, headers=admin_headers
    ).json()
    client.post(
        "/items",
        json={"type": "book", "title": "Sách D", "author_ids": [author["id"]], "category_ids": []},
        headers=admin_headers,
    )
    resp = client.delete(f"/authors/{author['id']}", headers=admin_headers)
    assert resp.status_code == 409


def test_delete_unreferenced_author(client, admin_headers):
    author = client.post(
        "/authors", json={"full_name": "Phạm Văn E"}, headers=admin_headers
    ).json()
    resp = client.delete(f"/authors/{author['id']}", headers=admin_headers)
    assert resp.status_code == 204
