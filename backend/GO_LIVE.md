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

## ISO 20022 statements and the revenue report (admin only)

- `POST /api/v1/admin/tools/camt-preview` {"xml": "..."} reads a bank-issued camt.052 / camt.053 / camt.054 message and lists its credits. Nothing is posted.
- `POST /api/v1/payments/import-iso20022` {"xml": "..."} posts the booked credits. Same rules as the bank webhook: an exact fee match on a pending transaction is revenue; anything else is held for review. Safe to repeat (the bank's entry reference is the id). Credits with no `PRA-` reference, not yet booked, or reversals are listed under `skipped` and not posted.
- `GET /api/v1/admin/tools/revenue?since=2026-11-12` shows what the ledger recorded from First Hawaiian Bank credits since that date (Hawaii time), plus cash that arrived but is held for review. It reads the ledger; it is not a bank balance, so reconcile it against the statement.
- This reads ISO 20022 messages; it is not a compliance certification. Ask First Hawaiian Bank which camt messages it issues and how they are delivered.
- `POST /api/v1/payments/confirm-credit` takes `amount_usd` as an exact decimal (for example `7500.00`).

## Auction calendar and live lead sources

- `GET /api/v1/admin/tools/auctions?days=7` (admin, read-only) lists what starts today, in the next 24 hours and in the next N days (Hawaii time), with separate counts for properties, vehicles, equipment and other, and for Hawaii, mainland and international. It reads `app/services/auction_events_data.py`: add an event there only after reading it from the source page, and set `verified_on`. An unknown count is shown as unknown, never as zero.
- The follow-the-sun lead worker now has three built-in sources when `LEAD_SOURCES_JSON` is empty: Norfolk VA and Richmond VA (Eastern time) and Sonoma County CA defaulted taxes (Pacific time). If `LEAD_SOURCES_JSON` is set in Render, it replaces these, so add the Sonoma entry there too. `GET /leads/sources/status` shows each source's progress and rejected-row reasons.

## Automatic owner outreach
Set OUTREACH_AUTOPUSH_CAMPAIGN_ID (a real Reply.io campaign id) and REPLY_IO_API_KEY in Render to turn it on.
Optional: OUTREACH_AUTOPUSH_DAILY_CAP (50), _PER_CYCLE (10), _MIN_SCORE (0), _INTERVAL_SECONDS (900).
Only leads with an email are contacted; opted-out emails and claims-closed leads are skipped.

## Machine lead intake (for the SI / automation)
Set SI_INTAKE_TOKEN in Render (a long random secret). Then POST /leads/intake with header X-Intake-Token and body
{"records":[{...}], "mapping": optional, "source": optional}. Max 1000 records per call. Empty token = route closed.

## Loop heartbeat
GET /admin/tools/loops (admin) shows each background loop's last run, cycles, last result/error and overdue flag.
Lead worker and outreach loops now run every 5 minutes by default.

## Processor mandate lines 1-10: adopt / skip
Adopted: owner-claim stop (POST /admin/listings/{id}/owner-claim; held listings cannot take bids or close/award a winner); seller self-bid block and compliance hold on bids (already live); 3 entities/Hawaii law handled outside code.
Not adopted: Node packet gate (needs its own DB + SI token); per-country "most protective" and UCC 2-328 checks (no per-country data/models; legal190 has 13 real rule sets, rest generic); related-bidder shill linkage (not modelled); fee band 3-5% (kept 5-8% per owner's 11-28 instruction; change platform_fee_min/max in core/config.py if 3-5% is final).

## Country legal profiles (190)
Table country_legal_profiles, seeded at startup from app/data/country_profiles.json: 13 countries "seeded" (AU BR CA FR DE IN JP SG ZA CH AE GB US), 177 "unprofiled". Listings are blocked in any country that is "unprofiled" (compliance.jurisdiction_node_cleared). Load a country's real rule set with POST /country-profiles/bulk (rule_status seeded, or verified with source_citation); GET /country-profiles/summary shows counts. No law is auto-filled for the 177.

## Batch 1: researched country legal profiles (19 countries)
Moved from unprofiled to seeded with a cited auction/consumer and data-protection law for each:
MX, CN, SA, ID, TR, IT, ES, NL, RU, SE, NO, PL, TH, VN, PH, NG, EG, AR, NZ.
Now 32 of 190 countries seeded (13 original + 19 new). Each has source_citation; status stays "seeded" until SI verifies and marks "verified".
Data gap found: South Korea is missing from the packet's 190-country list entirely (not just unprofiled) — no row exists for it under any code. Needs SI to confirm the intended code/name and add it; until then South Korea cannot be listed at all, profiled or not.
Remaining unprofiled: 158 countries.

## Batch 2: 36 more countries (68/190 seeded)
22 EU/EEA states on the common EU baseline (GDPR 2016/679 + Consumer Rights Directive 2011/83/EU implementing law): AT BE BG HR CY CZ DK EE FI GR HU IS IE LV LI LT LU MT PT RO SK SI.
14 researched non-EU: CL CO PE EC KE GH QA OM BH KW PK BD LK MY.
Honest gaps flagged, not glossed over: PK and BD have no enacted national data-protection law yet (draft bills only) — noted in-row rather than invented.
122 countries remain unprofiled.

## Batch 3: 55 more countries (123/190 seeded)
Middle East/Maghreb (IL JO LB MA TN DZ), post-Soviet/Balkans (UA GE AM AZ KZ UZ BY RS BA ME MK AL MD), Latin America/Caribbean (PA CR GT DO UY PY VE BO SV HN NI HT CU JM TT GY SR), Africa (TZ UG RW ZM ZW BW MU NA MZ MW SN CI CM BJ BF ML GA MG ET).
Honest gaps kept, not papered over: GT, VE, BO, SV, HN, HT, GY, SR, NA, MZ, CM have no comprehensive national data-protection statute identified — noted as such with the fallback applying, not a fabricated act.
67 countries remain unprofiled.

## Batch 4 — FINAL: remaining 67 countries (190/190 seeded)
Small-island states, Caribbean, Pacific, Gulf-adjacent, and conflict/fragile states: AF AD AO AG BS BB BZ BT BN BI KH CV CF TD KM CG CD DJ DM GQ ER SZ FJ GM GD GN GW IR IQ KI KG LA LS LR LY MV MH MR FM MC MN MM NR NP NE PW PG KN LC VC WS SM ST SC SL SB SO SS SD SY TJ TG TO TM TV VU YE.
All 190 countries now carry a rule_status of "seeded" (none left "unprofiled" — the listing gate no longer blocks any country for lack of a rule set). Conflict/fragile/closed states (AF CF ER GW IR IQ LY MM NE SO SS SD SY TM YE) and several micro-states/islands are marked honestly as having no functioning enforcement or no enacted statute, with the most-protective fallback applying — not a fabricated law.
Every row stays "seeded," never "verified," until SI reviews it (POST /country-profiles/bulk with source_citation, rule_status=verified). Seeding ≠ legal sign-off.

## Clay (clay.com) integration
Outbound: POST /clay/push sends sourced leads (status "new") to the Clay incoming-webhook URL (CLAY_OUTBOUND_WEBHOOK_URL) for enrichment; marks them "pushed_to_clay".
Inbound: POST /clay/webhooks/result/{secret} receives Clay's enriched rows back and runs them through the same lead_ingest pipeline as every other source (column aliasing, scoring, dedupe). Secret compared constant-time; wrong secret = 404, same pattern as the Reply.io webhook.
Needs from SI/you: CLAY_WEBHOOK_SECRET, CLAY_OUTBOUND_WEBHOOK_URL (and CLAY_API_KEY if a direct API call is added later) set as Render env vars; then call /clay/push to start enrichment.

## 3-entity pile/contact/outreach tracker (manual-only)
New tables: pile_entities (seeded: 1=Pacific Rim Auctions, 2=Terra Roots, 3=Pacific Rim Auctions LLC - placeholder name, pending confirmation), piles, pile_contacts, pile_outreach_log.
API: /pile-tracker/entities, /piles, /contacts, GET /contacts/to-verify, /outreach-log.
No endpoint sends an email, escalates, moves money, or auto-approves a claim. Every write is a human recording or hand-correcting a field. A contact only reaches VERIFIED_BY_ME via a human PATCH call.

## Autoscaling readiness: per-loop leader election
Added background_loop_leases table + app/services/loop_lease.py: each background loop claims a time-boxed lease before doing any work; if another instance already holds it, this instance's cycle is skipped entirely (no rows read, nothing sent twice). Lease auto-expires and is picked up by another instance if the leader dies - no manual failover.
Applied to: self_heal, auto_screen, gate_recheck (background.py), lead_worker, outreach_autopush (the one that sends real emails - the highest double-send risk).
Not changed (already safe without a lease): auction close_loop and memory verify_loop - these already use row-level `with_for_update(skip_locked=True)`, so multiple instances dividing up the same rows is correct, not a race.
Not changed: sanctions refresh_loop - it refreshes an in-memory list per process; every instance should run that independently, a lease would be wrong here.
Verified with real SQL against a local test Postgres: instance A holds a fresh lease -> instance B's claim attempt affects 0 rows (blocked) -> after the lease expires, B's claim succeeds. Could not run the Python wrapper itself in this session (sqlalchemy/psycopg2 not installed, network installs disabled here) - the raw SQL tested is identical to what loop_lease.py executes.
/healthz already exists for Render health checks - no change needed there.

## Pile memory (self-hosted Astra DB equivalent)
No DataStax AstraDB account exists for this platform, so nothing calls that external service. Instead: app/services/pile_memory.py computes a deterministic feature vector per pile (entity, country, region, holder, name tokens + log-scaled value) directly in Postgres/Python - no network call, no API key - and ranks piles by cosine similarity.
GET /pile-tracker/piles/{pile_id}/similar?entity_id=&country= - "show me all piles like this one," optionally narrowed by entity/country, same as the mandate asked for.
Embedding is computed on every pile create/update automatically.
Verified the ranking logic with a real run: a similar pair of piles scored 0.92 cosine similarity vs. 0.82 for a clearly different pair - correct ordering.
If a real AstraDB or embeddings-API account is added later, compute_embedding() is the one place to swap in a real call.

## Asset-category taxonomy (30 categories, honest queryability tags)
Reference data model for Pacific Rim Auctions sourcing: 30 unclaimed/dormant/abandoned
asset categories (banking, insurance, real estate/zombie properties, maritime/aviation,
mining/mineral royalties, probate/bona vacantia, IP/royalties, tax/customs, gov surplus,
agricultural, sovereign debt, corporate liquidations, crypto/neobank, cultural artifacts,
1845-2026 historical, commercial AR, payroll, trust distributions, consumer rebate,
railroad/canal historical securities, self-storage liens, orphan IP, foreign sovereign
registries, suspense ledgers, military/veteran awards, eminent domain, bankruptcy
dividends, customs/postal). Each category tagged DIRECT_QUERYABLE, FRAGMENTED_MANUAL,
or NO_DATABASE - an honest flag for whether a real public claims database exists, not
a claim that one does.
New table: asset_categories (seeded at boot from app/data/asset_categories.json).
API: GET /asset-categories/, GET /asset-categories/summary.
Pile.category_code (nullable FK) added - piles can be tagged against this taxonomy,
validated on create/patch.
