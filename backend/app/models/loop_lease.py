"""Leader-election leases so a singleton background loop only ever runs on ONE
instance at a time when the service is scaled to N instances. Each loop claims
or renews a time-boxed lease before doing any work; if another instance holds
it, this instance skips the cycle. If the leader instance dies, its lease
simply expires and the next instance to try claims it - no manual failover."""
from sqlalchemy import Column, DateTime, String

from app.core.database import Base


class BackgroundLoopLease(Base):
    __tablename__ = "background_loop_leases"
    loop_name = Column(String, primary_key=True)
    holder_id = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)
