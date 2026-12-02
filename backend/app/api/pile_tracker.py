"""Manual 3-entity pile/contact/outreach tracker.

No endpoint here sends an email, escalates a contact, moves money, or approves a
claim. Every write is a human recording something that already happened, or
correcting a record (e.g. marking a contact VERIFIED_BY_ME after checking it
by hand). Nothing in this file calls out to Gmail, a payment rail, or a loop.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset_category import AssetCategory
from app.models.enums import UserRole
from app.models.pile_tracker import (
    OutreachLogEntry, Pile, PileContact, PileEntity,
    PileStatus, ReplyStatus, SentBy, VerificationStatus,
)
from app.models.user import User
from app.services import pile_memory

router = APIRouter(prefix="/pile-tracker", tags=["pile-tracker"])

ENTITY_SEED = [
    {"entity_id": "1", "entity_name": "Pacific Rim Auctions", "entity_notes": "Auction marketplace brand - buyers see this name."},
    {"entity_id": "2", "entity_name": "Terra Roots", "entity_notes": "Preview piles, realty/global-asset piles."},
    {"entity_id": "3", "entity_name": "Pacific Rim Auctions LLC", "entity_notes": "Operating company - signs agreements, records payment status. Placeholder name; tell me if you want a different third entity name."},
]


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


def seed_entities(db: Session) -> int:
    have = {e.entity_id for e in db.query(PileEntity).all()}
    n = 0
    for e in ENTITY_SEED:
        if e["entity_id"] in have:
            continue
        db.add(PileEntity(**e))
        n += 1
    db.commit()
    return n


@router.get("/entities")
def list_entities(db: Session = Depends(get_db)):
    return [{"entity_id": e.entity_id, "entity_name": e.entity_name, "entity_notes": e.entity_notes}
            for e in db.query(PileEntity).order_by(PileEntity.entity_id).all()]


# ---------------- Piles ----------------
class PileIn(BaseModel):
    entity_id: str
    category_code: Optional[str] = None  # tag against app/data/asset_categories.json
    pile_name: str
    source_url: Optional[str] = None
    source_description: Optional[str] = None
    country: Optional[str] = None
    state_or_region: Optional[str] = None
    holder_institution: Optional[str] = None
    estimated_value: Optional[float] = None
    status: PileStatus = PileStatus.SOURCED
    notes: Optional[str] = None


def _pile_dict(p: Pile) -> dict:
    return {c.name: getattr(p, c.name) for c in Pile.__table__.columns}


@router.post("/piles")
def create_pile(body: PileIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not db.query(PileEntity).filter(PileEntity.entity_id == body.entity_id).first():
        raise HTTPException(422, "unknown entity_id")
    if body.category_code and not db.query(AssetCategory).filter(AssetCategory.category_code == body.category_code).first():
        raise HTTPException(422, "unknown category_code - see GET /asset-categories/")
    p = Pile(**body.model_dump())
    db.add(p); db.commit(); db.refresh(p)
    pile_memory.upsert_embedding(db, p)  # pile memory: this pile is now findable by similarity
    return _pile_dict(p)


@router.get("/piles")
def list_piles(entity_id: Optional[str] = None, status: Optional[PileStatus] = None,
                category_code: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Pile)
    if entity_id:
        q = q.filter(Pile.entity_id == entity_id)
    if status:
        q = q.filter(Pile.status == status)
    if category_code:
        q = q.filter(Pile.category_code == category_code)
    return [_pile_dict(p) for p in q.order_by(Pile.date_sourced.desc()).all()]


class PilePatch(BaseModel):
    status: Optional[PileStatus] = None
    category_code: Optional[str] = None
    estimated_value: Optional[float] = None
    notes: Optional[str] = None


@router.patch("/piles/{pile_id}")
def update_pile(pile_id: str, body: PilePatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    p = db.query(Pile).filter(Pile.pile_id == pile_id).first()
    if not p:
        raise HTTPException(404, "pile not found")
    if body.category_code and not db.query(AssetCategory).filter(AssetCategory.category_code == body.category_code).first():
        raise HTTPException(422, "unknown category_code - see GET /asset-categories/")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    pile_memory.upsert_embedding(db, p)  # re-embed - fields that drive similarity may have changed
    return _pile_dict(p)


@router.get("/piles/{pile_id}/similar")
def similar_piles(pile_id: str, top_k: int = 5, entity_id: Optional[str] = None,
                   country: Optional[str] = None, db: Session = Depends(get_db)):
    """"Show me all piles like this one" - the pile-memory lookup. Narrow with
    entity_id and/or country, same as the mandate asked for."""
    p = db.query(Pile).filter(Pile.pile_id == pile_id).first()
    if not p:
        raise HTTPException(404, "pile not found")
    return pile_memory.find_similar(db, pile_id, top_k=top_k, entity_id=entity_id, country=country)


# ---------------- Contacts ----------------
class ContactIn(BaseModel):
    entity_id: str
    pile_id: Optional[str] = None
    institution_name: str
    role_title: Optional[str] = None
    contact_name: Optional[str] = None   # leave blank unless the architect supplied it
    email: Optional[str] = None          # leave blank unless the architect supplied it
    phone: Optional[str] = None          # leave blank unless the architect supplied it
    source_of_contact: Optional[str] = None
    notes: Optional[str] = None


def _contact_dict(c: PileContact) -> dict:
    return {col.name: getattr(c, col.name) for col in PileContact.__table__.columns}


@router.post("/contacts")
def create_contact(body: ContactIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not db.query(PileEntity).filter(PileEntity.entity_id == body.entity_id).first():
        raise HTTPException(422, "unknown entity_id")
    c = PileContact(**body.model_dump(), verification_status=VerificationStatus.TO_VERIFY)
    db.add(c); db.commit(); db.refresh(c)
    return _contact_dict(c)


@router.get("/contacts")
def list_contacts(entity_id: Optional[str] = None, verification_status: Optional[VerificationStatus] = None,
                   db: Session = Depends(get_db)):
    q = db.query(PileContact)
    if entity_id:
        q = q.filter(PileContact.entity_id == entity_id)
    if verification_status:
        q = q.filter(PileContact.verification_status == verification_status)
    return [_contact_dict(c) for c in q.all()]


@router.get("/contacts/to-verify")
def contacts_to_verify(entity_id: Optional[str] = None, db: Session = Depends(get_db)):
    """The view: everything still needing a manual check before you trust it."""
    q = db.query(PileContact).filter(PileContact.verification_status == VerificationStatus.TO_VERIFY)
    if entity_id:
        q = q.filter(PileContact.entity_id == entity_id)
    return [_contact_dict(c) for c in q.all()]


class ContactPatch(BaseModel):
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    verification_status: Optional[VerificationStatus] = None  # only you set this to VERIFIED_BY_ME
    notes: Optional[str] = None


@router.patch("/contacts/{contact_id}")
def update_contact(contact_id: str, body: ContactPatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """The only place a contact's status can change. Nothing automated calls this."""
    c = db.query(PileContact).filter(PileContact.contact_id == contact_id).first()
    if not c:
        raise HTTPException(404, "contact not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return _contact_dict(c)


# ---------------- Outreach log (record-only; nothing here sends anything) ----------------
class OutreachIn(BaseModel):
    entity_id: str
    pile_id: Optional[str] = None
    contact_id: Optional[str] = None
    subject: Optional[str] = None
    sent_to_email: Optional[str] = None
    sent_by: SentBy = SentBy.MANUAL
    reply_status: ReplyStatus = ReplyStatus.NO_REPLY
    reply_notes: Optional[str] = None


def _outreach_dict(o: OutreachLogEntry) -> dict:
    return {c.name: getattr(o, c.name) for c in OutreachLogEntry.__table__.columns}


@router.post("/outreach-log")
def log_outreach(body: OutreachIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Record an email that was already sent by hand (or via Gmail directly) - this never sends anything itself."""
    o = OutreachLogEntry(**body.model_dump(), date_sent=datetime.utcnow())
    db.add(o); db.commit(); db.refresh(o)
    return _outreach_dict(o)


@router.get("/outreach-log")
def list_outreach(entity_id: Optional[str] = None, pile_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(OutreachLogEntry)
    if entity_id:
        q = q.filter(OutreachLogEntry.entity_id == entity_id)
    if pile_id:
        q = q.filter(OutreachLogEntry.pile_id == pile_id)
    return [_outreach_dict(o) for o in q.order_by(OutreachLogEntry.date_sent.desc()).all()]


class ReplyPatch(BaseModel):
    reply_status: ReplyStatus
    reply_notes: Optional[str] = None


@router.patch("/outreach-log/{outreach_id}/reply")
def record_reply(outreach_id: str, body: ReplyPatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """A human recording what a contact actually replied. A NO or NO_REPLY stored here
    triggers nothing - there is no code path from this table back out to another send."""
    o = db.query(OutreachLogEntry).filter(OutreachLogEntry.outreach_id == outreach_id).first()
    if not o:
        raise HTTPException(404, "outreach entry not found")
    o.reply_status = body.reply_status
    o.reply_notes = body.reply_notes
    db.commit()
    return _outreach_dict(o)
