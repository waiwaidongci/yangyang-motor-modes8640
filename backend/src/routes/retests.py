from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from src.cache import write_allowed
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.retests import RetestInput, RetestItem
from src.services import retest_service


router = APIRouter(prefix="/runs/{run_id}/retests", tags=["Manual retests"])


@router.post("", response_model=RetestItem, status_code=201)
def create_retest(
    run_id: UUID,
    data: RetestInput,
    key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=96)] = None,
    user=Depends(require(Role.ANALYST)),
):
    if not write_allowed(f"retest:{user['id']}", 30):
        raise Problem(429, "retest_limited", "Retest quota reached.")
    item, _created = retest_service.create_retest(run_id, data, user["id"], key)
    return item


@router.get("", response_model=list[RetestItem])
def list_retests(
    run_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return retest_service.list_retests(run_id, limit, offset)


@router.post("/{retest_id}/withdraw", response_model=RetestItem)
def withdraw(retest_id: UUID, run_id: UUID, user=Depends(require(Role.ANALYST))):
    return retest_service.withdraw_retest(retest_id, user["id"])
