from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import not_found
from app.modules.auth import service
from app.modules.auth.models import AppUser, Workspace
from app.modules.auth.schemas import LoginIn, MeOut, RegisterIn, TokenOut

router = APIRouter(tags=["M01 Auth and Workspace"])


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.register(db, data))


@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.login(db, data))


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(AppUser, user.id)
    if not u:
        raise not_found("user")
    ws = db.get(Workspace, u.workspace_id)
    return MeOut(id=u.id, name=u.name, email=u.email, role=u.role,
                 workspace_id=ws.id, workspace_name=ws.name)
