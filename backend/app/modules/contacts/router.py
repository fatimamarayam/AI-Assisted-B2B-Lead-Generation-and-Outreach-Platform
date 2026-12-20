"""Contacts: Hunter-style domain search, email finder and email verifier for each lead."""
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.modules.contacts import email_tools as et
from app.modules.contacts.models import Contact
from app.modules.leads.models import Company

router = APIRouter(tags=["Contacts: email finder and verifier"])
SEARCH_PATHS = ["", "/contact", "/contact-us", "/about", "/about-us"]


class EmailTools:
    """Injected so tests never touch DNS, SMTP or the web."""
    mx = staticmethod(et.dns_mx)
    probe = staticmethod(et.smtp_rcpt)

    @staticmethod
    def html(url: str) -> str | None:
        from app.gateway.web import fetch_html
        return fetch_html(url)


def get_email_tools() -> EmailTools:
    return EmailTools()


class VerifyIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ContactIn(BaseModel):
    name: str = Field(default="", max_length=200)
    title: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=254)


class FindIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    title: str = Field(default="", max_length=200)


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    company_id: str
    name: str
    title: str
    email: str
    email_type: str
    email_status: str
    confidence: int
    source_url: str
    origin: str
    verified_at: datetime | None


def _lead(db, user, lead_id) -> Company:
    c = db.get(Company, lead_id)
    if not c or c.workspace_id != user.workspace_id:
        raise not_found("lead")
    return c


def _contact(db, user, contact_id) -> Contact:
    c = db.get(Contact, contact_id)
    if not c or c.workspace_id != user.workspace_id:
        raise not_found("contact")
    return c


def _apply(c: Contact, v: dict) -> None:
    c.email_status, c.verified_at = v["status"], utcnow()
    c.confidence = max(c.confidence if c.origin == "website" else 0, v["score"])


def _domain(lead: Company) -> str:
    if not lead.domain:
        raise AppError(422, "NO_WEBSITE", "This lead has no website yet.", "Add the website or run research first.")
    return lead.domain.lower().removeprefix("www.")


@router.post("/emails/verify")
def verify(data: VerifyIn, user: CurrentUser = Depends(current_user), tools: EmailTools = Depends(get_email_tools)):
    return et.verify_email(data.email, tools.mx, tools.probe)


