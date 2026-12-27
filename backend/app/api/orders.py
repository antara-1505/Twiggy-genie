from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import User
from app.schemas.commerce import PlaceOrderRequest
from app.services.order_service import (
    advance_order_status,
    cancel_order,
    get_order,
    list_orders,
    place_order,
    preview_order,
)

router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"],
)


@router.post("/preview")
def create_order_preview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return preview_order(db=db, user=user)


@router.post("")
def create_order(
    request: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return place_order(
        db=db,
        user=user,
        confirmation_id=request.confirmation_id,
        high_value_approved=request.high_value_approved,
    )


@router.get("")
def get_user_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_orders(db=db, user=user)


@router.get("/{order_id}")
def track_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_order(db=db, user=user, order_id=order_id)


@router.post("/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cancel_order(db=db, user=user, order_id=order_id)


@router.post("/{order_id}/advance")
def advance_user_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return advance_order_status(db=db, user=user, order_id=order_id)