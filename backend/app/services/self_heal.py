"""
Self-healing: finds revenue stuck in known dead-ends and repairs it, on its own, around the clock.

Each cycle (every 5 minutes):
  1. A closed auction with a winner but no payment started gets its transaction and payment instructions created
     (receive-only; at the recorded winning bid; the winner is told what to pay by the normal instructions route).
  2. A transaction stuck in needs_review whose bank credits cover the fee is recognized as collected.
Nothing is paid out, nothing is invented: each repair uses only amounts already recorded by the auction or confirmed
by the bank. Every repair is written to the audit log as 'self-heal' with what was fixed, and counted in the log so
repeat problems are visible (self-improving: GET /reports/go-live and /reports/revenue-pipeline show what remains).
"""
import asyncio
import logging

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.enums import UserRole
from app.models.listing import Listing
from app.models.transaction import Transaction, TransactionStatus
from app.models.user import User
from app.services import heartbeat, loop_lease, payments
from app.services.audit import record_audit_event
from app.services.fees import calculate_fee_minor_from_bps

log = logging.getLogger("pacific_rim.selfheal")


def heal_once(db, limit: int = 200) -> dict:
    admin = db.query(User).filter(User.role == UserRole.ADMIN).order_by(User.created_at).first()
    if admin is None:
        return {"note": "no admin user to attribute the audit entries to"}
    created = resolved = 0

    # 1. winners with no payment started
    unpaid = (db.query(Listing).filter(Listing.closed_at.isnot(None), Listing.winner_id.isnot(None),
                                       Listing.winning_bid_minor.isnot(None), Listing.compliance_hold.is_(False),
                                       ~Listing.id.in_(db.query(Transaction.listing_id))).limit(limit).all())
    for l in unpaid:
        fee_minor, rate_bps = calculate_fee_minor_from_bps(int(l.winning_bid_minor), l.platform_fee_rate_bps)
        t = Transaction(listing_id=l.id, buyer_id=l.winner_id, seller_id=l.seller_id, entity_code="PRA_LLC",
                        currency=l.currency or "USD", sale_amount_minor=int(l.winning_bid_minor),
                        platform_fee_rate_bps=rate_bps, platform_fee_minor=fee_minor)
        db.add(t)
        db.flush()
        try:
            payments.create_payment_instruction(db, t)   # assigns the payment reference if the destination is set
        except payments.PaymentError as exc:
            log.warning("self-heal: transaction %s created, instructions waiting: %s", t.id, exc)
        record_audit_event(db, actor_user_id=admin.id, actor_role="system", entity_type="transaction", entity_id=t.id,
                           action="self_heal_payment_started", before_state="no transaction",
                           after_state="status=pending", notes=f"closed auction {l.id}; winning bid {l.winning_bid_minor}")
        created += 1
    db.commit()

    # 2. needs_review transactions the bank credits already cover
    for t in db.query(Transaction).filter(Transaction.status == TransactionStatus.NEEDS_REVIEW).limit(limit).all():
        try:
            payments.resolve_needs_review(db, t.id)
        except payments.PaymentError:
            continue   # credits do not cover the fee yet; leave for a person
        record_audit_event(db, actor_user_id=admin.id, actor_role="system", entity_type="transaction", entity_id=t.id,
                           action="self_heal_needs_review_resolved", before_state="needs_review", after_state="fee_collected",
                           notes="bank credits received cover the fee")
        resolved += 1
    db.commit()
    return {"payments_started": created, "needs_review_resolved": resolved}


def _cycle() -> dict:
    with SessionLocal() as db:
        if not loop_lease.acquire(db, "self_heal"):
            return {"skipped": "another instance holds the lease this cycle"}
        return heal_once(db)


async def heal_loop(stop: asyncio.Event) -> None:
    interval = max(60, get_settings().self_heal_interval_seconds)
    while not stop.is_set():
        try:
            res = await asyncio.to_thread(_cycle)
            heartbeat.beat("self_heal", interval, res)
            if res.get("payments_started") or res.get("needs_review_resolved"):
                log.info("self-heal: %s", res)
        except Exception as exc:  # noqa: BLE001
            heartbeat.beat("self_heal", interval, error=repr(exc))
            log.exception("self-heal cycle failed; will retry")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
