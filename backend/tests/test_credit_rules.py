"""The money-critical rule for an incoming bank credit. Revenue only for an exact fee on a PENDING transaction."""
from decimal import Decimal

import pytest

from app.services import money
from app.services.credit_rules import decide_credit

FEE = 7_500_00  # $7,500.00


def test_exact_fee_on_pending_is_revenue():
    d = decide_credit("pending", "USD", FEE, "USD", FEE)
    assert (d.event_status, d.credit_account, d.new_txn_status) == ("applied", "REVENUE", "fee_collected")


@pytest.mark.parametrize("amount", [FEE - 1, FEE + 1, 1])
def test_wrong_amount_is_held_not_revenue(amount):
    d = decide_credit("pending", "USD", FEE, "USD", amount)
    assert (d.event_status, d.credit_account, d.new_txn_status) == ("needs_review", "UNAPPLIED_RECEIPTS", "needs_review")


def test_wrong_currency_is_held_not_revenue():
    d = decide_credit("pending", "USD", FEE, "EUR", FEE)
    assert d.credit_account == "UNAPPLIED_RECEIPTS" and d.new_txn_status == "needs_review"


def test_unknown_reference_is_unmatched():
    d = decide_credit(None, None, None, "USD", FEE)
    assert (d.event_status, d.credit_account, d.new_txn_status) == ("unmatched", "UNAPPLIED_RECEIPTS", None)


@pytest.mark.parametrize("settled", ["fee_collected", "refunded"])
def test_second_credit_never_moves_a_settled_transaction(settled):
    """Regression: a repeated payment (or the bank re-sending under a new id) used to flip a collected
    transaction to needs_review, and a later 'resolve' then booked the same fee as revenue twice."""
    d = decide_credit(settled, "USD", FEE, "USD", FEE)
    assert d.credit_account == "UNAPPLIED_RECEIPTS"
    assert d.new_txn_status is None          # transaction left exactly as it was
    assert d.event_status == "needs_review"


def test_needs_review_stays_in_review_on_further_credits():
    d = decide_credit("needs_review", "USD", FEE, "USD", 100)
    assert d.credit_account == "UNAPPLIED_RECEIPTS" and d.new_txn_status == "needs_review"


def test_manual_credit_amount_must_be_decimal_not_float():
    """Regression: the manual-credit route took a float, and usd_to_minor refuses floats, so it always errored."""
    assert money.usd_to_minor(Decimal("3525.50")) == 352_550
    with pytest.raises(TypeError):
        money.usd_to_minor(3525.50)
