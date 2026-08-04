# Hướng dẫn truy cập môi trường dev/test

> Tài liệu này chỉ dùng cho **local dev/test**. Không dùng lại các tài khoản/mật khẩu bên dưới ở môi trường thật.

## 1. Nạp dữ liệu mẫu (chạy 1 lần sau khi dựng stack)

```bash
cd backend
source .venv/bin/activate
export DATABASE_URL="postgresql+psycopg://library:library@localhost:5432/library"
alembic upgrade head              # đảm bảo schema mới nhất
python -m scripts.seed_sample_data # tạo 3 tài khoản demo + ~20 đầu sách mẫu
```

Script tái dùng thẳng tính năng "Nhập hàng loạt qua Excel" (`services/bulk_import.py`) — chạy lại nhiều lần vẫn an toàn, dòng nào trùng ISBN/DOI sẽ tự báo lỗi ở dòng đó chứ không phá dữ liệu đã có.

## 2. Tài khoản demo cố định

| Vai trò | Email | Mật khẩu |
|---|---|---|
| Admin | `admin@thuvien.demo` | `Demo12345!` |
| Cán bộ (Librarian) | `librarian@thuvien.demo` | `Demo12345!` |
| Học viên | `student@thuvien.demo` | `Demo12345!` |

Xem ma trận phân quyền chi tiết giữa 3 vai trò trong tài liệu kiến trúc dự án (phần "Phân quyền theo vai trò").

### Đăng nhập qua Keycloak (OIDC)

Trang login có thêm nút "Đăng nhập qua Keycloak" — chạy **song song** với 3 tài khoản local ở trên, không thay thế. Tài khoản demo có sẵn trong Keycloak (tự import lúc `podman compose up`, xem `keycloak/realm-export.json`):

| Username | Email | Mật khẩu |
|---|---|---|
| `oidc-demo` | `oidc-demo@thuvien.demo` | `Demo12345!` |

Đăng nhập lần đầu qua Keycloak (bất kỳ tài khoản nào, kể cả tự tạo mới trong Keycloak admin console) sẽ **tự tạo tài khoản mới role `student`** trong hệ thống — không bao giờ tự phong `admin`/`librarian` qua đường này, giống chính sách tự đăng ký local.

Console quản trị Keycloak: http://localhost:8081 — đăng nhập `admin`/`admin` (đổi qua `KEYCLOAK_ADMIN_PASSWORD` trong `.env` nếu cần), vào realm `library-poc` để xem/thêm user hoặc sửa cấu hình client.

## 3. URL truy cập

Chạy đầy đủ qua `podman compose -f podman-compose.yml up -d` từ thư mục gốc repo:

| Thành phần | URL | Ghi chú |
|---|---|---|
| **Frontend** | http://localhost:5173 | Nơi vào dùng chính — vào bằng trình duyệt |
| **Edge (API)** | http://localhost:8080 | Frontend gọi API qua đây, **không** gọi thẳng backend |
| Backend (trực tiếp) | http://localhost:8000 | Chỉ dùng để debug — bản thân stack thật đi qua edge |
| MinIO Console | http://localhost:9001 | Xem file thật đã upload — đăng nhập bằng `minioadmin` / `minioadmin` |
| MinIO S3 API | http://localhost:9000 | Không cần gọi trực tiếp — backend/edge tự dùng nội bộ |
| Keycloak | http://localhost:8081 | IdP OIDC cho nút "Đăng nhập qua Keycloak" — trình duyệt gọi thẳng, không qua edge |
| Postgres (dev) | `localhost:5432` | user `library` / pass `library` / db `library` |
| Postgres (test) | `localhost:5433` | user `library` / pass `library` / db `library_test` — chỉ pytest dùng |

### Vì sao frontend gọi qua `edge` (8080) chứ không gọi thẳng `backend` (8000)?

`edge` (nginx) đứng trước backend để: (1) tải tài liệu số được cache lại — nhiều người tải chung 1 file chỉ cần backend xử lý auth 1 lần, MinIO chỉ phục vụ byte thật 1 lần; (2) mọi request tải file vẫn phải qua đúng bước xác thực của backend trước, không có "URL công khai" nào lộ ra ngoài. Xem chi tiết thiết kế trong `docs/ops-runbook.md` và lịch sử review kiến trúc dự án.

## 4. Truy cập trực tiếp CSDL/storage (khi cần soi dữ liệu thật)

**Postgres** — dùng bất kỳ client nào (psql, TablePlus, DBeaver...):
```
postgresql://library:library@localhost:5432/library
```

**MinIO** — cách nhanh nhất là mở Console (http://localhost:9001, đăng nhập `minioadmin`/`minioadmin`), vào bucket `library-digital-resources`, xem trực tiếp các file đã upload theo đường dẫn `items/{item_id}/{uuid}-{tên file gốc}`.

Hoặc dùng `mc` (MinIO client) nếu đã cài:
```bash
mc alias set libpoc http://localhost:9000 minioadmin minioadmin
mc ls libpoc/library-digital-resources --recursive
```

## 5. Đường đi của 1 request tải tài liệu số (tóm tắt)

```
Trình duyệt → frontend (5173)
            → edge/nginx (8080)   -- reverse-proxy, có cache cho file tải
              → backend (8000)    -- xác thực (JWT), quyết định cho tải hay không
                → Postgres (5432) -- tra object_key ứng với tài liệu
              ← X-Accel-Redirect  -- backend trả lệnh, không tự truyền bytes
            → MinIO (9000, nội bộ) -- edge tự lấy file thật, có cache lần sau
```

Chi tiết đầy đủ (kèm sơ đồ ERD, luồng người dùng, class diagram) nằm trong tài liệu kiến trúc dự án đã publish trước đó.
