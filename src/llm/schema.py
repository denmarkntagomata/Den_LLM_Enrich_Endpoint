from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class RatingText(str, Enum):
    ONE = "One"
    TWO = "Two"
    THREE = "Three"
    FOUR = "Four"
    FIVE = "Five"


class EnrichRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=2000)
    price_gbp: float = Field(..., gt=0)
    rating_text: RatingText

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("title must not be blank")
        return v


class Category(str, Enum):
    FICTION = "fiction"
    NONFICTION = "nonfiction"
    POETRY = "poetry"
    REFERENCE = "reference"
    OTHER = "other"


class QualityFlag(str, Enum):
    MISSING_DESCRIPTION = "missing_description"
    PRICE_OUTLIER = "price_outlier"
    LOW_RATING = "low_rating"
    AMBIGUOUS_CATEGORY = "ambiguous_category"


class EnrichResponse(BaseModel):
    category: Category
    summary: str = Field(..., max_length=300)
    quality_flags: list[QualityFlag] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
