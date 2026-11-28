# Go-live checklist (everything here is in main; steps marked YOU need an admin login)

Open `GET /api/v1/reports/go-live` any time: it lists what is blocking revenue right now and the exact call for each.

Open `<your Render address ending .onrender.com>/docs` (or your domain once it points at Render). Tap **Authorize**,
log in with your admin email and password. `GET /healthz` should show `{"status":"ok"}`.

1. AUTOMATIC  Do No Harm screens itself every 5 minutes and expels anything not legal (LEADS.md section 17); the bulk call is still there for manual use.
2. YOU  `PATCH /api/v1/jurisdiction-nodes/{id}/review` - status ACTIVE + reviewer name, per country with completed legal review.
        `GET /api/v1/jurisdiction-nodes/coverage` shows how many are ACTIVE.
3. Lead search runs by itself (built-in sources). Watch it: `GET /api/v1/leads/sources/status`.
   See leads (highest estimated revenue first): `GET /api/v1/leads`. Export: `GET /api/v1/leads/export.csv`.
   Load a file of leads: `POST /api/v1/leads/import-csv`.
4. Send leads to outreach: `POST /api/v1/leads/push-outreach` (needs a real Reply.io campaign id).
   Replies and opt-outs: set `REPLY_IO_WEBHOOK_SECRET` in Render, then `POST /api/v1/outreach/webhooks/subscribe`.
5. Money: `GET /api/v1/reports/revenue-pipeline` (winners waiting to pay, unclaimed-property funnel),
   `GET /api/v1/reports/commission` (closed sales). Record a credit from the bank statement:
   `POST /api/v1/payments/confirm-credit`. Winners pay at `POST /api/v1/payments/checkout`.
Render settings used: FHB_ACCOUNT_NUMBER (checkout), FHB_WEBHOOK_SECRET (bank notifications),
REPLY_IO_API_KEY, REPLY_IO_WEBHOOK_SECRET, OPENAI_API_KEY + ASTRA_MODEL (legal drafts), LEAD_SOURCES_JSON (optional).
Details: LEADS.md, ASTRA.md.
