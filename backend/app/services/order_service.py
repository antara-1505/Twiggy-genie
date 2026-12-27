from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.guardrails.rules import (
    HIGH_VALUE_THRESHOLD,
    check_budget,
    validate_dish_for_user,
)
from app.models.models import (
    Address,
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderEvent,
    OrderItem,
    Restaurant,
    User,
)

ORDER_LIFECYCLE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

CANCELLABLE_STATES = {"PLACED", "ACCEPTED"}
CONFIRMATION_TTL_MINUTES = 10


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _get_active_cart(db: Session, user_id: str) -> Cart | None:
    return db.scalars(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish))
        .where(Cart.user_id == user_id, Cart.status == "ACTIVE")
    ).first()


def _build_cart_snapshot(cart: Cart) -> tuple[dict, int]:
    """Build a deterministic snapshot using live DB prices."""
    items = []
    total = 0
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        unit_price = item.dish.price
        line_total = unit_price * item.quantity
        total += line_total
        items.append(
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": unit_price,
                "line_total": line_total,
            }
        )
    snapshot = {
        "restaurant_id": cart.restaurant_id,
        "items": items,
    }
    return snapshot, total


def _validate_cart_items(db: Session, user: User, cart: Cart) -> Restaurant:
    if not cart.items:
        raise HTTPException(status_code=400, detail="Cart is empty.")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found.")

    for item in cart.items:
        dish = item.dish or db.get(Dish, item.dish_id)
        if dish is None:
            raise HTTPException(
                status_code=404, detail=f"Dish '{item.dish_id}' no longer exists."
            )
        validate_dish_for_user(user, dish, restaurant)

    return restaurant


def _resolve_address_snapshot(db: Session, user: User) -> dict:
    address = db.scalars(
        select(Address)
        .where(Address.user_id == user.id)
        .order_by(Address.is_default.desc())
    ).first()

    if address is not None:
        return {
            "address_text": address.address_text,
            "latitude": address.latitude,
            "longitude": address.longitude,
        }

    return {
        "address_text": f"Default delivery location, {user.city}",
        "latitude": None,
        "longitude": None,
    }


def _serialize_order(order: Order) -> dict:
    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "status": order.status,
        "total": order.total,
        "address_snapshot": order.address_snapshot,
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "id": item.id,
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.unit_price * item.quantity,
            }
            for item in order.items
        ],
        "events": [
            {
                "status": event.status,
                "created_at": event.created_at.isoformat(),
            }
            for event in sorted(order.events, key=lambda e: e.created_at)
        ],
    }


def preview_order(db: Session, user: User) -> dict:
    cart = _get_active_cart(db, user.id)
    if cart is None or not cart.items:
        raise HTTPException(status_code=400, detail="Your cart is empty.")

    restaurant = _validate_cart_items(db, user, cart)
    snapshot, total = _build_cart_snapshot(cart)
    budget_status = check_budget(user, total)
    expires_at = _utcnow() + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        cart_snapshot=snapshot,
        total=total,
        expires_at=expires_at,
        used=False,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at.isoformat(),
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": snapshot["items"],
        "total": total,
        "budget_status": budget_status,
        "requires_high_value_approval": total > HIGH_VALUE_THRESHOLD,
        "requires_user_confirmation": True,
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_approved: bool = False,
) -> dict:
    # Lock the confirmation row to prevent concurrent reuse
    confirmation = db.scalars(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    ).first()

    if confirmation is None or confirmation.user_id != user.id:
        raise HTTPException(status_code=400, detail="Invalid confirmation ID.")

    if confirmation.used:
        raise HTTPException(
            status_code=400, detail="Confirmation ID has already been used."
        )

    if confirmation.expires_at <= _utcnow():
        raise HTTPException(
            status_code=400,
            detail="Confirmation ID has expired. Please preview your order again.",
        )

    cart = _get_active_cart(db, user.id)
    if cart is None or cart.id != confirmation.cart_id or not cart.items:
        raise HTTPException(
            status_code=400,
            detail="Active cart does not match this confirmation. Please preview again.",
        )

    # Re-validate guardrails in case restaurant closed or profile changed
    _validate_cart_items(db, user, cart)

    # Verify cart was not modified after preview
    current_snapshot, current_total = _build_cart_snapshot(cart)
    if current_snapshot != confirmation.cart_snapshot or current_total != confirmation.total:
        raise HTTPException(
            status_code=400,
            detail="Cart changed after preview. Please run preview_order again.",
        )

    # Enforce ₹2,000 high-value approval gate
    if current_total > HIGH_VALUE_THRESHOLD and not high_value_approved:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Order total (₹{current_total}) exceeds ₹{HIGH_VALUE_THRESHOLD}. "
                "Explicit high-value approval is required."
            ),
        )

    address_snapshot = _resolve_address_snapshot(db, user)

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        status="PLACED",
        total=current_total,
        address_snapshot=address_snapshot,
    )
    db.add(order)
    db.flush()

    for item in current_snapshot["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
        )

    db.add(OrderEvent(order_id=order.id, status="PLACED"))

    # Consume confirmation and close cart atomically
    confirmation.used = True
    cart.status = "ORDERED"

    db.commit()

    created_order = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.id == order.id)
    ).one()

    return _serialize_order(created_order)


def list_orders(db: Session, user: User) -> list[dict]:
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()
    return [_serialize_order(o) for o in orders]


def get_order(db: Session, user: User, order_id: str) -> dict:
    order = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).first()

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    return _serialize_order(order)


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).first()

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    if order.status not in CANCELLABLE_STATES:
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be cancelled once it is in '{order.status}' state.",
        )

    order.status = "CANCELLED"
    db.add(OrderEvent(order_id=order.id, status="CANCELLED"))
    db.commit()
    db.refresh(order)

    return _serialize_order(order)


def advance_order_status(db: Session, user: User, order_id: str) -> dict:
    """Deterministic simulator step for testing order lifecycle transitions."""
    order = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.id == order_id, Order.user_id == user.id)
    ).first()

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    if order.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="Cannot advance a cancelled order.")

    if order.status == ORDER_LIFECYCLE[-1]:
        return _serialize_order(order)

    next_index = ORDER_LIFECYCLE.index(order.status) + 1
    next_status = ORDER_LIFECYCLE[next_index]
    order.status = next_status
    db.add(OrderEvent(order_id=order.id, status=next_status))
    db.commit()
    db.refresh(order)

    return _serialize_order(order)