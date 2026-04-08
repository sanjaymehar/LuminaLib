import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from models.base import SummaryStatus


class BookCreateMeta(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    author: str = Field(min_length=1, max_length=300)
    description: str | None = None
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v: list[str]) -> list[str]:
        return sorted({t.strip().lower() for t in v if t.strip()})


class BookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    author: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return sorted({t.strip().lower() for t in v if t.strip()})


class BookOut(BaseModel):
    id: uuid.UUID
    title: str
    author: str
    description: str | None
    content_type: str
    file_size: int
    summary: str | None
    summary_status: SummaryStatus
    tags: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PaginatedBooks(BaseModel):
    items: list[BookOut]
    total: int
    skip: int
    limit: int


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    body: str = Field(min_length=1, max_length=8000)


class ReviewOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    book_id: uuid.UUID
    rating: int
    body: str
    created_at: datetime

    model_config = {"from_attributes": True}


class BookAnalysisOut(BaseModel):
    book_id: uuid.UUID
    rolling_consensus: str | None
    updated_at: datetime | None


class RecommendationItem(BaseModel):
    book_id: uuid.UUID
    title: str
    author: str
    score: float
    reason: str
