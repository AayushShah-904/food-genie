"""Read-only endpoint for time-of-day & weather-aware dish suggestions."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.routers.auth import get_current_user
from app.services.suggestions import build_suggestions

router = APIRouter(prefix="/api", tags=["suggestions"])


@router.get("/suggestions")
def get_suggestions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_suggestions(db, user)
