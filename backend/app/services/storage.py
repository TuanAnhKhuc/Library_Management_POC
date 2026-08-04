import json
from typing import BinaryIO

from minio import Minio

from app.core.config import settings

# region cố định: một số thao tác MinIO SDK tự gọi mạng để tra region của
# bucket nếu không biết trước — set cứng region bỏ qua hẳn bước tra cứu này.
_internal_client = Minio(
    settings.MINIO_ENDPOINT,
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=settings.MINIO_SECURE,
    region="us-east-1",
)


def _anonymous_read_policy(bucket: str) -> str:
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{bucket}/*"],
                }
            ],
        }
    )


def ensure_bucket(bucket: str | None = None) -> None:
    bucket = bucket or settings.MINIO_BUCKET
    if not _internal_client.bucket_exists(bucket):
        _internal_client.make_bucket(bucket)
    # Bucket chỉ đọc ẩn danh được TRONG MẠNG NỘI BỘ docker compose — port S3 API
    # của MinIO không expose ra host (xem podman-compose.yml), nên "ẩn danh" ở
    # đây chỉ nghĩa "không cần ký lại HMAC" giữa edge/backend và MinIO, không
    # phải public Internet. Việc xác thực người dùng vẫn do backend đảm nhiệm
    # đầy đủ (Depends(get_current_user)) trước khi trả X-Accel-Redirect.
    _internal_client.set_bucket_policy(bucket, _anonymous_read_policy(bucket))


def put_object(
    object_key: str, data: BinaryIO, length: int, content_type: str, bucket: str | None = None
) -> None:
    bucket = bucket or settings.MINIO_BUCKET
    _internal_client.put_object(bucket, object_key, data=data, length=length, content_type=content_type)


def delete_object(object_key: str, bucket: str | None = None) -> None:
    bucket = bucket or settings.MINIO_BUCKET
    _internal_client.remove_object(bucket, object_key)


def object_exists(object_key: str, bucket: str | None = None) -> bool:
    bucket = bucket or settings.MINIO_BUCKET
    try:
        _internal_client.stat_object(bucket, object_key)
        return True
    except Exception:
        return False


def ping() -> bool:
    """Kiểm tra MinIO còn phản hồi được không — dùng cho /health."""
    try:
        _internal_client.bucket_exists(settings.MINIO_BUCKET)
        return True
    except Exception:
        return False
