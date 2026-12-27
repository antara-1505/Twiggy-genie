from fastapi import HTTPException
from app.models.models import User, Dish, Restaurant

HIGH_VALUE_THRESHOLD = 2000
ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "eggs": "egg",
    "soybean": "soy",
    "soybeans": "soy",
    "soya": "soy",
    "milk": "dairy",
    "lactose": "dairy",
    "wheat": "gluten",
    "shellfishes": "shellfish",
}


def check_diet(user: User, dish: Dish) -> tuple[bool, str | None]:
    diet = user.diet.lower()
    veg_type = dish.veg_type.lower()

    if diet == "jain" and not dish.jain_friendly:
        return False, f"'{dish.name}' is not Jain-friendly."
    if diet == "veg" and veg_type != "veg":
        return False, f"'{dish.name}' is not vegetarian (veg_type={dish.veg_type})."
    if diet == "eggetarian" and veg_type not in ("veg", "egg", "eggetarian"):
        return False, f"'{dish.name}' is not suitable for an eggetarian diet."
    return True, None


def normalize_allergen(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    return ALLERGEN_ALIASES.get(cleaned, cleaned)


def check_allergens(user: User, dish: Dish) -> tuple[bool, str | None]:
    user_allergens = {normalize_allergen(a) for a in (user.allergens or []) if a and a.strip()}
    if not user_allergens:
        return True, None

    if dish.allergens is None:
        return False, f"Allergen info missing for '{dish.name}'; blocked for safety."

    dish_allergens = {normalize_allergen(a) for a in dish.allergens if a and a.strip()}
    overlap = user_allergens.intersection(dish_allergens)
    if overlap:
        return False, f"'{dish.name}' contains restricted allergens: {', '.join(sorted(overlap))}."
    return True, None


def validate_dish_for_user(user: User, dish: Dish, restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise HTTPException(status_code=400, detail=f"Restaurant '{restaurant.name}' is currently closed.")

    ok_diet, msg_diet = check_diet(user, dish)
    if not ok_diet:
        raise HTTPException(status_code=400, detail=msg_diet)

    ok_allergy, msg_allergy = check_allergens(user, dish)
    if not ok_allergy:
        raise HTTPException(status_code=400, detail=msg_allergy)


def check_budget(user: User, total: int) -> dict:
    return {
        "exceeds_user_budget": total > user.default_budget,
        "requires_high_value_approval": total > HIGH_VALUE_THRESHOLD,
        "user_budget": user.default_budget,
        "total": total,
    }