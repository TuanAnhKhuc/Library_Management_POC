# Ops Runbook

Tài liệu này ghi lại các việc mang tính hạ tầng thật (không đụng code trong POC này vì cần tài nguyên không có sẵn trong môi trường dev) — cần làm khi đưa hệ thống ra khỏi 1 máy dev.

## 1. Backup MinIO

**Rủi ro**: `minio_data` hiện là 1 docker volume trên 1 máy, không có bản sao nào khác. Mất volume (đổi máy, xoá nhầm, hỏng đĩa) = mất toàn bộ tài liệu số (luận án, bài báo...) vĩnh viễn, không phục hồi được — đây là tài liệu học thuật gốc, không có bản thay thế.

**Việc cần làm**:
1. Lịch backup định kỳ (cron, VD mỗi đêm) chạy `mc mirror --overwrite library/library-digital-resources s3-offsite/library-backup` (dùng MinIO Client `mc`, hoặc `rclone sync` nếu đích backup không phải S3-compatible).
2. Đích backup phải ở **vị trí vật lý khác** (cloud object storage khác provider, hoặc ít nhất khác máy/khác datacenter) — backup nằm cùng máy với bản gốc không có giá trị khi mất máy.
3. Test khôi phục định kỳ (không chỉ backup mà không bao giờ thử restore) — 1 lần/quý là hợp lý.
4. Khi có ≥4 máy vật lý: cân nhắc chuyển MinIO sang **distributed mode** (erasure coding) để có redundancy thật ở tầng lưu trữ, không chỉ dựa vào backup định kỳ.

## 2. Read replica cho Postgres

**Khi nào cần**: khi tỷ lệ đọc/ghi lệch lớn (thư viện thật: hàng trăm lượt tra cứu / 1 lượt mượn) và 1 node Postgres bắt đầu là điểm nghẽn cho cả đọc lẫn ghi.

**Cách làm**:
1. Bật streaming replication từ Postgres primary sang 1+ replica (chuẩn Postgres, không cần đổi gì ở ứng dụng).
2. Ở tầng SQLAlchemy: tạo thêm 1 `sessionmaker` thứ 2 trỏ vào connection string của replica, dùng riêng cho các endpoint read-only (VD `GET /items`, `GET /authors`, các báo cáo thống kê) qua 1 dependency `get_read_db` song song với `get_db` hiện có (`app/deps.py`).
3. Chấp nhận replication lag (thường vài trăm ms) — không dùng replica cho các luồng cần đọc-ngay-sau-ghi (VD sau khi tạo phiếu mượn, đọc lại ngay để trả response — vẫn nên dùng session ghi/primary).

## 3. Redis cho rate-limit khi scale ngang

**Vấn đề hiện tại**: `app/core/rate_limit.py::Limiter(key_func=get_remote_address)` không truyền `storage_uri` → bộ đếm lưu trong RAM của đúng 1 process. Chạy nhiều replica backend (load balancer trước N container) thì mỗi replica có bộ đếm riêng — kẻ tấn công rải request qua nhiều replica là né được rate-limit.

**Khi nào kích hoạt**: ngay khi bắt đầu chạy backend với >1 replica.

**Cách làm**: đổi `Limiter(key_func=get_remote_address, storage_uri="redis://<host>:6379")` — slowapi hỗ trợ sẵn Redis backend, không cần đổi logic decorator `@limiter.limit(...)` ở `api/auth.py`. Cần thêm 1 Redis instance (container hoặc managed service) vào hạ tầng.

## 4. Playbook migration zero-downtime

Áp dụng cho các thay đổi schema sau này trên bảng **đã có dữ liệu thật** (không áp dụng cho tạo bảng mới — an toàn tuyệt đối):

1. **Thêm cột NOT NULL**: 3 bước tách thành 3 migration riêng — (a) thêm cột `nullable=True`, deploy; (b) chạy script backfill giá trị cho toàn bộ dòng cũ, có thể chạy ngoài giờ cao điểm; (c) `ALTER COLUMN ... SET NOT NULL` sau khi chắc chắn không còn dòng NULL. Migration `6041ce6bcaca` (chuyển enum + thêm `checksum_sha256`) đã áp dụng đúng pattern này cho `checksum_sha256` — dùng làm mẫu tham khảo.
2. **Đổi tên cột**: không đổi trực tiếp — thêm cột mới, dual-write (ghi cả 2 cột) ở tầng ứng dụng trong 1 bản deploy, backfill, chuyển đọc sang cột mới, sau đó mới xoá cột cũ ở 1 migration riêng sau khi chắc chắn không còn code nào đọc cột cũ.
3. **Đổi kiểu dữ liệu cột đã có index/constraint phụ thuộc** (đã gặp thật ở migration `6041ce6bcaca`): phải DROP các index/constraint phụ thuộc trước, ALTER COLUMN, rồi tạo lại — Postgres không tự rebuild được index có predicate/expression tham chiếu kiểu dữ liệu cũ.

## 5. Kiểm chứng `alembic downgrade`

**Vấn đề**: các migration đều có viết `downgrade()` nhưng chưa từng có ai thực sự chạy `alembic downgrade -1` để xác nhận nó hoạt động — "có viết" và "đã kiểm chứng" là 2 việc khác nhau.

**Đề xuất**: thêm CI job (GitHub Actions hoặc tương đương) chạy trên DB scratch mỗi khi có migration mới:
```
alembic upgrade head
alembic downgrade -1
alembic upgrade head
```
Nếu bước nào lỗi, chặn merge. Chi phí thấp (chạy trên DB tạm, vài giây), lợi ích cao (phát hiện `downgrade()` viết sai trước khi cần dùng thật trong tình huống khẩn cấp).
