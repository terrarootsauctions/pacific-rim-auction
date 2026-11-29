"""Per-country legal profile: the rule set a listing must satisfy in that country.
rule_status: unprofiled (no rule set; listings blocked) | seeded (rule set loaded, not
yet lawyer-verified) | verified (reviewed by a named human with a source)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.core.database import Base


class CountryLegalProfile(Base):
    __tablename__ = "country_legal_profiles"

    country_code = Column(String, primary_key=True)
    country_name = Column(String, nullable=False)
    auction_law = Column(Text, nullable=True)
    data_law = Column(Text, nullable=True)
    disclosure = Column(String, default="HIGH")
    cooling_off_days = Column(Integer, default=14)
    protective_score = Column(Integer, default=85)
    shill_rule = Column(Text, default="Seller/related-party bidding blocked unless disclosed and permitted")
    reserve_rule = Column(Text, default="With reserve unless expressly without reserve; reserve disclosed")
    unclaimed_rule = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    source_citation = Column(Text, nullable=True)
    rule_status = Column(String, default="unprofiled", nullable=False, index=True)
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
