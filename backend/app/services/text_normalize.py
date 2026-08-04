import unicodedata


def normalize_vi(text: str) -> str:
    """Bỏ dấu tiếng Việt + lowercase, dùng để lưu/so khớp cột *_normalized.

    NFKD tách được hầu hết dấu thanh/dấu phụ thành combining marks để loại bỏ,
    riêng đ/Đ không decompose (là chữ cái riêng trong Unicode) nên xử lý tay.
    """
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.lower()
