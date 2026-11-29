from datetime import date, datetime, timezone

import pytest

from app.services import auction_calendar as ac
from app.services.auction_events_data import EVENTS

NOW = datetime(2026, 11, 29, 6, 44, tzinfo=timezone.utc)   # Sat 2026-11-28 20:44 Hawaii time


def test_first_tuesday_matches_known_texas_sale_dates():
    assert ac.first_tuesday(2026, 12) == date(2026, 12, 1)
    assert [ac.first_tuesday(2027, m) for m in (1, 2, 3)] == [date(2027, 1, 5), date(2027, 2, 2), date(2027, 3, 2)]
    assert all(ac.first_tuesday(2026, m).weekday() == 1 and ac.first_tuesday(2026, m).day <= 7 for m in range(1, 13))


def test_seed_data_is_valid_unique_and_sourced():
    assert len({e["id"] for e in EVENTS}) == len(EVENTS)
    for e in EVENTS:
        assert ac.validate_event(e) == [], e["id"]


def test_nothing_starts_within_24_hours_of_saturday_night_but_tuesday_is_next():
    r = ac.upcoming(EVENTS, NOW, days=7)
    assert r["starting_within_24h"] == []
    assert r["events"][0]["id"] in ("howard-tx-2026-12-01", "bexar-tx-2026-12-01")
    ids = [e["id"] for e in r["events"]]
    assert "kauai-oio-2026-12-03" in ids and "treasury-vessel-air-2026-12-02" in ids
    assert "treasury-rp-2026-12-11" not in ids                      # Dec 11 is outside a 7-day window


def test_counts_are_separate_by_category_and_region_and_unknown_is_not_zero():
    r = ac.upcoming(EVENTS, NOW, days=7)
    assert r["counts_by_category"]["properties"] == {"events": 3, "items_counted": 556, "events_with_unknown_count": 0}
    assert r["counts_by_category"]["other"] == {"events": 1, "items_counted": 0, "events_with_unknown_count": 1}   # Dec 9 is outside 7 days
    assert r["counts_by_category"]["vehicles"]["events"] == 0
    assert r["counts_by_region"]["hawaii"]["items_counted"] == 1
    assert r["counts_by_region"]["mainland"]["items_counted"] == 555


def test_event_within_24_hours_is_flagged_and_started_events_are_dropped():
    e = {**EVENTS[2]}                                              # Kauai, Dec 3 12:00 HST = 22:00 UTC
    soon = ac.upcoming([e], datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc), days=7)
    assert [x["id"] for x in soon["starting_within_24h"]] == [e["id"]]
    assert ac.upcoming([e], datetime(2026, 12, 3, 22, 30, tzinfo=timezone.utc), days=7)["events"] == []


def test_validate_rejects_bad_events():
    bad = {"id": "x", "category": "boats", "region": "moon", "title": "t", "location": "l",
           "starts_at": "12/01/2026", "source_url": "http://x", "verified_on": "2026-11-28", "count_basis": "b", "count": -1}
    problems = ac.validate_event(bad)
    assert len(problems) >= 4
