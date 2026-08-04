def _create_item(client, headers, **kwargs):
    payload = {
        "type": "book",
        "title": "Untitled",
        "author_ids": [],
        "category_ids": [],
        **kwargs,
    }
    return client.post("/items", json=payload, headers=headers).json()


def test_search_matches_without_diacritics(client, admin_headers, student_headers):
    _create_item(client, admin_headers, title="Nhập môn Tin học")
    resp = client.get("/items?q=tin hoc", headers=student_headers)
    assert resp.status_code == 200
    titles = [r["title"] for r in resp.json()["items"]]
    assert "Nhập môn Tin học" in titles


def test_search_matches_by_author_name(client, admin_headers, student_headers):
    author = client.post(
        "/authors", json={"full_name": "Đặng Thái Sơn"}, headers=admin_headers
    ).json()
    _create_item(client, admin_headers, title="Một cuốn sách khác", author_ids=[author["id"]])
    resp = client.get("/items?q=dang thai son", headers=student_headers)
    assert resp.status_code == 200
    titles = [r["title"] for r in resp.json()["items"]]
    assert "Một cuốn sách khác" in titles


def test_search_filter_by_type(client, admin_headers, student_headers):
    _create_item(client, admin_headers, type="book", title="Sách lọc loại")
    _create_item(client, admin_headers, type="paper", title="Bài báo lọc loại")
    resp = client.get("/items?q=lọc loại&type=paper", headers=student_headers)
    titles = [r["title"] for r in resp.json()["items"]]
    assert "Bài báo lọc loại" in titles
    assert "Sách lọc loại" not in titles


def test_search_filter_by_category(client, admin_headers, student_headers):
    category = client.post(
        "/categories", json={"name": "Danh mục lọc"}, headers=admin_headers
    ).json()
    other_category = client.post(
        "/categories", json={"name": "Danh mục khác"}, headers=admin_headers
    ).json()
    _create_item(
        client, admin_headers, title="Trong danh mục", category_ids=[category["id"]]
    )
    _create_item(
        client, admin_headers, title="Ngoài danh mục", category_ids=[other_category["id"]]
    )
    resp = client.get(f"/items?category_id={category['id']}", headers=student_headers)
    titles = [r["title"] for r in resp.json()["items"]]
    assert "Trong danh mục" in titles
    assert "Ngoài danh mục" not in titles


def test_search_pagination(client, admin_headers, student_headers):
    for i in range(5):
        _create_item(client, admin_headers, title=f"Phân trang {i}")
    page1 = client.get(
        "/items?q=Phân trang&page=1&page_size=2", headers=student_headers
    ).json()
    page2 = client.get(
        "/items?q=Phân trang&page=2&page_size=2", headers=student_headers
    ).json()
    assert len(page1["items"]) == 2
    assert len(page2["items"]) == 2
    assert page1["total"] >= 5
    ids_page1 = {r["id"] for r in page1["items"]}
    ids_page2 = {r["id"] for r in page2["items"]}
    assert ids_page1.isdisjoint(ids_page2)


def test_search_availability_correctness(client, admin_headers, student_headers):
    item = _create_item(client, admin_headers, title="Sách kiểm tra tồn kho")
    for i in range(3):
        client.post(
            f"/items/{item['id']}/copies",
            json={"barcode": f"AVAIL-{item['id']}-{i}"},
            headers=admin_headers,
        )
    copies = client.get(f"/items/{item['id']}/copies", headers=admin_headers).json()
    for copy in copies[1:]:
        client.patch(f"/copies/{copy['id']}", json={"status": "borrowed"}, headers=admin_headers)

    digital_only = _create_item(client, admin_headers, type="paper", title="Chỉ có file số")
    client.post(
        f"/items/{digital_only['id']}/digital-resources",
        files={"file": ("test.txt", b"hello world", "text/plain")},
        headers=admin_headers,
    )

    resp = client.get("/items?q=Sách kiểm tra tồn kho", headers=student_headers).json()
    result = next(r for r in resp["items"] if r["id"] == item["id"])
    assert result["total_copies"] == 3
    assert result["available_copies"] == 1

    available_resp = client.get(
        "/items?q=Chỉ có file số&available_only=true", headers=student_headers
    ).json()
    assert any(r["id"] == digital_only["id"] for r in available_resp["items"])


def test_search_requires_authentication(client):
    resp = client.get("/items")
    assert resp.status_code in (401, 403)


def test_sort_newest_orders_by_created_at_desc(client, admin_headers, student_headers):
    older = _create_item(client, admin_headers, title="Sort mới nhất - cũ hơn")
    newer = _create_item(client, admin_headers, title="Sort mới nhất - mới hơn")

    resp = client.get("/items?q=Sort mới nhất&sort=newest", headers=student_headers).json()
    ids_in_order = [r["id"] for r in resp["items"]]
    assert ids_in_order.index(newer["id"]) < ids_in_order.index(older["id"])


def test_sort_popular_orders_by_borrow_count(client, admin_headers, student_headers):
    popular = _create_item(client, admin_headers, title="Sort phổ biến - hot")
    quiet = _create_item(client, admin_headers, title="Sort phổ biến - ít mượn")

    popular_copy = client.post(
        f"/items/{popular['id']}/copies", json={"barcode": f"POP-{popular['id']}"}, headers=admin_headers
    ).json()
    client.post(f"/items/{quiet['id']}/copies", json={"barcode": f"QUIET-{quiet['id']}"}, headers=admin_headers)

    for i in range(2):
        borrower = client.post(
            "/auth/register",
            json={
                "email": f"popular-sort-{popular['id']}-{i}@example.com",
                "password": "testpass123",
                "display_name": "Popular Sort Borrower",
                "role": "student",
            },
        ).json()
        token = client.post(
            "/auth/login",
            json={"email": borrower["email"], "password": "testpass123"},
        ).json()["access_token"]
        member_id = client.get(
            "/auth/me", headers={"Authorization": f"Bearer {token}"}
        ).json()["id"]
        loan = client.post(
            "/loans/walkin",
            json={"member_user_id": member_id, "copy_id": popular_copy["id"]},
            headers=admin_headers,
        ).json()
        client.post(f"/loans/{loan['id']}/return", json={}, headers=admin_headers)

    resp = client.get("/items?q=Sort phổ biến&sort=popular", headers=student_headers).json()
    ids_in_order = [r["id"] for r in resp["items"]]
    assert ids_in_order.index(popular["id"]) < ids_in_order.index(quiet["id"])


def test_catalog_stats_counts(client, admin_headers, student_headers):
    item = _create_item(client, admin_headers, title="Stats item")
    client.post(f"/items/{item['id']}/copies", json={"barcode": f"STATS-{item['id']}"}, headers=admin_headers)

    resp = client.get("/catalog/stats", headers=student_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_items"] >= 1
    assert body["total_copies"] >= 1
    assert body["available_copies"] >= 1


def test_catalog_stats_requires_auth(client):
    assert client.get("/catalog/stats").status_code in (401, 403)