@router.get("/leads/{lead_id}/contacts", response_model=list[ContactOut])
def list_contacts(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    _lead(db, user, lead_id)
    rows = db.scalars(select(Contact).where(Contact.company_id == lead_id))
    return sorted(rows, key=lambda c: (c.email_type != "personal", -c.confidence))


@router.post("/leads/{lead_id}/contacts", response_model=ContactOut, status_code=201)
def add_contact(lead_id: str, data: ContactIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
                tools: EmailTools = Depends(get_email_tools)):
    _lead(db, user, lead_id)
    c = Contact(workspace_id=user.workspace_id, company_id=lead_id, origin="user", **data.model_dump())
    if c.email:
        c.email = c.email.strip().lower()
        c.email_type = "generic" if et.is_generic(c.email) else "personal"
        _apply(c, et.verify_email(c.email, tools.mx, tools.probe))
    db.add(c)
    db.commit()
    return c


@router.post("/leads/{lead_id}/contacts/find", response_model=ContactOut, status_code=201)
def find_contact_email(lead_id: str, data: FindIn, db: Session = Depends(get_db),
                       user: CurrentUser = Depends(current_user), tools: EmailTools = Depends(get_email_tools)):
    """Email finder: name + the lead's domain -> the most likely address, checked by the verifier."""
    lead = _lead(db, user, lead_id)
    domain = _domain(lead)
    known = list(db.scalars(select(Contact).where(Contact.company_id == lead_id, Contact.email != "")))
    pattern = et.detect_pattern([k.email for k in known], domain, {k.email: k.name for k in known if k.name})
    r = et.find_email(data.name, domain, pattern, tools.mx, tools.probe)
    if not r:
        raise AppError(404, "EMAIL_NOT_FOUND", "No likely email address found for this person.",
                       "Check the name, or add the email by hand if you have it.")
    existing = next((k for k in known if k.email == r["email"]), None)
    c = existing or Contact(workspace_id=user.workspace_id, company_id=lead_id, origin="pattern")
    c.name, c.title, c.email, c.email_type = data.name, data.title or c.title, r["email"], "personal"
    c.email_status, c.confidence, c.verified_at = r["status"], r["confidence"], utcnow()
    c.source_url = c.source_url or f"Pattern {r['pattern']}@{domain}" + (" (seen on company site)" if pattern else "")
    db.add(c)
    db.commit()
    return c


@router.post("/leads/{lead_id}/domain-search", response_model=list[ContactOut])
def domain_search(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
                  tools: EmailTools = Depends(get_email_tools)):
    """Domain search: email addresses published on the company's own website (home, contact and about pages)."""
    lead = _lead(db, user, lead_id)
    search_site(db, lead, tools)
    return list_contacts(lead_id, db, user)


def search_site(db, lead: Company, tools) -> int:
    domain = _domain(lead)
    lead_id, added = lead.id, 0
    have = {c.email for c in db.scalars(select(Contact).where(Contact.company_id == lead_id))}
    for path in SEARCH_PATHS:
        url = f"https://{lead.domain}{path}"
        html = tools.html(url)
        if not html:
            continue
        for email in et.emails_in_html(html, domain):
            if email in have:
                continue
            have.add(email)
            c = Contact(workspace_id=lead.workspace_id, company_id=lead_id, origin="website", email=email,
                        email_type="generic" if et.is_generic(email) else "personal", source_url=url, confidence=80)
            _apply(c, et.verify_email(email, tools.mx, tools.probe))
            db.add(c)
            added += 1
    db.commit()
    return added


class BulkIn(BaseModel):
    lead_ids: list[str] = Field(min_length=1, max_length=200)


def _bulk_job(job_id: str, lead_ids: list[str], tools) -> None:
    from app.core.db import SessionLocal
    from app.modules.research.models import Job
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        job.status = "Running"
        db.commit()
        for lid in lead_ids:
            lead = db.get(Company, lid)
            items = dict(job.items)
            try:
                if not lead or lead.workspace_id != job.workspace_id:
                    raise AppError(404, "LEAD_NOT_FOUND", "Lead not found.")
                n = search_site(db, lead, tools)
                items[lid] = f"Done: {n} emails"
                job.done += 1
            except Exception as e:
                items[lid] = f"Failed: {getattr(e, 'message', str(e))[:120]}"
                job.failed += 1
            job.items = items
            db.commit()
        job.status = "Done"
        db.commit()


@router.post("/contacts/bulk-domain-search", status_code=202)
def bulk_domain_search(data: BulkIn, background: BackgroundTasks, db: Session = Depends(get_db),
                       user: CurrentUser = Depends(current_user), tools: EmailTools = Depends(get_email_tools)):
    """Bulk task: find published emails for many leads at once; progress via GET /jobs/{id}."""
    from app.modules.research.models import Job
    job = Job(workspace_id=user.workspace_id, type="contacts", total=len(data.lead_ids),
              items={i: "Queued" for i in data.lead_ids})
    db.add(job)
    db.commit()
    background.add_task(_bulk_job, job.id, data.lead_ids, tools)
    return {"id": job.id, "type": "contacts", "status": job.status, "total": job.total, "done": 0, "failed": 0,
            "items": job.items}


@router.post("/contacts/{contact_id}/verify", response_model=ContactOut)
def verify_contact(contact_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
                   tools: EmailTools = Depends(get_email_tools)):
    c = _contact(db, user, contact_id)
    if not c.email:
        raise AppError(422, "NO_EMAIL", "This contact has no email address.")
    _apply(c, et.verify_email(c.email, tools.mx, tools.probe))
    db.commit()
    return c


@router.delete("/contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    db.delete(_contact(db, user, contact_id))
    db.commit()


@router.get("/contacts/export.csv")
def export_contacts(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """All contacts of the workspace as CSV (company, name, title, email, status, confidence, source)."""
    import csv
    import io

    from fastapi.responses import StreamingResponse

    def safe(v):  # CSV injection guard, same rule as the dashboard export
        s = "" if v is None else str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s

    rows = db.execute(select(Company.name, Company.domain, Contact).join(Contact, Contact.company_id == Company.id)
                      .where(Company.workspace_id == user.workspace_id).order_by(Company.name))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Company", "Domain", "Name", "Title", "Email", "Type", "Status", "Confidence", "Source"])
    for name, domain, c in rows:
        w.writerow([safe(x) for x in (name, domain, c.name, c.title, c.email, c.email_type, c.email_status, c.confidence, c.source_url)])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=leadora-contacts.csv"})
