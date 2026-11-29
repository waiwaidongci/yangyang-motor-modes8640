from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.cache import write_allowed
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.maintenance import DispatchResult, MaintenanceOrderItem
from src.services import dispatch_service


router = APIRouter(tags=["Maintenance orders"])


@router.post("/api/runs/{run_id}/dispatch", response_model=DispatchResult, status_code=200)
def dispatch(run_id: UUID, user=Depends(require(Role.REVIEWER))):
    if not write_allowed(f"dispatch:{user['id']}", 20):
        raise Problem(429, "dispatch_limited", "Dispatch quota reached.")
    return dispatch_service.dispatch(run_id, user["id"])


@router.get("/api/maintenance-orders", response_model=list[MaintenanceOrderItem])
def list_orders(
    run_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return dispatch_service.list_orders(run_id, limit, offset)


@router.get("/api/maintenance-orders/by-number/{order_no}", response_model=MaintenanceOrderItem | list[MaintenanceOrderItem])
def readback(order_no: str, run_id: UUID | None = None, _user=Depends(current_user)):
    return dispatch_service.readback(order_no, run_id)


@router.get("/api/maintenance-orders/{order_id}", response_model=MaintenanceOrderItem)
def order_detail(order_id: UUID, _user=Depends(current_user)):
    return dispatch_service.order_detail(order_id)
