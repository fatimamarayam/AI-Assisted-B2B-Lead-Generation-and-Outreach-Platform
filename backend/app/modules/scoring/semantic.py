"""SemanticScore (FR-M06-03, FR-M03-03): cosine similarity between what the seller offers / the ICP needs and
what the lead is about, scaled to 0..100. Embeddings come from the local Ollama embedding model and are cached
by text hash, so the same text is embedded only once. If the model is not reachable the score falls back to
the rule score alone (the FitScore stays deterministic for the same inputs, FR-M06-02)."""
import hashlib
import logging
import math
from collections.abc import Callable

from sqlalchemy import JSON, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import get_settings
from app.core.db import Base, TimestampMixin

log = logging.getLogger("leadora.semantic")
Embedder = Callable[[str], list[float]]
LEAD_FIELDS = ("description", "key_services", "need_signal", "tech_signal", "trigger_event", "sub_industry", "industry")


class EmbeddingCache(Base, TimestampMixin):
    __tablename__ = "embedding_cache"
    text_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(80))
    vector: Mapped[list] = mapped_column(JSON)


def _ollama_embedder() -> Embedder:
    from langchain_ollama import OllamaEmbeddings
    s = get_settings()
    e = OllamaEmbeddings(model=s.model_embed, base_url=s.ollama_base_url)
    return lambda text: e.embed_query(text)


_embedder: Embedder | None = None


def set_embedder(fn: Embedder | None) -> None:
    """Tests (and a different provider) can plug in their own embedding function."""
    global _embedder
    _embedder = fn


def _key(text: str) -> str:
    return hashlib.sha256(f"{get_settings().model_embed}\n{text}".encode()).hexdigest()


def embed(db: Session, text: str, compute: bool = True) -> list[float] | None:
    text = " ".join(text.split())[:4000]
    if not text:
        return None
    k = _key(text)
    hit = db.get(EmbeddingCache, k)
    if hit:
        return hit.vector
    if not compute:
        return None
    global _embedder
    try:
        if _embedder is None:
            _embedder = _ollama_embedder()
        vec = _embedder(text)
    except Exception as e:  # noqa: BLE001 - no model: rule score only
        log.warning("embedding failed (%s); using the rule score only", type(e).__name__)
        return None
    db.add(EmbeddingCache(text_hash=k, model=get_settings().model_embed, vector=list(vec)))
    db.flush()
    return vec


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def seller_text(db: Session, workspace_id: str, icp) -> str:
    from app.modules.profile.models import BusinessProfile
    p = db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == workspace_id))
    parts = [icp.needs_text or "", icp.description or ""]
    if p:
        parts += [", ".join(p.services or []), p.value_proposition or ""]
    return ". ".join(x for x in parts if x.strip())


def lead_text(db: Session, company) -> str:
    from app.modules.research.models import Fact
    facts = db.scalars(select(Fact).where(Fact.company_id == company.id, Fact.field.in_(LEAD_FIELDS)))
    parts = [company.description or "", company.industry or ""] + [f.value for f in facts] + list(company.tech_signals or [])
    return ". ".join(dict.fromkeys(x.strip() for x in parts if x and x.strip()))


def semantic_score(db: Session, company, icp, compute: bool = True) -> float | None:
    """0..100, or None when there is not enough text or no embedding model."""
    if not get_settings().semantic_scoring:
        return None
    lt = lead_text(db, company)
    if len(lt) < 20:  # a name and a city say nothing about needs
        return None
    a = embed(db, seller_text(db, company.workspace_id, icp), compute)
    b = embed(db, lt, compute) if a is not None else None
    if a is None or b is None:
        return None
    return round(max(0.0, cosine(a, b)) * 100, 2)
