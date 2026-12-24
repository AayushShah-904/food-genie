"""Required automated evaluation token endpoint: POST /api/eval/token."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.auth import create_eval_user_and_token

router = APIRouter(prefix="/api/eval", tags=["eval"])


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg", description="veg | jain | eggetarian | nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: int = Field(default=500, ge=50, le=50000)


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: dict


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(body: EvalTokenRequest, db: Session = Depends(get_db)):
    user, token = create_eval_user_and_token(
        db,
        diet=body.diet,
        allergens=body.allergens,
        city=body.city,
        budget=body.budget,
    )
    return EvalTokenResponse(
        token=token,
        user_id=user.id,
        profile={
            "diet": user.diet,
            "allergens": user.allergens,
            "city": user.city,
            "budget": user.default_budget,
        },
    )
