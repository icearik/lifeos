"""Shared bearer authentication extraction; no privileged database dependency."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .security import token_digest

bearer = HTTPBearer(auto_error=False)


def credential(auth: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    if not auth or not 1 <= len(auth.credentials) <= 128:
        raise HTTPException(
            401, "Invalid session", headers={"WWW-Authenticate": "Bearer"}
        )
    return token_digest(auth.credentials)
