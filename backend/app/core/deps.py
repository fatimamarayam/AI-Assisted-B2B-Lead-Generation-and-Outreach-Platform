"""Request dependencies: current user and role checks. The workspace always comes
from the token, never from the URL, so one tenant cannot address another."""
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.core.security import decode_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    workspace_id: str
    role: str


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    if creds is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Please log in.")
    data = decode_token(creds.credentials)
    if not data:
        raise AppError(401, "INVALID_TOKEN", "Your session has expired.", "Log in again.")
    return CurrentUser(id=data["sub"], workspace_id=data["ws"], role=data["role"])


def require_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    if user.role != "admin":
        raise AppError(403, "FORBIDDEN", "Only a Workspace Admin can do this.")
    return user
