"""Nạp dữ liệu mẫu cho môi trường dev/demo (dev-only, không expose qua API).

Tái dùng thẳng `services.bulk_import.import_items()` — cùng đường xử lý với
tính năng "Nhập hàng loạt qua Excel" trên UI, không viết logic insert riêng.
Chạy được nhiều lần: dòng nào trùng ISBN/DOI sẽ bị bulk-import tự báo lỗi
(best-effort, không chặn các dòng còn lại) chứ không làm script crash.

Toàn bộ tên tác giả là placeholder rõ ràng (kiểu "Nguyễn Văn A"), không nhằm
mô tả cá nhân thật ngoài đời.

Usage:
    python -m scripts.seed_sample_data
"""

from app.auth.local import EmailAlreadyRegistered, LocalAuthProvider
from app.core.db import SessionLocal
from app.models.user import UserRole
from app.services.bulk_import import import_items

# (email, password, display_name, role) — tài khoản demo cố định, dùng cho
# tài liệu docs/dev-access-guide.md. Không dùng ngoài môi trường dev/test.
DEMO_ACCOUNTS = [
    ("admin@thuvien.demo", "Demo12345!", "Admin Demo", UserRole.admin),
    ("librarian@thuvien.demo", "Demo12345!", "Cán bộ Demo", UserRole.librarian),
    ("student@thuvien.demo", "Demo12345!", "Học viên Demo", UserRole.student),
]

