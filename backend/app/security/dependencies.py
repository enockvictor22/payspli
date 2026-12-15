"""FastAPI dependencies: current-user resolution from the access JWT."""

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.database import get_db
from app.models import User
from app.security.tokens import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise ApiError(401, "UNAUTHORIZED", "Authentication required.")
    try:
        user_id = decode_access_token(credentials.credentials)
    except (jwt.PyJWTError, ValueError, KeyError):
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired access token.")
    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise ApiError(401, "UNAUTHORIZED", "Invalid or expired access token.")
    return user
