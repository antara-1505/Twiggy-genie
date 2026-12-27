
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import User

router = APIRouter(
    prefix="/api/profile",
    tags=["Profile"]
)


@router.get("")
def get_profile(
    user=Depends(get_current_user)
):
    return {
        "id": user.id,
        "city": user.city,
        "diet": user.diet,
        "allergens": user.allergens,
        "default_budget": user.default_budget
    }
