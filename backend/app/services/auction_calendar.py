"""
Auction calendar (PURE, standard library only). READ ONLY.

Answers: what is open today, in the next 24 hours, and in the next N days, with separate counts per category
(properties / vehicles / equipment / other) and per region (hawaii / mainland / international), so counts never mix.

Events live in auction_events_data.py. Every event there was read from a named source on the date in
`verified_on`; this module never invents events and never guesses a count (a missing count stays None and is
reported as "unknown", not zero). It does not bid, register or move money.

Day boundaries use Hawaii time (the business's day). A date-only start (no time published) is treated as an
all-day event on that date.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

HST = ZoneInfo("Pacific/Honolulu")
CATEGORIES = ("properties", "vehicles", "equipment", "other")
REGIONS = ("hawaii", "mainland", "international")
REQUIRED = ("id", "category", "region", "title", "location", "starts_at", "source_url", "verified_on", "count_basis")


def first_tuesday(year: int, month: int) -> date:
    """Texas trustee and tax-foreclosure sales are held on the first Tuesday of the month."""
    d = date(year, month, 1)
    return d + timedelta(days=(1 - d.weekday()) % 7)  # Monday=0, Tuesday=1


def validate_event(e: dict) -> List[str]:
    problems = [f"missing {k}" for k in REQUIRED if not e.get(k)]
    if e.get("category") not in CATEGORIES:
        problems.append(f"category must be one of {CATEGORIES}")
    if e.get("region") not in REGIONS:
        problems.append(f"region must be one of {REGIONS}")
    if e.get("count") is not None and (not isinstance(e["count"], int) or e["count"] < 0):
        problems.append("count must be a non-negative integer or None")
    if e.get("source_url") and not str(e["source_url"]).startswith("https://"):
        problems.append("source_url must be https")
    try:
        start(e)
    except Exception:
        problems.append("starts_at must be YYYY-MM-DD or an ISO datetime with a UTC offset")
    return problems


def start(e: dict) -> Tuple[Optional[datetime], date]:
    """(instant, hawaii_date). instant is None for a date-only start."""
    s = e["starts_at"]
    if len(s) == 10:
        return None, date.fromisoformat(s)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        raise ValueError("datetime needs a UTC offset")
    return dt, dt.astimezone(HST).date()


def upcoming(events: Iterable[dict], now: datetime, days: int = 7) -> dict:
    """Events starting from now through `days` days ahead (Hawaii calendar days), nearest first."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    today = now.astimezone(HST).date()
    last = today + timedelta(days=days)
    rows: List[dict] = []
    for e in events:
        instant, hdate = start(e)
        if instant is not None and instant < now:
            continue                       # already started
        if hdate < today or hdate > last:
            continue
        hours = round((instant - now).total_seconds() / 3600, 1) if instant is not None else None
        rows.append({**e, "starts_hst_date": hdate.isoformat(), "hours_until": hours,
                     "days_until": (hdate - today).days})
    rows.sort(key=lambda r: (r["starts_hst_date"], r["starts_at"]))
    within_24h = [r for r in rows if r["hours_until"] is not None and r["hours_until"] <= 24]
    return {
        "now_hst": now.astimezone(HST).strftime("%Y-%m-%d %H:%M %Z"),
        "window_days": days,
        "starting_within_24h": within_24h,
        "events": rows,
        "counts_by_category": _counts(rows, "category", CATEGORIES),
        "counts_by_region": _counts(rows, "region", REGIONS),
    }


def _counts(rows: List[dict], key: str, keys: Tuple[str, ...]) -> Dict[str, dict]:
    out = {k: {"events": 0, "items_counted": 0, "events_with_unknown_count": 0} for k in keys}
    for r in rows:
        c = out[r[key]]
        c["events"] += 1
        if r.get("count") is None:
            c["events_with_unknown_count"] += 1
        else:
            c["items_counted"] += r["count"]
    return out
