from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import User
from app.schemas.commerce import AddCartItemRequest, UpdateCartItemRequest
from app.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(
    prefix="/api/cart",
    tags=["Cart"],
)


@router.get("")
def view_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_cart(db, user)


@router.post("/items")
def add_cart_item(
    request: AddCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return add_item_to_cart(
        db=db,
        user=user,
        dish_id=request.dish_id,
        quantity=request.quantity,
    )


@router.patch("/items/{item_id}")
def update_cart_item(
    item_id: str,
    request: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_cart_item_quantity(
        db=db,
        user=user,
        item_id=item_id,
        quantity=request.quantity,
    )


@router.delete("/items/{item_id}")
def delete_cart_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return remove_cart_item(db=db, user=user, item_id=item_id)


@router.delete("")
def empty_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return clear_cart(db=db, user=user)