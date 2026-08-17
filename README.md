# BidRadar — Working Application (V1.0)

This is a real, multi-user, database-backed version of BidRadar — not the
single hardcoded HTML file from the ChatGPT prototype. It has:

- A real database (SQLite locally — swap to Postgres with one line when you outgrow it)
- Login with hashed passwords and JWT sessions
- **Multi-tenancy**: HTPS and RTS Africa are separate paying tenants who cannot see
  each other's opportunities (this was tested and verified — see "What was tested" below)
- A REST API any future integration (scraper, email parser, n8n workflow) can write into
- The same screens as your V0.5 prototype — Command Centre, Opportunities, Project Radar,
  Account Intelligence, Sales Pipeline, Company DNA, Add Opportunity — now backed by real data
  instead of a JS array

Your 20 real HTPS/RTS Africa opportunities from the validation phase are pre-loaded.

## Why it's built this way

Per your own principle in the planning notes — **"don't automate before we've proven the
matching works"** — opportunity scoring (Fit, Timing, Recommendation) stays human-entered.
The software's job right now is to reliably store, organize and surface that judgment across
a team, not to guess it. When you're ready to test automated scoring, the `scoring_weights`
field on each Organization is already there waiting for a real algorithm.

## Running it locally

You need Python 3.10+.

```bash
cd bidradar/backend
pip install -r requirements.txt
python seed.py          # creates the database and loads demo data (safe to re-run)
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser.

### Demo logins
| Email | Password | Tenant | Role |
|---|---|---|---|
| dylan@htps.co.za | bidradar2026 | HTPS | admin |
| sales@htps.co.za | bidradar2026 | HTPS | sales |
| admin@rtsafrica.co.za | bidradar2026 | RTS Africa | admin |

Log in as `dylan@htps.co.za` and `admin@rtsafrica.co.za` in two different browser
windows (or one normal + one incognito) to see that each tenant only sees its own data.

## What was actually tested before handing this to you

- Login issues a real JWT, `/api/auth/me` round-trips correctly
- Creating an opportunity auto-creates its pipeline record at "New Signal"
- Updating pipeline stage/value/probability/due date persists and reflects in dashboard totals
- Logging an activity updates the pipeline's "next action" and last-activity summary
- **Cross-tenant isolation**: confirmed RTS Africa's token gets a 404 when trying to fetch
  an HTPS opportunity by ID — tenants are properly walled off
- All 20 real opportunities load with their original fit scores, recommendations, and reasoning

# BidRadar — Working Application (V2.0 — Full Data Migration)

This is the real, database-backed BidRadar app — now carrying the **full dataset** built
up across the whole project: 551 HTPS accounts across 10 countries, 47 RTS Africa accounts,
Project Radar entries with live commercial-readiness scoring, and every validated opportunity
with its pipeline and activity history. This was migrated 1:1 from the in-chat artifact's
final computed state (via a JSON dump), not retyped by hand, so nothing was lost or
mistyped in the move from demo to real app.

## What's genuinely new in this version

- **Country filtering and grouping** on Account Intelligence (South Africa, Ghana, Botswana,
  Namibia, Zambia, Zimbabwe, Mozambique, Tanzania, DRC, Kenya, Egypt, Morocco)
- **Real contacts, EPMCs, and operators** shown per account where sourced
- **Delete account** button — for when a project is lost or you're not pursuing it
- **Project Radar** with a live lifecycle stepper, computed commercial readiness, signal
  logging, automatic alerts (including a stronger alert when readiness crosses into a new
  action bucket), and a watch/unwatch toggle
- All of this tested end-to-end through the **actual served frontend**, not just the API —
  real login, real clicks, real DOM — not a demo path that happens to work in isolation

## Running it locally

```bash
cd bidradar/backend
pip install -r requirements.txt
python seed.py          # wipes and rebuilds the database from the bundled data dumps
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000**.

### Demo logins
| Email | Password | Tenant |
|---|---|---|
| dylan@htps.co.za | bidradar2026 | HTPS (551 accounts) |
| sales@htps.co.za | bidradar2026 | HTPS (sales role) |
| admin@rtsafrica.co.za | bidradar2026 | RTS Africa (47 accounts) |

## What was actually tested before handing this to you

- Full login → dashboard → every nav page, through the real served HTML/JS, not just curl
- Account Intelligence: country filter (verified DRC returns exactly 57), recommendation
  filter, delete (verified count decrements and stays gone), contacts/EPMC display
- Project Radar: readiness computed live from signals (verified 59% → 70% after logging a
  new high-impact procurement signal), alert feed updates, stage stepper, watch toggle
- Tenant isolation: RTS Africa's token gets a 404 trying to fetch an HTPS account by ID
- Data completeness: HTPS 551 accounts / 2 projects / 12 opportunities, RTS 47 / 2 / 8 —
  matches the artifact's final state exactly

## Honest limitations - know these before the stress-test week

- **Still not deployed anywhere.** This runs on your machine. Deploying it (Railway/Render,
  ~10 minutes, steps below) is the only way to use it from your phone or away from this
  laptop, and is a hard requirement before this can be "independent and live" in any real
  sense.
- **The Accounts page loads all accounts at once** (~570KB of HTML for 551 records). It
  works, but it's not paginated — if it feels sluggish on a slower device, that's why, and
  pagination is the fix, not yet built.
- **No billing.** `subscription_tier`/`subscription_status` exist but nothing charges a card.
- **No password reset / email sending.**
- **Company #3 onboarding flow exists and was tested** (`POST /api/onboarding/signup`,
  or the "Set up BidRadar for your business" link on login) but a brand-new signup starts
  completely empty — none of HTPS's or RTS's data. That's correct and intentional, not a bug.

## Deploying so it's actually live for the week

```bash
# from the bidradar/ folder, with the Railway CLI installed
railway init
railway up
railway add           # choose PostgreSQL
railway variables set BIDRADAR_SECRET_KEY=$(openssl rand -hex 32)
```
Render works the same way via its dashboard (see backend/database.py — it already reads
`DATABASE_URL` from the environment and switches to Postgres automatically when it's set).

## What "independent subscription business" still needs after this week

1. Deployment (above) — the one thing I genuinely cannot do for you
2. Stripe billing wired to the tier fields that already exist
3. Pagination on Account Intelligence once you're past demo scale
4. A second real paying tenant to prove multi-tenant billing actually works end to end

## Architecture (matches the model from your planning conversation)

```
Organization (tenant: HTPS, RTS Africa, #3, #4...)
  └── Account (buyer: Ivanhoe Mines, Eskom Kriel...)
        └── Project (Platreef Phase 2 Expansion...)
              └── Signal (CAPEX approved, EPCM appointed...)
        └── Opportunity (RFQ / BOQ / Tender / Project / Signal / Account Signal)
              └── PipelineRecord (stage, owner, value, probability, next action)
              └── ActivityLog (what actually happened, and when)
```

This is the exact chain from your notes: **Company → Project → Signal → Stage →
Opportunity → Contact → Action → Outcome.** "Contact" isn't its own table yet — it's
currently a field inside pipeline actions — worth splitting out once you're tracking
multiple stakeholders per account.

## Suggested next build order

1. Deploy as-is to Railway/Render so Dylan can use it from his phone, not just your laptop
2. Add Stripe billing against the Starter/Professional/Intelligence tiers from your notes
3. Build the "My Day" action-engine rules (opportunity discovered → review task,
   qualified → contact task, no response → suggested follow-up) — the data model already
   supports this, it just needs the rule engine
4. Bring on Company #3 as a second real paying tenant to prove multi-tenant billing works
