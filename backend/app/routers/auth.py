"""Authentication and user profile endpoints."""

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.services.auth import (
    city_coords,
    create_user,
    get_user_by_bearer_token,
    issue_bearer_token,
    normalize_city,
    validate_allergens,
    validate_diet,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    user = get_user_by_bearer_token(db, authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or missing Bearer token")
    return user


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "city": user.city,
        "address": user.address,
        "lat": user.lat,
        "lng": user.lng,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "default_budget": user.default_budget,
    }


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    name: str = Field(default="Twiggy User")
    city: str = Field(default="Bengaluru")
    address: str | None = None
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str) -> str:
        return validate_diet(v)

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, v: list[str]) -> list[str]:
        return validate_allergens(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, v: str | None) -> str | None:
        return validate_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, v: list[str] | None) -> list[str] | None:
        return validate_allergens(v) if v is not None else None


@router.post("/auth/signup")
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = create_user(
        db,
        email=body.email,
        password=body.password,
        name=body.name,
        city=body.city,
        address=body.address,
        diet=body.diet,
        allergens=body.allergens,
        default_budget=body.default_budget,
    )
    token = issue_bearer_token(db, user.id, label="web")
    return {"token": token, "user": serialize_user(user)}


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = issue_bearer_token(db, user.id, label="web")
    return {"token": token, "user": serialize_user(user)}


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user)):
    return serialize_user(user)


@router.put("/profile")
def update_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.name is not None:
        user.name = body.name.strip() or user.name
    if body.city is not None:
        norm = normalize_city(body.city)
        user.city = norm
        user.lat, user.lng = city_coords(norm)
    if body.address is not None:
        user.address = body.address.strip() or user.address
    if body.diet is not None:
        user.diet = validate_diet(body.diet)
    if body.allergens is not None:
        user.allergens = validate_allergens(body.allergens)
    if body.default_budget is not None:
        user.default_budget = body.default_budget
    db.commit()
    db.refresh(user)
    return serialize_user(user)
