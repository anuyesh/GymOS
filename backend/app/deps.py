"""Shared FastAPI dependencies for authentication and multi-tenant scoping.

Every protected endpoint should depend on `get_current_user`. Any query that touches a
tenant-scoped table MUST filter by `current_user.gym_id` (or the injected `gym_id` below).
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import JWTError, decode_token
from app.models.enums import UserRole
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/token")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
    except JWTError:
        raise credentials_error

    if payload.get("type") != "access":
        raise credentials_error

    user_id = payload.get("sub")
    gym_id = payload.get("gym_id")
    if user_id is None or gym_id is None:
        raise credentials_error

    # Tenant-scoped lookup: the user must belong to the gym encoded in the token.
    user = (
        db.query(User)
        .filter(User.id == int(user_id), User.gym_id == int(gym_id))
        .first()
    )
    if user is None:
        raise credentials_error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_gym_id(current_user: CurrentUser) -> int:
    """Resolve the active tenant from the authenticated user."""
    return current_user.gym_id


CurrentGymId = Annotated[int, Depends(get_current_gym_id)]


def require_roles(*roles: UserRole):
    """Dependency factory enforcing that the current user has one of the given roles."""

    def _checker(current_user: CurrentUser) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _checker
