from pydantic import BaseModel


class ExtractedMetadataOut(BaseModel):
    title: str | None
    isbn: str | None
    doi: str | None
    publisher: str | None
    published_year: int | None
    abstract: str | None
    matched_author_ids: list[int]
    suggested_author_names: list[str]
    created_author_names: list[str]
    source: str
