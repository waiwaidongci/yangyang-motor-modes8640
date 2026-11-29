from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class BlockDecision(BaseModel):
    cluster_id: int
    representative_id: str | None
    members: int
    paused: bool
    retest_same: bool
    order_no: str | None
    transferred_from: UUID | None


class DispatchResult(BaseModel):
    run_id: UUID
    issued: int
    paused: int
    skipped_existing: int
    blocks: list[BlockDecision]


class MaintenanceOrderItem(BaseModel):
    id: UUID
    run_id: UUID
    cluster_id: int
    order_no: str
    representative_id: str
    transferred_from: UUID | None
    evidence: dict[str, Any]
    created_at: datetime
