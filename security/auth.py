import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import ACCESS_TOKEN

# This line makes the "Authorize" button appear in /docs
bearer_scheme = HTTPBearer(auto_error=False)


def verify_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    valid = credentials is not None and secrets.compare_digest(
        credentials.credentials.encode(), ACCESS_TOKEN.encode()
    )

    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized device",
            headers={"WWW-Authenticate": "Bearer"},
        )