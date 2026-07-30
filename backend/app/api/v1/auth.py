from fastapi import APIRouter, Depends, Form, HTTPException, status
from sqlalchemy import select

from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.deps import CurrentUser, DbSession
from app.models.enums import UserRole
from app.models.gym import Gym
from app.models.user import User
from app.schemas import LoginRequest, SignupRequest, Token, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=Token, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: DbSession) -> Token:
    """Onboard a new gym (tenant) and create its first admin user."""
    existing = db.scalar(select(Gym).where(Gym.slug == payload.gym_slug))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A gym with this slug already exists",
        )

    gym = Gym(name=payload.gym_name, slug=payload.gym_slug)
    db.add(gym)
    db.flush()

    admin = User(
        gym_id=gym.id,
        email=payload.admin_email,
        hashed_password=hash_password(payload.admin_password),
        full_name=payload.admin_full_name,
        role=UserRole.gym_admin,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    return Token(
        access_token=create_access_token(str(admin.id), admin.gym_id, admin.role.value),
        refresh_token=create_refresh_token(str(admin.id)),
    )


def _authenticate(db: DbSession, gym_slug: str, email: str, password: str) -> User:
    """Resolve the tenant first, then the user within that tenant."""
    gym = db.scalar(select(Gym).where(Gym.slug == gym_slug))
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect gym, email or password",
    )
    if gym is None:
        raise invalid
    user = db.scalar(
        select(User).where(User.gym_id == gym.id, User.email == email)
    )
    if user is None or not verify_password(password, user.hashed_password):
        raise invalid
    return user


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: DbSession) -> Token:
    """JSON login. The email is scoped to the gym (tenant)."""
    user = _authenticate(db, payload.gym_slug, payload.email, payload.password)
    return Token(
        access_token=create_access_token(str(user.id), user.gym_id, user.role.value),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/token", response_model=Token, include_in_schema=False)
def login_oauth2(
    db: DbSession,
    username: str = Form(...),
    password: str = Form(...),
    client_id: str | None = Form(default=None),
) -> Token:
    """OAuth2 password flow for the Swagger 'Authorize' button.

    `username` must be 'gym_slug:email'; the gym slug can alternatively be passed
    via the OAuth2 `client_id` field.
    """
    gym_slug: str | None = client_id
    email = username
    if ":" in username:
        gym_slug, email = username.split(":", 1)
    if not gym_slug:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide gym as 'gym_slug:email' in username or via client_id",
        )
    user = _authenticate(db, gym_slug, email, password)
    return Token(
        access_token=create_access_token(str(user.id), user.gym_id, user.role.value),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.get("/me", response_model=UserOut)
def read_me(current_user: CurrentUser) -> User:
    return current_user
