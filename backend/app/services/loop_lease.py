"""Leader-election for background loops, so autoscaling to N instances never
means N copies of the same loop processing the same rows twice.

How it works: each loop calls acquire(db, "loop_name") once per cycle, before
touching any real work. It does an atomic UPDATE that only succeeds if the
lease is unclaimed, expired, or already held by this same process. If the
UPDATE affects zero rows, another instance currently holds the lease and this
instance skips the cycle entirely - no rows are read or written.
"""
import os
import uuid
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

# One id per running process - stable for the life of this instance, unique
# across instances even if Render does not expose its own instance id.
HOLDER_ID = os.environ.get("RENDER_INSTANCE_ID") or f"proc-{uuid.uuid4().hex[:12]}"


def acquire(db: Session, loop_name: str, lease_seconds: int = 90) -> bool:
    now = datetime.utcnow()
    expires = now + timedelta(seconds=lease_seconds)
    db.execute(text("""
        INSERT INTO background_loop_leases (loop_name, holder_id, expires_at)
        VALUES (:name, :holder, :expires)
        ON CONFLICT (loop_name) DO NOTHING
    """), {"name": loop_name, "holder": HOLDER_ID, "expires": expires})
    result = db.execute(text("""
        UPDATE background_loop_leases
        SET holder_id = :holder, expires_at = :expires
        WHERE loop_name = :name AND (expires_at < :now OR holder_id = :holder)
    """), {"name": loop_name, "holder": HOLDER_ID, "expires": expires, "now": now})
    db.commit()
    return result.rowcount > 0
