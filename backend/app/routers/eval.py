"""Required automated evaluation token endpoint: POST /api/eval/token."""

from collections import defaultdict, deque
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.services.auth import create_eval_user_and_token, validate_allergens, validate_diet

router = APIRouter(prefix="/api/eval", tags=["eval"])

_RATE_WINDOW_SECONDS = 60.0
_rate_lock = threading.Lock()
_ip_hits: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_rate_limit(client_ip: str) -> None:
    limit = max(1, int(settings.eval_token_rate_limit_per_min))
    now = time.monotonic()
    cutoff = now - _RATE_WINDOW_SECONDS
    with _rate_lock:
        bucket = _ip_hits[client_ip]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(_RATE_WINDOW_SECONDS - (now - bucket[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded ({limit} requests/minute). Try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg", description="veg | jain | eggetarian | nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str) -> str:
        return validate_diet(v)

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, v: list[str]) -> list[str]:
        return validate_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: dict


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(request: Request, body: EvalTokenRequest, db: Session = Depends(get_db)):
    _check_rate_limit(_client_ip(request))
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
