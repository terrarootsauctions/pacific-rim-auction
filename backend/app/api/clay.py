from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.enums import UserRole
from app.models.property_lead import PropertyLead
from app.models.user import User
from app.services import clay, outreach_events
from app.services.lead_ingest import ingest_rows

router = APIRouter(prefix="/clay", tags=["clay"])


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


class PushIn(BaseModel):
    lead_ids: Optional[List[str]] = None   # omit to push every lead with status "new"
    limit: int = 500


@router.post("/push")
def push_to_clay(body: PushIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Send sourced leads to Clay for enrichment (skip-trace, contact append)."""
    q = db.query(PropertyLead)
    q = q.filter(PropertyLead.id.in_(body.lead_ids)) if body.lead_ids else q.filter(PropertyLead.status == "new")
    rows = q.limit(min(body.limit, 2000)).all()
    payload = [{"lead_id": r.id, "owner_name": r.owner_name, "address": r.address, "mailing_address": r.mailing_address,
                "city": r.city, "state": r.state, "zip": r.zip, "county": r.county, "parcel_id": r.parcel_id,
                "property_type": r.property_type} for r in rows]
    try:
        result = clay.push_leads(payload)
    except clay.ClayError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    for r in rows:
        r.status = "pushed_to_clay"
    db.commit()
    return result


# ---------------- Clay enrichment-result webhook ----------------
@router.post("/webhooks/result/{secret}")
async def receive_clay_result(secret: str, request: Request, db: Session = Depends(get_db)):
    """Clay's workflow posts enriched rows back here (same secret-in-URL pattern as the
    Reply.io webhook, since that is the only protection Clay's own webhooks offer). A wrong
    or missing secret looks like a page that does not exist."""
    configured = get_settings().clay_webhook_secret
    if not configured:
        raise HTTPException(status_code=503, detail="Webhook receiver is not configured (CLAY_WEBHOOK_SECRET).")
    if not outreach_events.secret_matches(configured, secret):
        raise HTTPException(status_code=404, detail="Not found")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Body must be JSON.")
    rows = body if isinstance(body, list) else body.get("rows") or body.get("records") or [body]
    if not isinstance(rows, list):
        raise HTTPException(status_code=400, detail="Expected a list of enriched rows.")
    return ingest_rows(db, rows, None, "clay-enrichment")
