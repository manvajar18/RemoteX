import hashlib
import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import db
from config import ACCESS_TOKEN

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized():
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Unauthorized device",
        headers={"WWW-Authenticate": "Bearer"},
    )


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _is_master(token: str) -> bool:
    return secrets.compare_digest(token.encode(), ACCESS_TOKEN.encode())


def authenticate_token(token: str, touch: bool = True) -> bool:
    """True for the master token or an active, non-revoked device token."""
    if _is_master(token):
        return True
    device = db.find_active_device(hash_token(token))
    if device is None:
        return False
    if touch:
        db.touch_device(device["id"])
    return True


def verify_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Allows the master token OR a paired, non-revoked device token."""
    if credentials is None or not authenticate_token(credentials.credentials):
        raise _unauthorized()


def verify_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Allows ONLY the master token (pairing and device management)."""
    if credentials is None or not _is_master(credentials.credentials):
        raise _unauthorized()