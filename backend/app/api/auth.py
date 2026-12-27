
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import User
from app.schemas.commerce import (
    EvalTokenRequest,
    TokenResponse
)
from app.services.auth_service import (
    hash_password,
    create_access_token
)

router = APIRouter(
    prefix="/api",
    tags=["Authentication"]
)


@router.post(
    "/eval/token",
    response_model=TokenResponse
)
def create_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db)
):
    user = User(
        email=f"eval-{__import__('uuid').uuid4()}@twiggy.local",
        password_hash=hash_password(
            __import__('secrets').token_urlsafe(32)
        ),
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        default_budget=request.budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)

    return {
        "token": token
    }
