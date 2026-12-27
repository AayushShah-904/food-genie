import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db.models import ApiToken, User
from app.services.guardrails import ALLERGEN_SYNONYMS, _SYNONYM_TO_CANONICAL

CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    c = city.strip().lower()
    mapping = {
        "bangalore": "Bengaluru",
        "bengaluru": "Bengaluru",
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "delhi": "Delhi",
        "new delhi": "Delhi",
        "hyderabad": "Hyderabad",
        "chennai": "Chennai",
        "madras": "Chennai",
        "pune": "Pune",
    }
    return mapping.get(c, city.strip().title())


def city_coords(city: str) -> tuple[float, float]:
    return CITY_COORDS.get(normalize_city(city).lower(), (12.9716, 77.5946))


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    d = diet.strip().lower().replace("-", "").replace("_", "")
    if d in {"veg", "vegetarian"}:
        return "veg"
    if d in {"jain"}:
        return "jain"
    if d in {"eggetarian", "egg", "ovo"}:
        return "eggetarian"
    if d in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    return "veg"


def validate_diet(diet: str) -> str:
    """Strictly validate diet string; reject unknown diets such as 'vegan'."""
    if not diet or not str(diet).strip():
        raise ValueError("Diet is required. Allowed values: veg, jain, eggetarian, nonveg.")
    d = str(diet).strip().lower().replace("-", "").replace("_", "")
    if d in {"veg", "vegetarian"}:
        return "veg"
    if d == "jain":
        return "jain"
    if d in {"eggetarian", "egg", "ovo"}:
        return "eggetarian"
    if d in {"nonveg", "nonvegetarian"}:
        return "nonveg"
    raise ValueError(
        f"Unsupported diet '{diet}'. Allowed values: veg, jain, eggetarian, nonveg."
    )


def validate_allergens(allergens: list[str] | None) -> list[str]:
    """Strictly validate and canonicalize allergen names against known keys/synonyms."""
    if not allergens:
        return []
    canonical_list: list[str] = []
    unknown: list[str] = []
    seen: set[str] = set()
    for raw in allergens:
        if not raw or not str(raw).strip():
            continue
        cleaned = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
        canonical = _SYNONYM_TO_CANONICAL.get(cleaned)
        if not canonical:
            unknown.append(str(raw).strip())
            continue
        if canonical not in seen:
            seen.add(canonical)
            canonical_list.append(canonical)
    if unknown:
        allowed = ", ".join(sorted(ALLERGEN_SYNONYMS.keys()))
        raise ValueError(
            f"Unknown allergen(s): {', '.join(unknown)}. Allowed values: {allowed}."
        )
    return canonical_list


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, dk_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_bearer_token(db: Session, user_id: str, label: str = "session", ttl_days: int = 7) -> str:
    raw = f"twg_{secrets.token_urlsafe(32)}"
    token = ApiToken(
        id=str(uuid.uuid4()),
        user_id=user_id,
        token_hash=hash_token(raw),
        label=label,
        expires_at=datetime.now(timezone.utc) + timedelta(days=ttl_days),
    )
    db.add(token)
    db.commit()
    return raw


def get_user_by_bearer_token(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    token_str = raw_token.strip()
    if token_str.lower().startswith("bearer "):
        token_str = token_str[7:].strip()
    if not token_str:
        return None

    t_hash = hash_token(token_str)
    record = db.query(ApiToken).filter(ApiToken.token_hash == t_hash).first()
    if not record:
        return None
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        return None
    return db.query(User).filter(User.id == record.user_id).first()


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    name: str = "Twiggy User",
    city: str = "Bengaluru",
    address: str | None = None,
    diet: str = "veg",
    allergens: list[str] | None = None,
    default_budget: int = 500,
    is_eval_user: bool = False,
) -> User:
    norm_city = normalize_city(city)
    lat, lng = city_coords(norm_city)
    user = User(
        id=str(uuid.uuid4()),
        email=email.strip().lower(),
        password_hash=hash_password(password),
        name=name.strip() or "Twiggy User",
        city=norm_city,
        address=address.strip() if address else f"{norm_city} Central",
        lat=lat,
        lng=lng,
        diet=normalize_diet(diet),
        allergens=[a.strip().lower() for a in (allergens or []) if a and a.strip()],
        default_budget=max(50, int(default_budget or 500)),
        is_eval_user=is_eval_user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_eval_user_and_token(
    db: Session,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> tuple[User, str]:
    uid = uuid.uuid4().hex[:12]
    user = create_user(
        db,
        email=f"eval-{uid}@twiggy.local",
        password=secrets.token_urlsafe(16),
        name=f"Eval User {uid}",
        city=city,
        diet=diet,
        allergens=allergens or [],
        default_budget=budget,
        is_eval_user=True,
    )
    token = issue_bearer_token(db, user.id, label="eval", ttl_days=2)
    return user, token
