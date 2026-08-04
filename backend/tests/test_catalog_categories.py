def test_create_category_with_parent(client, admin_headers):
    root = client.post("/categories", json={"name": "Công nghệ"}, headers=admin_headers).json()
    child = client.post(
        "/categories",
        json={"name": "Lập trình", "parent_id": root["id"]},
        headers=admin_headers,
    )
    assert child.status_code == 201
    assert child.json()["parent_id"] == root["id"]


def test_create_category_as_student_forbidden(client, student_headers):
    resp = client.post("/categories", json={"name": "Test"}, headers=student_headers)
    assert resp.status_code == 403


def test_delete_category_with_children_conflict(client, admin_headers):
    root = client.post("/categories", json={"name": "Khoa học"}, headers=admin_headers).json()
    client.post(
        "/categories", json={"name": "Vật lý", "parent_id": root["id"]}, headers=admin_headers
    )
    resp = client.delete(f"/categories/{root['id']}", headers=admin_headers)
    assert resp.status_code == 409


def test_delete_leaf_category(client, admin_headers):
    category = client.post(
        "/categories", json={"name": "Toán học"}, headers=admin_headers
    ).json()
    resp = client.delete(f"/categories/{category['id']}", headers=admin_headers)
    assert resp.status_code == 204


def test_delete_category_referenced_by_item_conflict(client, admin_headers):
    category = client.post("/categories", json={"name": "Kinh tế"}, headers=admin_headers).json()
    client.post(
        "/items",
        json={
            "type": "book",
            "title": "Sách kinh tế",
            "author_ids": [],
            "category_ids": [category["id"]],
        },
        headers=admin_headers,
    )
    resp = client.delete(f"/categories/{category['id']}", headers=admin_headers)
    assert resp.status_code == 409


def test_list_and_get_category_any_role(client, admin_headers, student_headers):
    client.post("/categories", json={"name": "Văn học"}, headers=admin_headers)
    resp = client.get("/categories", headers=student_headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1
