from datetime import datetime

import pytest

from app.services import revenue_report as rr


def test_day_start_is_hawaii_midnight_in_utc():
    assert rr.day_start_utc("2026-11-12") == datetime(2026, 11, 12, 10, 0)   # HST is UTC-10, no daylight saving


def test_bad_date_is_refused():
    with pytest.raises(ValueError):
        rr.day_start_utc("11/12/2026")


def _pair(ts, entity, credit_acct, amount, cur="USD"):
    return [(ts, entity, "BANK_CASH", cur, amount, 0), (ts, entity, credit_acct, cur, 0, amount)]


def test_summary_counts_only_inside_window_and_separates_held_cash():
    since = rr.day_start_utc("2026-11-12")
    before, after = datetime(2026, 11, 12, 9, 59), datetime(2026, 11, 20, 12, 0)
    rows = (_pair(before, "PRA_LLC", "REVENUE", 999_00) +            # before the window: excluded
            _pair(after, "PRA_LLC", "REVENUE", 7_500_00) +
            _pair(after, "PRA_LLC", "REVENUE", 2_500_00) +
            _pair(after, "UNASSIGNED", "UNAPPLIED_RECEIPTS", 40_00))
    events = [(after, "applied", "USD", 7_500_00), (after, "applied", "USD", 2_500_00), (after, "unmatched", "USD", 40_00),
              (before, "applied", "USD", 999_00)]
    r = rr.summarize(rows, events, since)
    usd = r["totals_by_currency"]["USD"]
    assert usd["revenue_minor"] == 10_000_00 and usd["revenue"] == "10000.00"
    assert usd["held_for_review_minor"] == 40_00
    assert usd["bank_cash_credited_minor"] == 10_040_00                      # revenue + held cash
    assert r["by_entity"]["PRA_LLC"]["USD"]["revenue_minor"] == 10_000_00
    assert r["bank_events_by_status"]["applied"] == {"count": 2, "amount_minor": {"USD": 10_000_00}}
    assert r["bank_events_by_status"]["unmatched"]["count"] == 1


def test_until_is_exclusive_and_empty_period_is_empty():
    since, until = rr.day_start_utc("2026-11-12"), rr.day_start_utc("2026-11-13")
    ts = until
    r = rr.summarize(_pair(ts, "PRA_LLC", "REVENUE", 5_00), [(ts, "applied", "USD", 5_00)], since, until)
    assert r["totals_by_currency"] == {} and r["bank_events_by_status"] == {}
