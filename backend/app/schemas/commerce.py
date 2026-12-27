from typing import Literal

from pydantic import BaseModel, Field


DietType = Literal[
    "veg",
    "jain",
    "eggetarian",
    "nonveg"
]


class EvalTokenRequest(BaseModel):
    diet: DietType

    allergens: list[str] = Field(
        default_factory=list
    )

    city: str

    budget: int = Field(
        default=500,
        ge=0
    )


class TokenResponse(BaseModel):
    token: str


class UserProfileResponse(BaseModel):
    id: str
    city: str
    diet: str
    allergens: list[str]
    default_budget: int
    

class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=20)
    
    
class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_approved: bool = False