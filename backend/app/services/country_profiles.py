"""Seed and enforce per-country legal profiles."""
import json
from pathlib import Path
from typing import Tuple

from sqlalchemy.orm import Session

from app.models.country_legal_profile import CountryLegalProfile

LISTABLE = ("seeded", "verified")
_SEED = Path(__file__).resolve().parent.parent / "data" / "country_profiles.json"


def seed_profiles(db: Session) -> int:
    """Insert any missing country. For a country already in the table,
    upgrade unprofiled -> seeded using the researched seed file, but never
    touch a row a human has already marked 'verified'."""
    existing = {p.country_code: p for p in db.query(CountryLegalProfile).all()}
    n = 0
    for r in json.loads(_SEED.read_text()):
        p = existing.get(r["code"])
        if p is None:
            db.add(CountryLegalProfile(
                country_code=r["code"], country_name=r["name"], auction_law=r["auction_law"],
                data_law=r["data_law"], disclosure=r["disclosure"], cooling_off_days=r["cooling_off_days"],
                protective_score=r["protective_score"], notes=r["notes"], rule_status=r["rule_status"],
                source_citation=r.get("source_citation"),
            ))
            n += 1
        elif p.rule_status == "unprofiled" and r["rule_status"] == "seeded":
            p.auction_law, p.data_law = r["auction_law"], r["data_law"]
            p.disclosure, p.cooling_off_days = r["disclosure"], r["cooling_off_days"]
            p.protective_score, p.notes = r["protective_score"], r["notes"]
            p.source_citation, p.rule_status = r.get("source_citation"), "seeded"
            n += 1
    db.commit()
    return n


def country_rules_ok(db: Session, country_code: str) -> Tuple[bool, str]:
    p = db.query(CountryLegalProfile).filter(CountryLegalProfile.country_code == (country_code or "").upper()).first()
    if p is None or p.rule_status not in LISTABLE:
        return False, f"No legal rule set for {country_code}; listing blocked until one is loaded (rule_status=unprofiled)."
    return True, "OK"
