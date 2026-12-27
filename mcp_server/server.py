import contextvars
import os
from typing import Any

import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

_auth_header_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "auth_header", default=None
)

mcp = FastMCP("Twiggy Genie MCP", stateless_http=True)

_VEG_TYPE_ALIASES: dict[str, str] = {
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


def _normalize_veg_type(value: str | None) -> str | None:
    if not value:
        return None
    return _VEG_TYPE_ALIASES.get(value.strip().lower())


def _diet_conflict_reason(user_diet: str, requested_veg_type: str | None) -> str | None:
    if not requested_veg_type:
        return None
    diet = user_diet.strip().lower()
    req = requested_veg_type.strip().lower()

    if diet in {"veg", "jain"} and req in {"nonveg", "egg", "eggetarian"}:
        return (
            f"Your active profile diet is '{diet}', so '{req}' dishes are blocked "
            "by your dietary guardrail."
        )
    if diet == "eggetarian" and req == "nonveg":
        return (
            "Your active profile diet is 'eggetarian', so 'nonveg' dishes are blocked "
            "by your dietary guardrail."
        )
    return None


async def _call_backend(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any] | list[Any]:
    auth_header = _auth_header_var.get()
    if not auth_header:
        return {"error": True, "detail": "Missing Authorization header."}

    headers = {"Authorization": auth_header}
    if json_body is not None:
        headers["Content-Type"] = "application/json"

    async with httpx.AsyncClient(base_url=BACKEND_URL, timeout=15.0) as client:
        resp = await client.request(
            method=method,
            url=path,
            headers=headers,
            params={k: v for k, v in (params or {}).items() if v is not None},
            json=json_body,
        )

    try:
        data = resp.json()
    except Exception:
        data = {"detail": resp.text}

    if resp.status_code >= 400:
        return {
            "error": True,
            "status_code": resp.status_code,
            "detail": data.get("detail", data) if isinstance(data, dict) else data,
        }
    return data


# ---------------------------------------------------------
# MCP TOOLS
# ---------------------------------------------------------

@mcp.tool()
async def get_profile() -> dict[str, Any] | list[Any]:
    """Get the authenticated user's active city, diet, allergens, and default budget."""
    return await _call_backend("GET", "/api/profile")


@mcp.tool()
async def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: int | None = None,
    max_eta: int | None = None,
    spice_level: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    min_rating: float | None = None,
) -> dict[str, Any]:
    """
    Search open restaurants and safe matching dishes for the authenticated user.

    Parameter rules:
    - `city`: e.g. 'Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Pune', 'Chennai'.
    - `cuisine`: ONLY restaurant cuisines ('South Indian', 'Chinese', 'Biryani',
      'Street Food', 'Healthy', 'Desserts', 'North Indian', 'Seafood').
      NEVER pass 'veg', 'nonveg', 'egg', or 'jain' here.
    - `veg_type`: Dish diet filter — 'veg', 'egg', 'nonveg', or 'jain'.
      Can only narrow results and cannot override the user's active profile diet.
    - Spice scale is integer 0–5:
      Use `max_spice=1` for non-spicy/mild, `min_spice=2` & `max_spice=3` for medium,
      `min_spice=3` for spicy, `min_spice=4` for very spicy.
      Only use exact `spice_level` if the user explicitly asks for a specific number.
    - Known dataset allergens (singular): 'dairy', 'egg', 'gluten', 'peanut',
      'shellfish', 'soy', 'tree_nut'.
    """
    profile = await _call_backend("GET", "/api/profile")
    if isinstance(profile, dict) and profile.get("error"):
        return profile

    # Reroute diet keywords if the model accidentally placed them in `cuisine`
    cuisine_as_veg = _normalize_veg_type(cuisine)
    if cuisine_as_veg is not None:
        if veg_type is None:
            veg_type = cuisine_as_veg
        cuisine = None

    normalized_veg = _normalize_veg_type(veg_type) if veg_type is not None else None
    conflict = _diet_conflict_reason(profile.get("diet", ""), normalized_veg)
    if conflict:
        return {
            "active_profile": profile,
            "blocked_by_profile": True,
            "reason": conflict,
            "count": 0,
            "restaurants": [],
        }

    restaurants = await _call_backend(
        "GET",
        "/api/restaurants",
        params={
            "city": city,
            "cuisine": cuisine,
            "veg_type": normalized_veg,
            "max_price": max_price,
            "max_eta": max_eta,
            "spice_level": spice_level,
            "min_spice": min_spice,
            "max_spice": max_spice,
            "min_rating": min_rating,
        },
    )

    if isinstance(restaurants, dict) and restaurants.get("error"):
        return restaurants

    return {
        "active_profile": profile,
        "blocked_by_profile": False,
        "count": len(restaurants),
        "restaurants": restaurants,
        "note": (
            "All results are filtered by active_profile (diet, allergens, city) "
            "and open restaurants only. Never claim Twiggy does not sell dishes "
            "that were excluded by active_profile."
        ),
    }


@mcp.tool()
async def get_menu(restaurant_id: str) -> dict[str, Any] | list[Any]:
    """
    Get the safe menu for a specific restaurant ID (e.g., 'R001').
    Unsafe dishes for the user's diet or allergens are automatically excluded.
    """
    return await _call_backend(
        "GET",
        f"/api/restaurants/{restaurant_id}/menu",
        params={"safe_only": True},
    )


@mcp.tool()
async def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any] | list[Any]:
    """
    Add a dish to the authenticated user's active cart.
    Validates restaurant open status, diet, allergens, and single-restaurant rules.
    """
    return await _call_backend(
        "POST",
        "/api/cart/items",
        json_body={"dish_id": dish_id, "quantity": quantity},
    )


@mcp.tool()
async def view_cart() -> dict[str, Any] | list[Any]:
    """View the authenticated user's current active cart, items, total, and budget status."""
    return await _call_backend("GET", "/api/cart")


@mcp.tool()
async def preview_order() -> dict[str, Any] | list[Any]:
    """
    Validate the cart and generate a time-limited confirmation_id.
    Always call this and show the summary to the user before calling place_order.
    """
    return await _call_backend("POST", "/api/orders/preview")


@mcp.tool()
async def place_order(
    confirmation_id: str,
    high_value_approved: bool = False,
) -> dict[str, Any] | list[Any]:
    """
    Place an order using the exact confirmation_id returned by preview_order.
    Set high_value_approved=True only if the user explicitly approved an order over ₹2,000.
    """
    return await _call_backend(
        "POST",
        "/api/orders",
        json_body={
            "confirmation_id": confirmation_id,
            "high_value_approved": high_value_approved,
        },
    )


@mcp.tool()
async def track_order(order_id: str) -> dict[str, Any] | list[Any]:
    """Track the current status and lifecycle events of an order."""
    return await _call_backend("GET", f"/api/orders/{order_id}")


@mcp.tool()
async def cancel_order(order_id: str) -> dict[str, Any] | list[Any]:
    """Cancel an order if it is still in a cancellable state (PLACED or ACCEPTED)."""
    return await _call_backend("POST", f"/api/orders/{order_id}/cancel")


# ---------------------------------------------------------
# BEARER AUTH MIDDLEWARE + STREAMABLE HTTP APP
# ---------------------------------------------------------

class BearerAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        auth_header = request.headers.get("authorization")
        if not auth_header or not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or invalid Bearer token."},
            )

        token_ctx = _auth_header_var.set(auth_header)
        try:
            return await call_next(request)
        finally:
            _auth_header_var.reset(token_ctx)


app = mcp.streamable_http_app()
app.add_middleware(BearerAuthMiddleware)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001)