"""
Pure rules for what an incoming bank credit means for a transaction. Standard library only, so the
money-critical decision can be tested without a database.

Ground truth rule (see payments.py): revenue is recognised only for an exact fee match on a PENDING
transaction. Anything else is held as UNAPPLIED_RECEIPTS for review and never creates revenue.

Values are the same strings as BankEventStatus / TransactionStatus in models/enums.py.
"""
from typing import NamedTuple, Optional


class CreditDecision(NamedTuple):
    event_status: str                 # applied | needs_review | unmatched
    credit_account: str               # REVENUE | UNAPPLIED_RECEIPTS
    new_txn_status: Optional[str]     # None = leave the transaction exactly as it is


# A transaction in one of these states has already been settled one way or the other. A later credit
# (a repeated payment, or the bank re-sending under a new event id) is recorded as unapplied cash but must
# NOT move the transaction, otherwise a "resolve" would recognise the same fee as revenue twice.
SETTLED_STATES = ("fee_collected", "refunded")


def decide_credit(txn_status: Optional[str], txn_currency: Optional[str], fee_minor: Optional[int],
                  event_currency: str, event_amount_minor: int) -> CreditDecision:
    if txn_status is None:
        return CreditDecision("unmatched", "UNAPPLIED_RECEIPTS", None)
    if txn_status in SETTLED_STATES:
        return CreditDecision("needs_review", "UNAPPLIED_RECEIPTS", None)
    exact = (txn_status == "pending" and event_currency == txn_currency and event_amount_minor == fee_minor)
    if exact:
        return CreditDecision("applied", "REVENUE", "fee_collected")
    return CreditDecision("needs_review", "UNAPPLIED_RECEIPTS", "needs_review")
