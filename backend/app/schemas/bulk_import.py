from pydantic import BaseModel


class BulkImportRowError(BaseModel):
    row: int
    message: str


class BulkImportResult(BaseModel):
    created: int
    failed: int
    errors: list[BulkImportRowError]
    created_item_ids: list[int]
