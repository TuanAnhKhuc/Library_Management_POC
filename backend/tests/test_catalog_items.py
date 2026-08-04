def _make_author(client, headers, name="Nguyễn Văn Tác Giả"):
    return client.post("/authors", json={"full_name": name}, headers=headers).json()


def _make_category(client, headers, name="Danh mục test"):
    return client.post("/categories", json={"name": name}, headers=headers).json()


def test_create_item_with_authors_and_categories(client, admin_headers):
    author = _make_author(client, admin_headers)
    category = _make_category(client, admin_headers)
    resp = client.post(
        "/items",
        json={
            "type": "book",
            "title": "Nhập môn Tin học",
            "isbn": "978-1234567890",
            "author_ids": [author["id"]],
            "category_ids": [category["id"]],
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Nhập môn Tin học"
    assert [a["id"] for a in body["authors"]] == [author["id"]]
    assert [c["id"] for c in body["categories"]] == [category["id"]]


def test_create_item_as_student_forbidden(client, student_headers):
    resp = client.post(
        "/items",
        json={"type": "book", "title": "X", "author_ids": [], "category_ids": []},
        headers=student_headers,
    )
    assert resp.status_code == 403


def test_create_item_duplicate_isbn_conflict(client, admin_headers):
    payload = {
        "type": "book",
        "title": "Sách 1",
        "isbn": "111-000",
        "author_ids": [],
        "category_ids": [],
    }
    assert client.post("/items", json=payload, headers=admin_headers).status_code == 201
    payload["title"] = "Sách 2"
    resp = client.post("/items", json=payload, headers=admin_headers)
    assert resp.status_code == 409


def test_get_item_detail_defaults(client, admin_headers, student_headers):
    created = client.post(
        "/items",
        json={"type": "paper", "title": "Bài báo test", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    resp = client.get(f"/items/{created['id']}", headers=student_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["copies"] == []
    assert body["digital_resources"] == []
    assert body["availability"] == {
        "total_copies": 0,
        "available_copies": 0,
        "has_digital_resource": False,
    }


def test_update_item_replaces_authors(client, admin_headers):
    author1 = _make_author(client, admin_headers, "Tác giả Một")
    author2 = _make_author(client, admin_headers, "Tác giả Hai")
    created = client.post(
        "/items",
        json={
            "type": "book",
            "title": "Sách sửa",
            "author_ids": [author1["id"]],
            "category_ids": [],
        },
        headers=admin_headers,
    ).json()
    resp = client.patch(
        f"/items/{created['id']}",
        json={"author_ids": [author2["id"]]},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert [a["id"] for a in resp.json()["authors"]] == [author2["id"]]


def test_delete_item_cascades_copies(client, admin_headers):
    created = client.post(
        "/items",
        json={"type": "book", "title": "Sách xoá", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    client.post(
        f"/items/{created['id']}/copies",
        json={"barcode": f"BC-{created['id']}"},
        headers=admin_headers,
    )
    resp = client.delete(f"/items/{created['id']}", headers=admin_headers)
    assert resp.status_code == 204
    assert client.get(f"/items/{created['id']}", headers=admin_headers).status_code == 404
