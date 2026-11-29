from uuid import UUID

from fastapi import APIRouter, Depends

from src.cache import write_allowed
from src.domain.contract import RESOURCE
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.batches import MergeInput, MergeResult
from src.services import batches


router = APIRouter(prefix=f"/{RESOURCE}", tags=["Combined sweeps"])


@router.post("/combine", response_model=MergeResult, status_code=201)
def combine(data: MergeInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"combine:{user['id']}", 12):
        raise Problem(429, "combine_limited", "Combination quota reached.")
    return batches.combine_batches(data, user["id"])


@router.get("/{dataset_id}/composition", response_model=MergeResult)
def composition(
    dataset_id: UUID,
    _user=Depends(current_user),
):
    return batches.composition(dataset_id)
