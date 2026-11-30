"""
Automatic owner outreach (24/7). OFF until OUTREACH_AUTOPUSH_CAMPAIGN_ID is set to a real Reply.io campaign id.

Each cycle sends new leads that HAVE AN EMAIL to that campaign, using the same gates as POST /leads/push-outreach:
opted-out emails are skipped, leads whose source says claims are closed are held, a lead is marked contacted only
after Reply.io accepted it, and the loop stops after repeated Reply.io failures. A daily cap (Hawaii day) limits volume.
It does not touch assets, listings, compliance or money. Leads without an email are never contacted (the public
tax tables carry no owner emails; emailed leads come from CSV/records imports).
"""
import asyncio
import logging
from datetime import datetime


log = logging.getLogger("pacific_rim.outreach_autopush")


def remaining_today(cap: int, sent_today: int) -> int:
    """How many more leads may be sent today (never negative)."""
    return max(0, int(cap) - int(sent_today))


def batch_size(remaining: int, per_cycle: int) -> int:
    return max(0, min(int(remaining), int(per_cycle), 200))


def _cycle_sync() -> dict:
    from app.api import leads as leads_api
    from app.core.config import get_settings
    from app.core.database import SessionLocal
    from app.models.property_lead import PropertyLead
    from app.services import loop_lease, revenue_report
    s = get_settings()
    if not s.outreach_autopush_campaign_id or not s.reply_io_api_key:
        return {}
    db = SessionLocal()
    try:
        if not loop_lease.acquire(db, "outreach_autopush"):
            return {"skipped": "another instance holds the lease this cycle"}
        since = revenue_report.day_start_utc(datetime.now(revenue_report.HST).date().isoformat())
        sent_today = db.query(PropertyLead).filter(PropertyLead.status == "contacted",
                                                   PropertyLead.updated_at >= since).count()
        n = batch_size(remaining_today(s.outreach_autopush_daily_cap, sent_today), s.outreach_autopush_per_cycle)
        if n == 0:
            return {}
        body = leads_api.PushIn(campaign_id=s.outreach_autopush_campaign_id, limit=n,
                                min_score=s.outreach_autopush_min_score)
        return leads_api.push_to_outreach(body, db, None)
    finally:
        db.close()


async def autopush_loop(stop: asyncio.Event) -> None:
    from app.core.config import get_settings
    from app.services import heartbeat
    interval = max(300, get_settings().outreach_autopush_interval_seconds)
    while not stop.is_set():
        try:
            done = await asyncio.to_thread(_cycle_sync)
            heartbeat.beat("outreach_autopush", interval, done or "nothing to send")
            if done:
                log.info("outreach autopush: %s", done)
        except Exception as exc:  # noqa: BLE001
            heartbeat.beat("outreach_autopush", interval, error=repr(exc))
            log.exception("outreach autopush cycle failed; will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
