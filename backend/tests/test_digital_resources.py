import hashlib


def _make_item(client, headers, title="Tài liệu số test"):
    return client.post(
        "/items",
        json={"type": "paper", "title": title, "author_ids": [], "category_ids": []},
        headers=headers,
    ).json()


def test_upload_digital_resource_as_librarian(client, librarian_headers):
    item = _make_item(client, librarian_headers)
    content = b"%PDF-1.4 fake content"
    resp = client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("paper.pdf", content, "application/pdf")},
        headers=librarian_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["file_name"] == "paper.pdf"
    assert body["mime_type"] == "application/pdf"
    assert body["size_bytes"] > 0
    assert body["checksum_sha256"] == hashlib.sha256(content).hexdigest()


def test_upload_digital_resource_as_student_forbidden(client, admin_headers, student_headers):
    item = _make_item(client, admin_headers)
    resp = client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("x.txt", b"hello", "text/plain")},
        headers=student_headers,
    )
    assert resp.status_code == 403


def test_list_digital_resources_any_role(client, admin_headers, student_headers):
    item = _make_item(client, admin_headers)
    client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("a.txt", b"content", "text/plain")},
        headers=admin_headers,
    )
    resp = client.get(f"/items/{item['id']}/digital-resources", headers=student_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_download_digital_resource_returns_accel_redirect(client, admin_headers):
    item = _make_item(client, admin_headers)
    content = b"noi dung file test tai xuong"
    upload = client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("download.txt", content, "text/plain")},
        headers=admin_headers,
    ).json()

    # TestClient gọi thẳng backend (không qua edge/nginx), nên chỉ xác nhận
    # backend đã xác thực xong và phát đúng header cho nginx tự lấy file —
    # phần "nginx thực sự lấy file từ MinIO có cache" verify riêng qua
    # podman compose (xem README/plan), không nằm trong phạm vi unit test.
    resp = client.get(f"/digital-resources/{upload['id']}/download", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.headers["content-disposition"] == 'attachment; filename="download.txt"'
    accel_redirect = resp.headers["x-accel-redirect"]
    assert accel_redirect.startswith("/_minio-internal/library-test/")
    assert accel_redirect.endswith("download.txt")


def test_download_digital_resource_requires_auth(client, admin_headers):
    item = _make_item(client, admin_headers)
    upload = client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("auth-check.txt", b"secret", "text/plain")},
        headers=admin_headers,
    ).json()

    resp = client.get(f"/digital-resources/{upload['id']}/download")
    assert resp.status_code in (401, 403)


def test_download_missing_resource_404(client, admin_headers):
    resp = client.get("/digital-resources/999999/download", headers=admin_headers)
    assert resp.status_code == 404


def test_delete_digital_resource_removes_object(client, admin_headers):
    item = _make_item(client, admin_headers)
    upload = client.post(
        f"/items/{item['id']}/digital-resources",
        files={"file": ("delete-me.txt", b"bye", "text/plain")},
        headers=admin_headers,
    ).json()
    resp = client.delete(f"/digital-resources/{upload['id']}", headers=admin_headers)
    assert resp.status_code == 204
    assert (
        client.get(
            f"/digital-resources/{upload['id']}/download", headers=admin_headers
        ).status_code
        == 404
    )
