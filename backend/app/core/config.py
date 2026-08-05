from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_JWT_SECRET = "change-me-in-dev"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "postgresql+psycopg://library:library@localhost:5432/library"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    JWT_SECRET: str = _DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    AUTH_PROVIDER: str = "local"

    # OIDC (Keycloak) — song song với local, không thay thế. 2 URL khác nhau
    # vì trình duyệt (máy host) và backend (container podman) nhìn thấy
    # Keycloak ở 2 địa chỉ khác nhau — y hệt pattern MINIO_ENDPOINT phía dưới:
    #   OIDC_ISSUER_URL: browser dùng để redirect /authorize, và dùng so khớp
    #     claim "iss" trong ID token trả về (phải khớp "frontend URL" cấu
    #     hình trong Keycloak realm).
    #   OIDC_INTERNAL_ISSUER_URL: backend tự gọi server-to-server (đổi code
    #     lấy token, tải JWKS) — override riêng cho backend trong
    #     podman-compose.yml, giống MINIO_ENDPOINT.
    OIDC_ISSUER_URL: str = "http://localhost:8081/realms/library-poc"
    OIDC_INTERNAL_ISSUER_URL: str = "http://keycloak:8080/realms/library-poc"
    OIDC_CLIENT_ID: str = "library-poc-backend"
    OIDC_CLIENT_SECRET: str = "change-me-in-dev"
    OIDC_REDIRECT_URI: str = "http://localhost:8080/auth/oidc/callback"
    OIDC_FRONTEND_CALLBACK_URL: str = "http://localhost:5173/auth/oidc/callback"

    LOAN_PERIOD_DAYS: int = 14

    # Ngưỡng tự động duyệt phiếu mượn khi không có phiếu nào khác đang chờ
    # cho cùng đầu sách (xem services/loans.py::compute_auto_approve_at).
    AUTO_APPROVE_ABUNDANT_COPIES_THRESHOLD: int = 3
    AUTO_APPROVE_ABUNDANT_MINUTES: int = 2
    AUTO_APPROVE_NORMAL_MINUTES: int = 120
    AUTO_APPROVE_CAUTIOUS_MINUTES: int = 1440
    AUTO_APPROVE_POPULARITY_WINDOW_DAYS: int = 90
    AUTO_APPROVE_POPULARITY_THRESHOLD: int = 3

    # Hàng đợi giữ chỗ khi hết bản sao trống (services/reservations.py). Thời
    # gian tối đa giữ 1 bản sao cho người đầu hàng trước khi tự nhường người
    # kế tiếp — lazy-check (maybe_expire_reservation), không cron, cùng
    # pattern với Loan.auto_approve_at.
    RESERVATION_PICKUP_HOURS: int = 72

    MAX_BULK_IMPORT_ROWS: int = 500

    # Trích xuất metadata từ PDF lúc thêm sách/tài liệu (xem
    # services/metadata_extraction.py) — giới hạn dung lượng để tránh OCR
    # treo lâu/tốn RAM, và chỉ đọc/OCR N trang đầu (đủ cho tiêu đề/DOI/ISBN,
    # không cần xử lý cả file dài).
    MAX_PDF_EXTRACT_SIZE_MB: int = 20
    PDF_EXTRACT_MAX_PAGES: int = 2

    # Audit log tự xoá dòng cũ hơn ngưỡng này mỗi lần ghi dòng mới (xem
    # services/audit.py::log_action) — không cần cron riêng. Mặc định 24h
    # hợp dev (test nhiều, không cần giữ lâu); lên prod đặt qua .env/env var
    # thật, vd 2160 (~90 ngày), không cần đổi code.
    AUDIT_LOG_RETENTION_HOURS: int = 24

    CORS_ORIGINS: str = "http://localhost:5173"
    AUTH_RATE_LIMIT: str = "10/minute"

    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "library-digital-resources"
    MINIO_SECURE: bool = False

    @model_validator(mode="after")
    def _guard_default_jwt_secret(self) -> "Settings":
        if self.ENVIRONMENT != "development" and self.JWT_SECRET == _DEFAULT_JWT_SECRET:
            raise ValueError(
                "JWT_SECRET vẫn là giá trị mặc định dev trong khi ENVIRONMENT != 'development' — "
                "phải đặt JWT_SECRET riêng trước khi chạy ngoài môi trường dev."
            )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
