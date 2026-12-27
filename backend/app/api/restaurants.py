from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.guardrails.rules import check_allergens, check_diet
from app.models.models import Dish, Restaurant, User
from app.services.search_service import (
    calculate_distance_km,
    calculate_eta_minutes,
    resolve_user_coordinates,
    search_safe_restaurants,
)


router = APIRouter(
    prefix="/api/restaurants",
    tags=["Restaurants"],
)


@router.get("")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: int | None = Query(default=None, ge=0),
    max_eta: int | None = Query(default=None, ge=1),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if min_spice is not None and max_spice is not None and min_spice > max_spice:
        raise HTTPException(
            status_code=400,
            detail="min_spice cannot be greater than max_spice.",
        )

    return search_safe_restaurants(
        db=db,
        user=user,
        city=city,
        cuisine=cuisine,
        veg_type=veg_type,
        max_price=max_price,
        max_eta=max_eta,
        spice_level=spice_level,
        min_spice=min_spice,
        max_spice=max_spice,
        min_rating=min_rating,
    )


@router.get("/{restaurant_id}")
def get_restaurant(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    user_lat, user_lng = resolve_user_coordinates(
        db, user, city_override=restaurant.city
    )
    distance_km = calculate_distance_km(
        user_lat, user_lng, restaurant.latitude, restaurant.longitude
    )

    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": restaurant.description,
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
        "distance_km": round(distance_km, 2),
    }


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    safe_only: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    user_lat, user_lng = resolve_user_coordinates(
        db, user, city_override=restaurant.city
    )
    distance_km = calculate_distance_km(
        user_lat, user_lng, restaurant.latitude, restaurant.longitude
    )

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == restaurant_id)
        .all()
    )

    filtered_dishes = []
    for d in dishes:
        ok_diet, diet_msg = check_diet(user, d)
        ok_allergy, allergy_msg = check_allergens(user, d)
        is_safe = ok_diet and ok_allergy

        if safe_only and not is_safe:
            continue

        filtered_dishes.append(
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "estimated_delivery_minutes": calculate_eta_minutes(
                    d.prep_minutes, distance_km
                ),
                "rating": d.rating,
                "is_safe": is_safe,
                "safety_warnings": [
                    msg for msg in (diet_msg, allergy_msg) if msg
                ],
            }
        )

    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant.name,
        "is_open": restaurant.is_open,
        "distance_km": round(distance_km, 2),
        "dishes": filtered_dishes,
    }