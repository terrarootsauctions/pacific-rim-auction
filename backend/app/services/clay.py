"""Clay (clay.com) integration.

Outbound: push newly-sourced leads to a Clay table's incoming webhook so Clay's
enrichment workflows (skip-trace, contact finding, phone/email append) can run on them.
Inbound: Clay's own workflow webhook posts enriched rows back to this platform; they are
ingested through the same lead pipeline as any other source, via column aliasing, so no
Clay-specific field names are hardcoded here.
"""
from typing import Dict, List

import requests

from app.core.config import get_settings


class ClayError(Exception):
    pass


def push_leads(rows: List[dict]) -> dict:
    """POST a batch of lead dicts to the configured Clay incoming webhook, for enrichment.
    Does not mutate anything locally - Clay sends results back via the inbound webhook."""
    st = get_settings()
    if not st.clay_outbound_webhook_url:
        raise ClayError("CLAY_OUTBOUND_WEBHOOK_URL is not configured.")
    sent = 0
    errors: List[str] = []
    for row in rows:
        try:
            resp = requests.post(st.clay_outbound_webhook_url, json=row, timeout=20)
            resp.raise_for_status()
            sent += 1
        except requests.RequestException as exc:
            errors.append(str(exc))
    return {"sent": sent, "total": len(rows), "errors": errors[:20]}
