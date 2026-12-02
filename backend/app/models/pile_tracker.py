"""Manual, non-automated 3-entity tagging model for sourced piles and outreach.

Hard rules baked into this module, by design:
- No field here triggers a send, an escalation, a money movement, or a claim approval.
  Those actions happen only when a human calls the write endpoints below, one at a time.
- A contact's verification_status starts at TO_VERIFY and only becomes VERIFIED_BY_ME
  through an explicit human PATCH call - nothing in this codebase sets that value itself.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Enum, ForeignKey, Numeric, String, Text

from app.core.database import Base


def _id() -> str:
    return str(uuid.uuid4())


class PileStatus(str, enum.Enum):
    SOURCED = "SOURCED"
    RESEARCHING = "RESEARCHING"
    OUTREACH_SENT = "OUTREACH_SENT"
    REPLIED = "REPLIED"
    NO = "NO"
    CLOSED = "CLOSED"


class VerificationStatus(str, enum.Enum):
    TO_VERIFY = "TO_VERIFY"
    VERIFIED_BY_ME = "VERIFIED_BY_ME"
    BOUNCED = "BOUNCED"
    INVALID = "INVALID"


class ReplyStatus(str, enum.Enum):
    NO_REPLY = "NO_REPLY"
    REPLIED_YES = "REPLIED_YES"
    REPLIED_NO = "REPLIED_NO"
    BOUNCED = "BOUNCED"


class SentBy(str, enum.Enum):
    ME = "Me"
    MANUAL = "Manual"


class PileEntity(Base):
    __tablename__ = "pile_entities"
    entity_id = Column(String, primary_key=True)  # fixed slugs: 1, 2, 3
    entity_name = Column(String, nullable=False)
    entity_notes = Column(Text, nullable=True)


class Pile(Base):
    __tablename__ = "piles"
    pile_id = Column(String, primary_key=True, default=_id)
    entity_id = Column(String, ForeignKey("pile_entities.entity_id"), nullable=False, index=True)
    category_code = Column(String, ForeignKey("asset_categories.category_code"), nullable=True, index=True)
    pile_name = Column(String, nullable=False)
    source_url = Column(Text, nullable=True)
    source_description = Column(Text, nullable=True)
    country = Column(String, nullable=True)
    state_or_region = Column(String, nullable=True)
    holder_institution = Column(String, nullable=True)
    estimated_value = Column(Numeric(18, 2), nullable=True)
    status = Column(Enum(PileStatus), default=PileStatus.SOURCED, nullable=False, index=True)
    date_sourced = Column(DateTime, default=datetime.utcnow)
    notes = Column(Text, nullable=True)
    embedding = Column(JSON, nullable=True)  # self-hosted pile-memory vector; see app/services/pile_memory.py


class PileContact(Base):
    __tablename__ = "pile_contacts"
    contact_id = Column(String, primary_key=True, default=_id)
    entity_id = Column(String, ForeignKey("pile_entities.entity_id"), nullable=False, index=True)
    pile_id = Column(String, ForeignKey("piles.pile_id"), nullable=True, index=True)
    institution_name = Column(String, nullable=False)
    role_title = Column(String, nullable=True)       # e.g. "Unclaimed Property Manager" - a role, never a guessed person
    contact_name = Column(String, nullable=True)      # blank unless the architect supplied it
    email = Column(String, nullable=True)             # blank unless the architect supplied it
    phone = Column(String, nullable=True)             # blank unless the architect supplied it
    verification_status = Column(Enum(VerificationStatus), default=VerificationStatus.TO_VERIFY, nullable=False, index=True)
    source_of_contact = Column(Text, nullable=True)
    last_contacted_date = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)


class OutreachLogEntry(Base):
    __tablename__ = "pile_outreach_log"
    outreach_id = Column(String, primary_key=True, default=_id)
    entity_id = Column(String, ForeignKey("pile_entities.entity_id"), nullable=False, index=True)
    pile_id = Column(String, ForeignKey("piles.pile_id"), nullable=True, index=True)
    contact_id = Column(String, ForeignKey("pile_contacts.contact_id"), nullable=True, index=True)
    date_sent = Column(DateTime, default=datetime.utcnow)
    subject = Column(String, nullable=True)
    sent_to_email = Column(String, nullable=True)
    sent_by = Column(Enum(SentBy), default=SentBy.MANUAL, nullable=False)
    reply_status = Column(Enum(ReplyStatus), default=ReplyStatus.NO_REPLY, nullable=False, index=True)
    reply_notes = Column(Text, nullable=True)
