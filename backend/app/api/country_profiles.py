from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.jurisdiction_nodes import require_admin_or_compliance
from app.core.database import get_db
from app.models.country_legal_profile import CountryLegalProfile
from app.models.user import User
from app.services.audit import record_audit_event

router = APIRouter(prefix="/country-profiles", tags=["country-profiles"])


class ProfileIn(BaseModel):
    country_code: str
    auction_law: Optional[str] = None
    data_law: Optional[str] = None
    disclosure: Optional[str] = None
    cooling_off_days: Optional[int] = None
    shill_rule: Optional[str] = None
    reserve_rule: Optional[str] = None
    unclaimed_rule: Optional[str] = None
    notes: Optional[str] = None
    source_citation: Optional[str] = None
    rule_status: str = "seeded"  # seeded | verified ("verified" needs source_citation)


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    rows = db.query(CountryLegalProfile.rule_status).all()
    out = {}
    for (s,) in rows:
        out[s] = out.get(s, 0) + 1
    return {"total": len(rows), "by_status": out}


@router.get("/")
def list_profiles(rule_status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(CountryLegalProfile)
    if rule_status:
        q = q.filter(CountryLegalProfile.rule_status == rule_status)
    return [{c.name: getattr(r, c.name) for c in CountryLegalProfile.__table__.columns} for r in q.order_by(CountryLegalProfile.country_code)]


@router.post("/bulk")
def bulk_upsert(items: List[ProfileIn], db: Session = Depends(get_db), user: User = Depends(require_admin_or_compliance)):
    done = []
    for it in items:
        if it.rule_status not in ("seeded", "verified", "unprofiled"):
            raise HTTPException(422, f"bad rule_status for {it.country_code}")
        if it.rule_status == "verified" and not it.source_citation:
            raise HTTPException(422, f"{it.country_code}: verified requires source_citation")
        p = db.query(CountryLegalProfile).filter(CountryLegalProfile.country_code == it.country_code.upper()).first()
        if p is None:
            raise HTTPException(404, f"unknown country {it.country_code}")
        for k, v in it.model_dump(exclude={"country_code"}).items():
            if v is not None:
                setattr(p, k, v)
        if it.rule_status == "verified":
            p.reviewed_by, p.reviewed_at = user.email if hasattr(user, "email") else user.id, datetime.utcnow()
        db.commit()
        record_audit_event(db, actor_user_id=user.id, actor_role=user.role.value, entity_type="country_profile",
                           entity_id=p.country_code, action="profile_upsert", before_state="", after_state=p.rule_status,
                           notes=it.source_citation or "")
        done.append(p.country_code)
    return {"updated": done}
