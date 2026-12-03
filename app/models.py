"""Data models: the shape every project record must have."""
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


MAX_TEXT_CHARS = 300


class SourceRef(BaseModel):
    """Where a record came from, so any answer can cite it."""
    file: str
    sheet: Optional[str] = None
    row: Optional[int] = None
    page: Optional[int] = None
    quote: Optional[str] = None


class Activity(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=1)
    owner: Optional[str] = None
    is_milestone: bool = False
    planned_finish: Optional[date] = None
    forecast_finish: Optional[date] = None
    actual_finish: Optional[date] = None
    percent_complete: Optional[float] = Field(default=None, ge=0, le=100)
    blocker: Optional[str] = None
    source: SourceRef

    @field_validator("name", "owner", "blocker", mode="before")
    @classmethod
    def strip_text(cls, v):
        """Tidies text and caps its length, so one huge cell cannot flood reports or prompts."""
        if isinstance(v, str):
            v = " ".join(v.split())
            if len(v) > MAX_TEXT_CHARS:
                v = v[:MAX_TEXT_CHARS - 1] + "…"
            return v or None
        return v

    @model_validator(mode="after")
    def finished_means_complete(self):
        if self.actual_finish and self.percent_complete is not None and self.percent_complete < 100:
            raise ValueError("actual_finish is set but percent_complete is below 100")
        return self
