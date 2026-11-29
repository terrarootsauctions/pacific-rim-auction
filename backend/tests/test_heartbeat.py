from datetime import datetime, timedelta, timezone
from app.services import heartbeat


def test_beat_counts_and_flags_overdue():
    heartbeat._state.clear()
    heartbeat.beat("x", 300, "ok")
    heartbeat.beat("x", 300, error="boom")
    s = heartbeat.snapshot()["x"]
    assert s["cycles"] == 2 and s["errors"] == 1 and s["last_error"] == "boom" and not s["overdue"]
    later = datetime.now(timezone.utc) + timedelta(seconds=700)
    assert heartbeat.snapshot(later)["x"]["overdue"] is True
