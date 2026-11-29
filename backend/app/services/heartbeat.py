"""Loop heartbeat (standard library only). Each background loop calls beat() after every cycle, so an admin can read
exactly when each loop last ran, how many cycles it has completed, and its last result or error. In memory:
it resets when the service restarts, and it reports only what this running instance did."""
import threading
from datetime import datetime, timezone
from typing import Dict, Optional

_lock = threading.Lock()
_state: Dict[str, dict] = {}


def beat(name: str, interval_seconds: int, result=None, error: Optional[str] = None) -> None:
    now = datetime.now(timezone.utc)
    with _lock:
        s = _state.setdefault(name, {"cycles": 0, "errors": 0})
        s["cycles"] += 1
        s["interval_seconds"] = int(interval_seconds)
        s["last_run_utc"] = now.isoformat(timespec="seconds")
        s["last_result"] = None if result is None else str(result)[:300]
        if error:
            s["errors"] += 1
            s["last_error"] = error[:300]


def snapshot(now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    out = {}
    with _lock:
        for name, s in _state.items():
            age = (now - datetime.fromisoformat(s["last_run_utc"])).total_seconds()
            late = age > 2 * s["interval_seconds"] + 30
            out[name] = {**s, "seconds_since_last_run": int(age), "overdue": late}
    return out
