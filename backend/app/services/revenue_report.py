"""
Revenue report from the ledger (PURE, standard library only). READ ONLY.

What it reports: money the ledger recorded because First Hawaiian Bank confirmed a credit (a signed bank
notification, an admin-entered statement line, or an imported ISO 20022 statement). It is NOT a bank balance
and is not read from any Stripe account; compare it with the bank statement before relying on it.

  revenue            exact platform fees recognised (ledger account REVENUE)
  held_for_review    cash that arrived but could not be recognised as revenue (UNAPPLIED_RECEIPTS)
  bank_cash_credited total cash credited to the bank per the ledger (BANK_CASH)
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, Optional, Tuple
from zoneinfo import ZoneInfo

from app.services import money

HST = ZoneInfo("Pacific/Honolulu")


def day_start_utc(day: str) -> datetime:
    """Start of a calendar day in Hawaii time (the business's day), as a naive UTC datetime to match the
    database's utcnow() timestamps. Raises ValueError for a bad date."""
    d = date.fromisoformat(day)
    return datetime(d.year, d.month, d.day, tzinfo=HST).astimezone(timezone.utc).replace(tzinfo=None)


def summarize(ledger_rows: Iterable[Tuple], event_rows: Iterable[Tuple], since: datetime,
              until: Optional[datetime] = None) -> dict:
    """ledger_rows: (created_at, entity_code, account_code, currency, debit_minor, credit_minor)
    event_rows:  (received_at, status, currency, amount_minor)"""
    def inside(ts):
        return ts is not None and ts >= since and (until is None or ts < until)

    by: Dict[Tuple[str, str, str], int] = defaultdict(int)       # (entity, currency, account) -> net credit
    for ts, entity, account, cur, debit, credit in ledger_rows:
        if inside(ts):
            by[(entity, cur, account)] += int(credit) - int(debit)
    entities: Dict[str, Dict[str, dict]] = {}
    totals: Dict[str, dict] = {}
    for (entity, cur, account), net in by.items():
        for target in (entities.setdefault(entity, {}), totals):
            row = target.setdefault(cur, {"revenue_minor": 0, "held_for_review_minor": 0, "bank_cash_credited_minor": 0})
            if account == "REVENUE":
                row["revenue_minor"] += net
            elif account == "UNAPPLIED_RECEIPTS":
                row["held_for_review_minor"] += net
            elif account == "BANK_CASH":
                row["bank_cash_credited_minor"] -= net            # BANK_CASH is a debit-normal account
    for rows in list(entities.values()) + [totals]:
        for row in rows.values():
            for k in [k for k in row if k.endswith("_minor")]:
                row[k.replace("_minor", "")] = money.format_minor(row[k])
    events: Dict[str, dict] = {}
    for ts, status, cur, amount in event_rows:
        if inside(ts):
            e = events.setdefault(status, {"count": 0, "amount_minor": {}})
            e["count"] += 1
            e["amount_minor"][cur] = e["amount_minor"].get(cur, 0) + int(amount)
    return {
        "since_utc": since.isoformat(), "until_utc": until.isoformat() if until else None,
        "totals_by_currency": totals, "by_entity": entities, "bank_events_by_status": events,
        "note": ("From the ledger: credits First Hawaiian Bank confirmed. Not a bank balance and not Stripe data. "
                 "Anything in held_for_review or events needs_review/unmatched is cash that arrived but is not recognised as revenue."),
    }
