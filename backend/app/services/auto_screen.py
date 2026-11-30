"""
Automatic Do No Harm legality screen - runs on its own, around the clock.

Do No Harm means: nothing that is not legal goes forward; what is not legal is expelled.
Every cycle, each VERIFIED asset still 'pending' is screened:
  * its country's legal-review node must not be RESTRICTED, SUSPENDED or have a recorded check failure;
  * its claimant's name must pass the platform's sanctions screen.
Pass = 'cleared' (moves forward). Fail = 'flagged' and the asset is REJECTED (expelled), with the reason on record.
Every decision goes to the audit log with the reason and 'auto-screen' as the reviewer.
Passing does not make anything live: a listing still needs the country's legal-review node ACTIVE, the lawful basis,
and for real property the three inspections.
"""
import asyncio
import logging

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.asset import Asset
from app.models.enums import AssetStatus, UserRole
from app.models.jurisdiction_node import NodeStatus
from app.models.user import User
from app.services import compliance, heartbeat, loop_lease, sanctions
from app.services.audit import record_audit_event

log = logging.getLogger("pacific_rim.autoscreen")
_BLOCKED = (NodeStatus.RESTRICTED, NodeStatus.SUSPENDED, NodeStatus.CHECK_FAILED)


def screen_batch(db, limit: int = 500) -> dict:
    admin = db.query(User).filter(User.role == UserRole.ADMIN).order_by(User.created_at).first()
    if admin is None:
        return {"screened": 0, "note": "no admin user to attribute the audit entries to"}
    assets = (db.query(Asset).filter(Asset.status == AssetStatus.VERIFIED, Asset.do_no_harm_cleared == "pending")
              .limit(limit).all())
    cleared = expelled = 0
    for a in assets:
        reasons = []
        node = compliance.get_jurisdiction_node(db, a.source_country, a.source_region)
        if node is not None and node.status in _BLOCKED:
            reasons.append(f"jurisdiction node is {node.status.value}")
        claimant = db.query(User).filter(User.id == a.claimant_id).first() if a.claimant_id else None
        if claimant is not None and get_settings().sanctions_screening_enabled:
            result = sanctions.SCREENER.screen([claimant.full_name])
            if not result["clear"]:
                reasons.append("sanctions: " + str(result["reason"]))
        if reasons:
            a.do_no_harm_cleared = "flagged"
            a.status = AssetStatus.REJECTED   # expelled
        else:
            a.do_no_harm_cleared = "cleared"
        record_audit_event(db, actor_user_id=admin.id, actor_role="system", entity_type="asset", entity_id=a.id,
                           action="do_no_harm_expelled" if reasons else "do_no_harm_reviewed",
                           before_state="do_no_harm_cleared=pending",
                           after_state=("do_no_harm_cleared=flagged, status=rejected" if reasons else "do_no_harm_cleared=cleared"),
                           notes="reviewed_by: auto-screen. " + ("; ".join(reasons) or "node not blocked; claimant passed sanctions screen"))
        expelled += bool(reasons)
        cleared += not reasons
    db.commit()
    return {"screened": len(assets), "cleared": cleared, "expelled": expelled}


def _cycle() -> dict:
    with SessionLocal() as db:
        if not loop_lease.acquire(db, "auto_screen"):
            return {"skipped": "another instance holds the lease this cycle"}
        return screen_batch(db)


async def screen_loop(stop: asyncio.Event) -> None:
    interval = max(60, get_settings().auto_screen_interval_seconds)
    while not stop.is_set():
        try:
            res = await asyncio.to_thread(_cycle)
            heartbeat.beat("auto_screen", interval, res)
            if res.get("screened"):
                log.info("auto-screen: %s", res)
        except Exception as exc:  # noqa: BLE001
            heartbeat.beat("auto_screen", interval, error=repr(exc))
            log.exception("auto-screen cycle failed; will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
