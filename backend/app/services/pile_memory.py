"""Pile memory / similarity matching ("show me all piles like this one").

This is a self-hosted equivalent of what the Clay-engine mandate called
"Astra DB" - there is no DataStax AstraDB account or credential for this
platform, so nothing here calls that external service. Instead it computes a
deterministic feature vector for each pile directly in Postgres/Python (no
external API, no ML service, no key needed) and ranks piles by cosine
similarity. If a real AstraDB (or OpenAI embeddings) account is added later,
compute_embedding() is the one place to swap in a real embedding call -
nothing else in this module would need to change.
"""
import hashlib
import math
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.pile_tracker import Pile

DIMS = 64


def _hash_bucket(token: str) -> int:
    return int(hashlib.sha256(token.encode()).hexdigest(), 16) % DIMS


def compute_embedding(pile: Pile) -> List[float]:
    """Feature-hashed vector from the pile's categorical fields plus a
    normalized value bucket. Deterministic, no network call, no API key."""
    vec = [0.0] * DIMS
    tokens = []
    for field in (pile.entity_id, pile.country, pile.state_or_region, pile.holder_institution, pile.pile_name):
        if field:
            tokens.extend(str(field).lower().split())
    for tok in tokens:
        vec[_hash_bucket(tok)] += 1.0
    if pile.estimated_value:
        # log-scaled value goes into a fixed slot so price range affects similarity too
        vec[0] += math.log10(max(float(pile.estimated_value), 1.0))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def upsert_embedding(db: Session, pile: Pile) -> None:
    pile.embedding = compute_embedding(pile)
    db.add(pile)
    db.commit()


def find_similar(db: Session, pile_id: str, top_k: int = 5,
                  entity_id: Optional[str] = None, country: Optional[str] = None) -> List[dict]:
    """"Show me all piles like this one" - optionally narrowed by entity/country,
    same as the mandate asked for."""
    target = db.query(Pile).filter(Pile.pile_id == pile_id).first()
    if target is None:
        return []
    if not target.embedding:
        upsert_embedding(db, target)
    q = db.query(Pile).filter(Pile.pile_id != pile_id)
    if entity_id:
        q = q.filter(Pile.entity_id == entity_id)
    if country:
        q = q.filter(Pile.country == country)
    scored = []
    for p in q.all():
        if not p.embedding:
            upsert_embedding(db, p)
        scored.append((_cosine(target.embedding, p.embedding), p))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [{"pile_id": p.pile_id, "pile_name": p.pile_name, "entity_id": p.entity_id,
              "country": p.country, "estimated_value": float(p.estimated_value) if p.estimated_value else None,
              "similarity": round(score, 4)} for score, p in scored[:top_k]]
