"""Seed and enforce per-country legal profiles."""
import json
from pathlib import Path
from typing import Tuple

from sqlalchemy.orm import Session

from app.models.country_legal_profile import CountryLegalProfile

LISTABLE = ("seeded", "verified")
_SEED = Path(__file__).resolve().parent.parent / "data" / "country_profiles.json"


def seed_profiles(db: Session) -> int:
    """Insert any missing country (never overwrites reviewed rows)."""
    have = {c for (c,) in db.query(CountryLegalProfile.country_code).all()}
    n = 0
    for r in json.loads(_SEED.read_text()):
        if r["code"] in have:
            continue
        db.add(CountryLegalProfile(
            country_code=r["code"], country_name=r["name"], auction_law=r["auction_law"],
            data_law=r["data_law"], disclosure=r["disclosure"], cooling_off_days=r["cooling_off_days"],
            protective_score=r["protective_score"], notes=r["notes"], rule_status=r["rule_status"],
        ))
        n += 1
    db.commit()
    return n


def country_rules_ok(db: Session, country_code: str) -> Tuple[bool, str]:
    p = db.query(CountryLegalProfile).filter(CountryLegalProfile.country_code == (country_code or "").upper()).first()
    if p is None or p.rule_status not in LISTABLE:
        return False, f"No legal rule set for {country_code}; listing blocked until one is loaded (rule_status=unprofiled)."
    return True, "OK"
