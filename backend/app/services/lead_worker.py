"""
Continuous lead search - runs 24/7 inside the platform, following the sun.

Every cycle it looks at each configured source (LEAD_SOURCES_JSON). A source is worked while its
own region is in daytime (its `timezone`), so as the sun moves around the world the worker is always
busy somewhere. Each pass pulls the next page of the portal, cleans/dedupes/scores it into the lead
table, and remembers its place (so a restart resumes). When a source runs out of rows it starts over
from the top on its next daytime pass, which picks up new and changed records.

One failing source never stops the others or the loop; the error is stored on the source's cursor
and shown at GET /leads/sources/status. Reports only what a source returned - nothing invented.
"""
import asyncio
import json
import logging
import time
from datetime import datetime
from typing import List, Optional

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.property_lead import LeadSourceCursor
from app.services import follow_the_sun, heartbeat, lead_ingest, loop_lease, public_sources

log = logging.getLogger("pacific_rim.leads")

MAX_PAGES_PER_SOURCE_PER_CYCLE = 50
SOURCE_TIME_BUDGET_SECONDS = 420


# Used when LEAD_SOURCES_JSON is empty, so the worker starts on its own. Setting LEAD_SOURCES_JSON replaces these.
DEFAULT_SOURCES = [
    {"name": "norfolk-tax-delinquent", "domain": "data.norfolk.gov", "dataset_id": "7qie-z5gv",
     "timezone": "America/New_York", "page_size": 2000, "flags": "tax_delinquent"},
    {"name": "richmond-tax-delinquent", "domain": "data.richmondgov.com", "dataset_id": "83t5-hbac",
     "timezone": "America/New_York", "page_size": 2000, "flags": "tax_delinquent"},
    # Sonoma County, CA defaulted secured taxes (about 9,800 rows, updated 2026-11-24). The table has no owner name,
    # no separate state column and carries one row per tax year (rows merge by assessment number, largest amount kept).
    {"name": "sonoma-ca-defaulted-tax", "domain": "data.sonomacounty.ca.gov", "dataset_id": "bp8v-uax7",
     "timezone": "America/Los_Angeles", "page_size": 2000, "flags": "tax_delinquent",
     "mapping": {"address": "location_address", "city": "location_city_state", "parcel_id": "assessment_number",
                 "amount_owed": "defaultamt", "assessed_value": "billednetvalue", "mailing_address": "mailaddress1"}},
]


def load_sources(raw: str) -> List[dict]:
    """Parses LEAD_SOURCES_JSON. Bad entries are skipped (and logged), not fatal."""
    if not (raw or "").strip():
        raw = json.dumps(DEFAULT_SOURCES)
    try:
        items = json.loads(raw)
    except ValueError:
        log.error("LEAD_SOURCES_JSON is not valid JSON; lead worker has no sources")
        return []
    good, seen = [], set()
    for it in items if isinstance(items, list) else []:
        try:
            name = str(it["name"]).strip()
            if it.get("type") == "ckan":
                public_sources.validate_ckan(it["domain"], it["resource_id"])
            else:
                public_sources.validate_portal(it["domain"], it["dataset_id"])
            tz = it.get("timezone")
            if tz:
                follow_the_sun.is_daytime(tz)   # raises if not a real time zone
            if not name or name in seen:
                raise ValueError("missing or repeated name")
        except Exception as exc:  # noqa: BLE001
            log.error("lead source skipped (%s): %s", exc, it)
            continue
        seen.add(name)
        good.append(it)
    return good


def source_is_active(src: dict, now_utc: Optional[datetime] = None) -> bool:
    tz = src.get("timezone")
    return True if not tz else follow_the_sun.is_daytime(tz, now_utc)


def run_source_once(db, src: dict) -> dict:
    """One page of one source. Updates the cursor. Never raises."""
    name = src["name"]
    more = False
    cur = db.query(LeadSourceCursor).filter(LeadSourceCursor.name == name).first()
    if cur is None:
        cur = LeadSourceCursor(name=name, offset=0, pages_done=0)
        db.add(cur)
    page = max(1, min(int(src.get("page_size", 2000)), public_sources.MAX_ROWS))
    try:
        if src.get("type") == "ckan":
            rows = public_sources.fetch_ckan(src["domain"], src["resource_id"], limit=page, offset=cur.offset)
        else:
            rows = public_sources.fetch_socrata(src["domain"], src["dataset_id"], limit=page, offset=cur.offset,
                                                where=src.get("where"), app_token=src.get("app_token"))
        if src.get("flags"):
            rows = [dict(r, **{"flags": ";".join(x for x in (str(r.get("flags") or ""), src["flags"]) if x)})
                    if isinstance(r, dict) else r for r in rows]
        result = lead_ingest.ingest_rows(db, rows, src.get("mapping"), f"{src['domain']}/{src.get('dataset_id') or src.get('resource_id')}")
        cur.offset = 0 if len(rows) < page else cur.offset + len(rows)
        cur.pages_done = (cur.pages_done or 0) + 1
        cur.last_error = None
        cur.last_result = json.dumps({k: result[k] for k in ("received", "distinct_properties", "inserted", "updated", "rejected", "rejected_reasons")})
        more = len(rows) >= page
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        cur = db.query(LeadSourceCursor).filter(LeadSourceCursor.name == name).first() or LeadSourceCursor(
            name=name, offset=0, pages_done=0)
        db.add(cur)
        cur.last_error = str(exc)[:500]
        log.warning("lead source %s failed: %s", name, exc)
    cur.last_run = datetime.utcnow()
    db.commit()
    return {"name": name, "more": more, "last_result": cur.last_result, "last_error": cur.last_error}


def _cycle_sync() -> List[dict]:
    sources = load_sources(get_settings().lead_sources_json)
    out = []
    now = datetime.utcnow()
    for src in sources:
        if not source_is_active(src, now):
            continue
        started = time.monotonic()
        for _ in range(MAX_PAGES_PER_SOURCE_PER_CYCLE):
            with SessionLocal() as db:
                res = run_source_once(db, src)
            out.append(res)
            # keep going through the table while there are more rows; stop on error or when the time budget is spent
            if not res["more"] or res["last_error"] or time.monotonic() - started > SOURCE_TIME_BUDGET_SECONDS:
                break
    return out


async def lead_loop(stop: asyncio.Event) -> None:
    interval = max(60, get_settings().lead_loop_interval_seconds)
    while not stop.is_set():
        try:
            done = await asyncio.to_thread(_cycle_sync)
            heartbeat.beat("lead_worker", interval, f"{len(done)} source pass(es)")
            if done:
                log.info("lead worker pass: %s", done)
        except Exception as exc:  # noqa: BLE001
            heartbeat.beat("lead_worker", interval, error=repr(exc))
            log.exception("lead worker cycle failed; will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
