from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MergeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=120, pattern=r"^[^/\\]+$")
    dataset_ids: list[UUID] = Field(min_length=2, max_length=50)


class MergeResult(BaseModel):
    id: UUID
    name: str
    checksum: str
    row_count: int
    created_at: datetime
    source_count: int
    duplicate_points: int
    sources: list[dict[str, Any]]