SAMPLE_ROWS = [
    {
        "loai": "book", "tieu_de": "Nhập môn Cấu trúc Dữ liệu và Giải thuật",
        "isbn": "978-604-1-00001-1", "nha_xuat_ban": "NXB Đại học Quốc gia Hà Nội",
        "nam_xuat_ban": 2022, "ngon_ngu": "vi",
        "tac_gia": "Nguyễn Văn An; Trần Thị Bình", "danh_muc": "Công nghệ thông tin",
        "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Cơ sở dữ liệu quan hệ và ứng dụng",
        "isbn": "978-604-1-00002-8", "nha_xuat_ban": "NXB Bách Khoa",
        "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Trần Thị Bình", "danh_muc": "Công nghệ thông tin", "so_ban_sao": 2,
    },
    {
        "loai": "book", "tieu_de": "Trí tuệ nhân tạo: Lý thuyết và thực hành",
        "isbn": "978-604-1-00003-5", "nha_xuat_ban": "NXB Khoa học Kỹ thuật",
        "nam_xuat_ban": 2023, "ngon_ngu": "vi",
        "tac_gia": "Lê Minh Cường", "danh_muc": "Công nghệ thông tin", "so_ban_sao": 2,
    },
    {
        "loai": "thesis", "tieu_de": "Luận văn Thạc sĩ: Ứng dụng học sâu trong nhận dạng ảnh y tế",
        "doi": "10.9999/libpoc-seed-04", "nam_xuat_ban": 2023, "ngon_ngu": "vi",
        "tac_gia": "Phạm Thị Dung", "danh_muc": "Công nghệ thông tin", "so_ban_sao": 1,
    },
    {
        "loai": "book", "tieu_de": "Giáo trình Văn học Việt Nam hiện đại",
        "isbn": "978-604-2-00005-2", "nha_xuat_ban": "NXB Giáo dục",
        "nam_xuat_ban": 2020, "ngon_ngu": "vi",
        "tac_gia": "Hoàng Văn Em", "danh_muc": "Văn học", "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Thi pháp học và phê bình văn học",
        "isbn": "978-604-2-00006-9", "nha_xuat_ban": "NXB Văn học",
        "nam_xuat_ban": 2019, "ngon_ngu": "vi",
        "tac_gia": "Ngô Thị Phương", "danh_muc": "Văn học", "so_ban_sao": 2,
    },
    {
        "loai": "paper", "tieu_de": "Khuynh hướng hiện thực trong văn xuôi Việt Nam sau 1986",
        "doi": "10.9999/libpoc-seed-07", "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Đỗ Văn Giang", "danh_muc": "Văn học", "so_ban_sao": 1,
    },
    {
        "loai": "book", "tieu_de": "Nguyên lý Kinh tế học vi mô",
        "isbn": "978-604-3-00008-6", "nha_xuat_ban": "NXB Kinh tế Quốc dân",
        "nam_xuat_ban": 2022, "ngon_ngu": "vi",
        "tac_gia": "Vũ Thị Hà", "danh_muc": "Kinh tế học", "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Kinh tế vĩ mô: Lý thuyết và chính sách",
        "isbn": "978-604-3-00009-3", "nha_xuat_ban": "NXB Thống kê",
        "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Bùi Văn Inh", "danh_muc": "Kinh tế học", "so_ban_sao": 2,
    },
    {
        "loai": "thesis",
        "tieu_de": "Luận án Tiến sĩ: Tác động của chuyển đổi số đến năng suất doanh nghiệp vừa và nhỏ",
        "doi": "10.9999/libpoc-seed-10", "nam_xuat_ban": 2023, "ngon_ngu": "vi",
        "tac_gia": "Đặng Thị Kim", "danh_muc": "Kinh tế học", "so_ban_sao": 1,
    },
    {
        "loai": "book", "tieu_de": "Giải tích 1 - Hàm một biến",
        "isbn": "978-604-4-00011-0", "nha_xuat_ban": "NXB Đại học Quốc gia TP.HCM",
        "nam_xuat_ban": 2020, "ngon_ngu": "vi",
        "tac_gia": "Nguyễn Văn Long", "danh_muc": "Toán học", "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Đại số tuyến tính và ứng dụng",
        "isbn": "978-604-4-00012-7", "nha_xuat_ban": "NXB Giáo dục",
        "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Trần Văn Minh", "danh_muc": "Toán học", "so_ban_sao": 2,
    },
    {
        "loai": "book", "tieu_de": "Vật lý đại cương - Cơ và Nhiệt",
        "isbn": "978-604-5-00013-4", "nha_xuat_ban": "NXB Bách Khoa",
        "nam_xuat_ban": 2022, "ngon_ngu": "vi",
        "tac_gia": "Lê Thị Ngọc", "danh_muc": "Vật lý", "so_ban_sao": 2,
    },
    {
        "loai": "paper", "tieu_de": "Khảo sát tính chất quang của vật liệu bán dẫn ZnO pha tạp",
        "doi": "10.9999/libpoc-seed-14", "nam_xuat_ban": 2022, "ngon_ngu": "vi",
        "tac_gia": "Phạm Văn Oanh", "danh_muc": "Vật lý", "so_ban_sao": 1,
    },
    {
        "loai": "book", "tieu_de": "Đại cương Lịch sử Việt Nam",
        "isbn": "978-604-6-00015-1", "nha_xuat_ban": "NXB Giáo dục",
        "nam_xuat_ban": 2019, "ngon_ngu": "vi",
        "tac_gia": "Nguyễn Thị Phượng", "danh_muc": "Lịch sử", "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Lịch sử thế giới cận đại",
        "isbn": "978-604-6-00016-8", "nha_xuat_ban": "NXB Chính trị Quốc gia",
        "nam_xuat_ban": 2020, "ngon_ngu": "vi",
        "tac_gia": "Hoàng Văn Quang", "danh_muc": "Lịch sử", "so_ban_sao": 2,
    },
    {
        "loai": "book", "tieu_de": "Dẫn luận Ngôn ngữ học",
        "isbn": "978-604-7-00017-5", "nha_xuat_ban": "NXB Đại học Sư phạm",
        "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Trần Thị Sương", "danh_muc": "Ngôn ngữ học", "so_ban_sao": 2,
    },
    {
        "loai": "thesis", "tieu_de": "Luận văn Thạc sĩ: Đặc điểm ngữ nghĩa của thành ngữ tiếng Việt",
        "doi": "10.9999/libpoc-seed-18", "nam_xuat_ban": 2022, "ngon_ngu": "vi",
        "tac_gia": "Lý Văn Tâm", "danh_muc": "Ngôn ngữ học", "so_ban_sao": 1,
    },
    {
        "loai": "book", "tieu_de": "Giáo trình Triết học Mác - Lênin",
        "isbn": "978-604-8-00019-9", "nha_xuat_ban": "NXB Chính trị Quốc gia",
        "nam_xuat_ban": 2021, "ngon_ngu": "vi",
        "tac_gia": "Nguyễn Văn Uy", "danh_muc": "Triết học", "so_ban_sao": 3,
    },
    {
        "loai": "book", "tieu_de": "Nhập môn Logic học",
        "isbn": "978-604-8-00020-5", "nha_xuat_ban": "NXB Đại học Quốc gia Hà Nội",
        "nam_xuat_ban": 2020, "ngon_ngu": "vi",
        "tac_gia": "Đinh Thị Vân", "danh_muc": "Triết học", "so_ban_sao": 2,
    },
]


def _seed_demo_accounts(db) -> None:
    provider = LocalAuthProvider()
    for email, password, display_name, role in DEMO_ACCOUNTS:
        try:
            user = provider.register(
                db, email=email, password=password, display_name=display_name, role=role
            )
            print(f"  + tạo tài khoản demo: {email} (role={user.role.value})")
        except EmailAlreadyRegistered:
            print(f"  = tài khoản demo đã tồn tại: {email}")


def main() -> None:
    db = SessionLocal()
    try:
        print("== Tài khoản demo ==")
        _seed_demo_accounts(db)

        print("== Dữ liệu catalog mẫu ==")
        result = import_items(db, SAMPLE_ROWS)
        print(f"  Đã tạo {result.created} đầu sách/tài liệu, lỗi {result.failed} dòng")
        for err in result.errors:
            print(f"    - dòng {err.row}: {err.message}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
