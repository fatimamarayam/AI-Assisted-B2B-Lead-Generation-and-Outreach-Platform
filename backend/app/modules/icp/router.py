from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.core.repository import TenantRepository
from app.modules.icp.models import Icp
from app.modules.icp.schemas import IcpIn, IcpOut
from app.modules.scoring.templates import ICP_TEMPLATES

router = APIRouter(tags=["M03 ICP Management"])


class IcpRepo(TenantRepository[Icp]):
    model = Icp


def _repo(db: Session, user: CurrentUser) -> IcpRepo:
    return IcpRepo(db, user.workspace_id)


def _only_one_default(db: Session, user: CurrentUser, keep_id: str) -> None:
    """At most one default ICP per workspace (the one research and drafting use)."""
    for other in _repo(db, user).list():
        if other.id != keep_id and other.is_default:
            other.is_default = False
    db.commit()


@router.get("/icps", response_model=list[IcpOut])
def list_icps(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    return _repo(db, user).list()


@router.post("/icps", response_model=IcpOut, status_code=201)
def create_icp(data: IcpIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    icp = _repo(db, user).add(Icp(**data.model_dump()))
    if icp.is_default:
        _only_one_default(db, user, icp.id)
    return icp


@router.get("/icps/{icp_id}", response_model=IcpOut)
def get_icp(icp_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    icp = _repo(db, user).get(icp_id)
    if not icp:
        raise not_found("icp")
    return icp


@router.put("/icps/{icp_id}", response_model=IcpOut)
def update_icp(icp_id: str, data: IcpIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    icp = _repo(db, user).get(icp_id)
    if not icp:
        raise not_found("icp")
    for k, v in data.model_dump().items():
        setattr(icp, k, v)
    icp.version += 1  # every save is a new version (FR-M03-04)
    db.commit()
    if icp.is_default:
        _only_one_default(db, user, icp.id)
    db.refresh(icp)
    return icp


@router.delete("/icps/{icp_id}", status_code=204)
def delete_icp(icp_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    repo = _repo(db, user)
    icp = repo.get(icp_id)
    if not icp:
        raise not_found("icp")
    repo.delete(icp)


@router.get("/icp-templates")
def list_templates(_: CurrentUser = Depends(current_user)):
    return [{"key": k, "name": t["name"], "description": t["description"]} for k, t in ICP_TEMPLATES.items()]


@router.post("/icps/from-template/{key}", response_model=IcpOut, status_code=201)
def from_template(key: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    t = ICP_TEMPLATES.get(key)
    if not t:
        raise AppError(404, "TEMPLATE_NOT_FOUND", "No ICP template with this key.")
    data = IcpIn(**{k: v for k, v in t.items()})
    return _repo(db, user).add(Icp(**data.model_dump()))


class IcpText(BaseModel):
    text: str = Field(min_length=5, max_length=1000)


@router.post("/icps/from-text")
def icp_from_text_route(data: IcpText, _: CurrentUser = Depends(current_user)):
    """Plain-English description -> ICP draft for the editor (not saved)."""
    from app.modules.icp.from_text import icp_from_text

    def llm(prompt: str) -> str:
        from app.gateway.llm import chat_model
        return chat_model("classify").invoke(prompt).content

    draft = icp_from_text(data.text, llm)
    if not draft["attributes"]:
        raise AppError(422, "ICP_NOT_UNDERSTOOD", "Could not find any customer attributes in that description.",
                       "Mention an industry, a place or a size, e.g. 'private hospitals in Dubai with 100+ beds'.")
    return draft
