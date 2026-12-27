from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.guardrails.rules import check_budget, validate_dish_for_user
from app.models.models import Cart, CartItem, Dish, Restaurant, User


def _get_active_cart(db: Session, user_id: str) -> Cart | None:
    return db.scalars(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish))
        .where(Cart.user_id == user_id, Cart.status == "ACTIVE")
    ).first()


def _serialize_cart(db: Session, user: User, cart: Cart | None) -> dict:
    if cart is None or not cart.items:
        return {
            "cart_id": None,
            "restaurant_id": None,
            "restaurant_name": None,
            "items": [],
            "total": 0,
            "budget_status": check_budget(user, 0),
        }

    restaurant = db.get(Restaurant, cart.restaurant_id)
    items_payload = []
    total = 0

    for item in cart.items:
        # Always trust live DB price from the Dish record
        unit_price = item.dish.price
        line_total = unit_price * item.quantity
        total += line_total
        items_payload.append(
            {
                "id": item.id,
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": unit_price,
                "line_total": line_total,
            }
        )

    return {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "items": items_payload,
        "total": total,
        "budget_status": check_budget(user, total),
    }


def get_cart(db: Session, user: User) -> dict:
    cart = _get_active_cart(db, user.id)
    return _serialize_cart(db, user, cart)


def add_item_to_cart(
    db: Session, user: User, dish_id: str, quantity: int
) -> dict:
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail=f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found.")

    # Guardrail check: open status, diet, and allergens
    validate_dish_for_user(user, dish, restaurant)

    cart = _get_active_cart(db, user.id)

    # Single-restaurant rule: reject with 409 Conflict if switching restaurants
    if cart is not None and cart.restaurant_id != dish.restaurant_id:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Active cart already contains items from restaurant '{cart.restaurant_id}'. "
                "Clear your cart before adding dishes from a different restaurant."
            ),
        )

    if cart is None:
        cart = Cart(
            user_id=user.id,
            restaurant_id=dish.restaurant_id,
            status="ACTIVE",
        )
        db.add(cart)
        db.flush()

    existing_item = db.scalars(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id,
        )
    ).first()

    if existing_item is not None:
        existing_item.quantity += quantity
        existing_item.unit_price = dish.price
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )

    db.commit()
    refreshed_cart = _get_active_cart(db, user.id)
    return _serialize_cart(db, user, refreshed_cart)


def update_cart_item_quantity(
    db: Session, user: User, item_id: str, quantity: int
) -> dict:
    # Enforce user ownership via join on Cart.user_id and ACTIVE status
    item = db.scalars(
        select(CartItem)
        .join(Cart, CartItem.cart_id == Cart.id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
            Cart.status == "ACTIVE",
        )
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found.")

    dish = db.get(Dish, item.dish_id)
    restaurant = db.get(Restaurant, dish.restaurant_id) if dish else None
    if dish is None or restaurant is None:
        raise HTTPException(status_code=404, detail="Dish or restaurant no longer exists.")

    # Re-validate guardrails before updating
    validate_dish_for_user(user, dish, restaurant)

    item.quantity = quantity
    item.unit_price = dish.price
    db.commit()

    refreshed_cart = _get_active_cart(db, user.id)
    return _serialize_cart(db, user, refreshed_cart)


def remove_cart_item(db: Session, user: User, item_id: str) -> dict:
    item = db.scalars(
        select(CartItem)
        .join(Cart, CartItem.cart_id == Cart.id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == user.id,
            Cart.status == "ACTIVE",
        )
    ).first()

    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found.")

    cart_id = item.cart_id
    db.delete(item)
    db.flush()

    # If the cart is now empty, delete it so the user can order from any restaurant next
    remaining = db.scalars(
        select(CartItem).where(CartItem.cart_id == cart_id)
    ).first()
    if remaining is None:
        cart = db.get(Cart, cart_id)
        if cart is not None:
            db.delete(cart)

    db.commit()
    refreshed_cart = _get_active_cart(db, user.id)
    return _serialize_cart(db, user, refreshed_cart)


def clear_cart(db: Session, user: User) -> dict:
    cart = _get_active_cart(db, user.id)
    if cart is not None:
        db.delete(cart)
        db.commit()

    return _serialize_cart(db, user, None)