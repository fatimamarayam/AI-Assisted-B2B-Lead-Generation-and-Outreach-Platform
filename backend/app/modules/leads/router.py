from dataclasses import asdict

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, new_id
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.core.repository import TenantRepository
from app.modules.icp.models import Icp
from app.modules.leads.domain import normalise_domain
from app.modules.leads import importer
from app.modules.leads.models import Company, ImportSession
from app.modules.leads.schemas import (
    ImportCommitIn, ImportPreviewOut, ImportResultOut, LeadIn, LeadOut, PossibleDuplicate, ScoreOut,
)
from app.modules.scoring.service import score_company

router = APIRouter(tags=["M04 Leads / M06 Scoring"])


class CompanyRepo(TenantRepository[Company]):
    model = Company


@router.post("/leads", response_model=LeadOut, status_code=201)
def add_lead(data: LeadIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    repo = CompanyRepo(db, user.workspace_id)
    domain = normalise_domain(data.website)
    if domain and db.scalar(repo._q().where(Company.domain == domain)):
        raise AppError(409, "DUPLICATE_LEAD", "A company with this website already exists.",
                       "Open the existing lead instead.")
    fields = data.model_dump(exclude={"website"})
    return repo.add(Company(domain=domain, origin="Manual", **fields))


@router.get("/leads", response_model=list[LeadOut])
def list_leads(page: int = 1, size: int = 50, db: Session = Depends(get_db),
               user: CurrentUser = Depends(current_user)):
    size = max(1, min(size, 200))
    from sqlalchemy import case
    q = (select(Company).where(Company.workspace_id == user.workspace_id)
         .order_by(case((Company.status == "Interested", 0), else_=1), Company.created_at))  # FR-M09-06: Interested on top
    leads = list(db.scalars(q.offset((max(page, 1) - 1) * size).limit(size)))
    from app.modules.contacts.service import best_contacts
    best = best_contacts(db, [c.id for c in leads])
    return [LeadOut.model_validate(c).model_copy(update={"best_email": best[c.id].email, "best_email_status": best[c.id].email_status}
                                                 if c.id in best else {}) for c in leads]


@router.get("/leads/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    lead = CompanyRepo(db, user.workspace_id).get(lead_id)
    if not lead:
        raise not_found("lead")
    return lead


@router.delete("/leads/{lead_id}", status_code=204)
def delete_lead(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Delete a lead and everything about it: facts, agent runs, drafts, campaign links, messages,
    follow-ups and replies (FR-M04-06). Done explicitly so it also works where SQLite foreign keys are off."""
    from sqlalchemy import delete as sql_delete
    from app.modules.campaigns.models import CampaignLead, FollowUp, Message
    from app.modules.outreach.models import EmailDraft
    from app.modules.replies.models import Reply
    from app.modules.contacts.models import Contact
    from app.modules.research.models import AgentRun, Fact

    lead = CompanyRepo(db, user.workspace_id).get(lead_id)
    if not lead:
        raise not_found("lead")
    for model in (FollowUp, Reply, Message, CampaignLead, EmailDraft, Fact, AgentRun, Contact):
        db.execute(sql_delete(model).where(model.company_id == lead.id, model.workspace_id == user.workspace_id))
    db.delete(lead)
    db.commit()


@router.get("/leads/{lead_id}/score", response_model=ScoreOut)
def get_score(lead_id: str, icp_id: str, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)):
    lead = CompanyRepo(db, user.workspace_id).get(lead_id)
    icp = db.scalar(select(Icp).where(Icp.id == icp_id, Icp.workspace_id == user.workspace_id))
    if not lead:
        raise not_found("lead")
    if not icp:
        raise not_found("icp")
    result = score_company(lead, icp, compute_semantic=True)
    lead.completeness = result.completeness
    db.commit()
    return ScoreOut(lead_id=lead.id, icp_id=icp.id, icp_version=icp.version, **asdict(result))


# ---------- Import (FR-M04-01..04) ----------
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

@router.post("/leads/import", response_model=ImportPreviewOut, status_code=201)
async def upload_import(file: UploadFile = File(...), db: Session = Depends(get_db),
                        user: CurrentUser = Depends(current_user)):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        from app.core.errors import AppError
        raise AppError(413, "FILE_TOO_LARGE", "The file is larger than 5 MB.", "Split it into smaller files.")
    columns, rows = importer.parse_file(file.filename or "", content)
    sess = ImportSession(workspace_id=user.workspace_id, filename=file.filename, columns=columns, rows=rows)
    db.add(sess)
    db.commit()
    return ImportPreviewOut(import_id=sess.id, filename=sess.filename, total_rows=len(rows), columns=columns,
                            suggested_mapping=importer.guess_mapping(columns), preview=rows[:10])


@router.post("/leads/import/{import_id}/commit", response_model=ImportResultOut)
def commit_import(import_id: str, data: ImportCommitIn, db: Session = Depends(get_db),
                  user: CurrentUser = Depends(current_user)):
    sess = db.scalar(select(ImportSession).where(ImportSession.id == import_id,
                                                 ImportSession.workspace_id == user.workspace_id))
    if not sess:
        raise not_found("import")
    if sess.status == "Committed":
        raise AppError(409, "ALREADY_IMPORTED", "This file has already been imported.")
    if "name" not in data.mapping.values():
        raise AppError(422, "NAME_NOT_MAPPED", "Map one column to Company name.", "Company name is required.")

    repo = CompanyRepo(db, user.workspace_id)
    existing = list(db.scalars(repo._q()))
    by_domain = {c.domain: c for c in existing if c.domain}
    created = merged = skipped = 0
    dups: list[PossibleDuplicate] = []

    for row in sess.rows:
        fields = importer.map_row(row, data.mapping)
        name = fields.pop("name", None)
        if not name:
            skipped += 1
            continue
        domain = normalise_domain(fields.pop("website", None))
        if domain and domain in by_domain:  # exact domain: merge, keep existing non-empty values
            c = by_domain[domain]
            for k, v in fields.items():
                if v not in (None, "") and getattr(c, k) in (None, ""):
                    setattr(c, k, v)
            merged += 1
            continue
        if not domain:  # no domain: fuzzy name check, flag for review (SDD 4.4 step 3)
            best = max(existing, key=lambda c: importer.similar(name, c.name), default=None)
            if best is not None:
                score = importer.similar(name, best.name)
                if score >= 90:
                    dups.append(PossibleDuplicate(row_name=name, existing_id=best.id,
                                                  existing_name=best.name, similarity=score))
        c = Company(id=new_id(), workspace_id=user.workspace_id, name=name, domain=domain, origin="Imported", **fields)
        db.add(c)
        existing.append(c)
        if domain:
            by_domain[domain] = c
        created += 1

    sess.status = "Committed"
    sess.rows = []  # free the stored rows once imported
    db.commit()
    return ImportResultOut(created=created, merged=merged, skipped=skipped, possible_duplicates=dups)
