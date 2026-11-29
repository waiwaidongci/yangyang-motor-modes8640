from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.enums import RetestVerdict


class RetestInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    point_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    verdict: RetestVerdict
    note: str = Field(default="", max_length=600)


class RetestItem(BaseModel):
    id: UUID
    run_id: UUID
    cluster_id: int
    point_id: str
    verdict: RetestVerdict
    status: str
    note: str
    created_at: datetime
    withdrawn_at: datetime | None
