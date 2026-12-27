from math import atan2, cos, radians, sin, sqrt
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.guardrails.rules import check_allergens, check_diet
from app.models.models import Address, Restaurant, User

# Deterministic city-center fallback coordinates when a user has no saved Address
CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
}

VEG_TYPE_ALIASES: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "non-vegetarian": "nonveg",
    "egg": "egg",
    "eggetarian": "eggetarian",
    "jain": "jain",
}

# 21 km/h == 0.35 km/min
TRAVEL_SPEED_KM_PER_MIN = 0.35


def normalize_veg_type(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip().lower()
    return VEG_TYPE_ALIASES.get(cleaned)


def calculate_distance_km(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    earth_radius_km = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    )
    return 2 * earth_radius_km * atan2(sqrt(a), sqrt(1 - a))


def calculate_eta_minutes(prep_minutes: int, distance_km: float) -> int:
    travel_minutes = distance_km / TRAVEL_SPEED_KM_PER_MIN
    return round(prep_minutes + travel_minutes)


def resolve_user_coordinates(
    db: Session, user: User, city_override: str | None = None
) -> tuple[float, float]:
    address = db.scalars(
        select(Address)
        .where(Address.user_id == user.id)
        .order_by(Address.is_default.desc())
    ).first()

    if address is not None:
        return address.latitude, address.longitude

    target_city = (city_override or user.city or "bengaluru").strip().lower()
    return CITY_COORDS.get(target_city, CITY_COORDS["bengaluru"])


def search_safe_restaurants(
    db: Session,
    user: User,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: int | None = None,
    max_eta: int | None = None,
    spice_level: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    min_rating: float | None = None,
) -> list[dict]:
    target_city = (city or user.city or "").strip()
    user_lat, user_lng = resolve_user_coordinates(db, user, city_override=target_city)

    # Guard against callers mistakenly putting diet labels into `cuisine`
    cuisine_as_veg = normalize_veg_type(cuisine)
    if cuisine_as_veg is not None:
        if veg_type is None:
            veg_type = cuisine_as_veg
        cuisine = None

    requested_veg_type = normalize_veg_type(veg_type) if veg_type is not None else None
    unknown_veg_filter = veg_type is not None and requested_veg_type is None

    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.is_open.is_(True))
    )

    if target_city:
        stmt = stmt.where(Restaurant.city.ilike(target_city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    restaurants = db.scalars(stmt).all()
    results: list[dict] = []

    for restaurant in restaurants:
        if unknown_veg_filter:
            continue

        distance_km = calculate_distance_km(
            user_lat, user_lng, restaurant.latitude, restaurant.longitude
        )

        matching_dishes: list[dict] = []
        for dish in restaurant.dishes:
            # 1. Mandatory profile safety guardrails (always authoritative)
            ok_diet, _ = check_diet(user, dish)
            if not ok_diet:
                continue

            ok_allergy, _ = check_allergens(user, dish)
            if not ok_allergy:
                continue

            # 2. Optional dish-type narrowing (cannot bypass profile diet)
            if requested_veg_type is not None:
                dish_vt = dish.veg_type.strip().lower()
                if requested_veg_type == "jain":
                    if not dish.jain_friendly:
                        continue
                elif requested_veg_type == "eggetarian":
                    if dish_vt not in ("veg", "egg"):
                        continue
                elif dish_vt != requested_veg_type:
                    continue

            # 3. Optional price & spice filters (dataset `spice_level` is 0–5)
            if max_price is not None and dish.price > max_price:
                continue
            if spice_level is not None and dish.spice_level != spice_level:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue
            if max_spice is not None and dish.spice_level > max_spice:
                continue

            eta_minutes = calculate_eta_minutes(dish.prep_minutes, distance_km)
            if max_eta is not None and eta_minutes > max_eta:
                continue

            matching_dishes.append(
                {
                    "id": dish.id,
                    "name": dish.name,
                    "veg_type": dish.veg_type,
                    "jain_friendly": dish.jain_friendly,
                    "spice_level": dish.spice_level,
                    "allergens": dish.allergens,
                    "price": dish.price,
                    "prep_minutes": dish.prep_minutes,
                    "estimated_delivery_minutes": eta_minutes,
                    "rating": dish.rating,
                }
            )

        if not matching_dishes:
            continue

        matching_dishes.sort(key=lambda d: (-d["rating"], d["price"]))
        fastest_eta = min(d["estimated_delivery_minutes"] for d in matching_dishes)

        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": restaurant.rating,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
                "distance_km": round(distance_km, 2),
                "estimated_delivery_minutes": fastest_eta,
                "matching_dishes": matching_dishes,
            }
        )

    results.sort(key=lambda r: (-r["rating"], r["estimated_delivery_minutes"]))
    return results