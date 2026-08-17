"""
Seeds the database with the FULL dataset built up over the BidRadar project:
  - Two real tenants: HTPS and RTS Africa
  - Demo login users for each
  - Every account, project (with signals), and opportunity (with pipeline + activity)
    that exists in the in-chat artifact version - dumped to dump_htps.json / dump_rts.json
    via a Node script that ran the artifact's actual seeding/scoring logic, so this is a
    1:1 data migration, not a manual re-transcription that could introduce errors.

Run with:  python seed.py
Safe to re-run - it wipes and rebuilds the dev database.
"""
import os
import json
from datetime import date, datetime

from database import engine, SessionLocal, DB_PATH
import models
from auth import hash_password

HERE = os.path.dirname(os.path.abspath(__file__))

# Wipe any existing dev database so seeding is repeatable
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

models.Base.metadata.create_all(bind=engine)
db = SessionLocal()

# ---------------------------------------------------------------- ORGS
htps = models.Organization(
    name="HTPS", slug="htps", subscription_tier="Professional", subscription_status="trial",
    core_offering="HDPE-lined carbon steel pipelines, lined bends/fittings, slurry pipelines, rehabilitation.",
    target_customers="Mines, EPCMs, design houses.",
    geography="International — active across South Africa, Botswana, Namibia, Zambia, Zimbabwe, "
              "Mozambique, Tanzania, DRC, Kenya and Ghana, with South Africa as the home base.",
    commercial_typical="R5,000,000", commercial_minimum="R100,000",
    commercial_routes="Direct, EPCM, Subcontract, Vendor list.",
    exclusions="Stainless steel; unlined steel.",
)
rts = models.Organization(
    name="RTS Africa", slug="rts-africa", subscription_tier="Professional", subscription_status="trial",
    core_offering="Spin/process filtration, boiler tube leak detection, dust extraction.",
    target_customers="Government, mines, e-houses, power stations.",
    geography="South Africa.",
    commercial_typical="R500,000", commercial_minimum="R100,000",
    commercial_routes="Direct, Specialist package, EPCM.",
    exclusions="Steel pipelines; power-station construction/refurbishment.",
)
db.add_all([htps, rts])
db.commit()

# ---------------------------------------------------------------- USERS
dylan = models.User(org_id=htps.id, name="Dylan", email="dylan@htps.co.za",
                     hashed_password=hash_password("bidradar2026"), role="admin")
htps_sales = models.User(org_id=htps.id, name="Sales Team", email="sales@htps.co.za",
                          hashed_password=hash_password("bidradar2026"), role="sales")
rts_admin = models.User(org_id=rts.id, name="RTS Admin", email="admin@rtsafrica.co.za",
                         hashed_password=hash_password("bidradar2026"), role="admin")
db.add_all([dylan, htps_sales, rts_admin])
db.commit()

USER_LOOKUP = {"Dylan": dylan, "Sales Team": htps_sales, "RTS Admin": rts_admin}
STAGE_PROB = {"New Signal": 10, "Qualified": 25, "Pursuing": 45,
              "Opportunity / RFQ": 65, "Won": 100, "Lost": 0}


def parse_date(s):
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None


def load_org_data(org, dump_path, default_owner_name):
    with open(dump_path) as f:
        dump = json.load(f)

    # -------- DNA --------
    dna = dump["dna"]
    org.core_offering = dna.get("core_offering", org.core_offering)
    org.target_customers = dna.get("target_customers", org.target_customers)
    org.geography = dna.get("geography", org.geography)
    org.commercial_typical = dna.get("commercial_typical", org.commercial_typical)
    org.commercial_minimum = dna.get("commercial_minimum", org.commercial_minimum)
    org.commercial_routes = dna.get("commercial_routes", org.commercial_routes)
    org.exclusions = dna.get("exclusions", org.exclusions)
    db.commit()

    # -------- ACCOUNTS --------
    account_by_name = {}
    for a in dump["accounts"]:
        acc = models.Account(
            org_id=org.id, name=a["name"], industry=a.get("industry", ""),
            geography=a.get("geography", ""), country=a.get("country", "South Africa"),
            relationship_status=a.get("relationship_status", "None"), notes=a.get("notes", ""),
            fit_score=a.get("fit_score"), recommendation=a.get("recommendation", ""),
            operator=a.get("operator", ""), epmc=a.get("epmc", ""),
            contacts=a.get("contacts", []), source=a.get("source", ""),
        )
        db.add(acc)
        account_by_name[a["name"]] = acc
    db.commit()

    # -------- PROJECTS + SIGNALS --------
    for p in dump["projects"]:
        linked_account = account_by_name.get(p.get("account_name"))
        project = models.Project(
            org_id=org.id, account_id=linked_account.id if linked_account else None,
            account_name=p.get("account_name", ""), name=p["name"],
            estimated_value=p.get("estimated_value", ""), stage=p.get("stage", "CAPEX Approved"),
            watched=p.get("watched", True), description=p.get("description", ""),
            alerts=[{"ts": datetime.utcfromtimestamp(a["ts"] / 1000).isoformat() if isinstance(a.get("ts"), (int, float)) else str(a.get("ts", "")),
                     "message": a["message"]} for a in p.get("alerts", [])],
        )
        db.add(project)
        db.commit()
        for s in p.get("signals", []):
            db.add(models.Signal(
                project_id=project.id, layer=s.get("layer", "strategic"),
                description=s["description"], impact=s.get("impact", "medium"),
                detected_date=datetime.utcfromtimestamp(s["ts"] / 1000).date() if isinstance(s.get("ts"), (int, float)) else date.today(),
            ))
        db.commit()

    # -------- OPPORTUNITIES + PIPELINE + ACTIVITY --------
    for o in dump["opportunities"]:
        linked_account = account_by_name.get(o.get("buyer"))
        opp = models.Opportunity(
            org_id=org.id, account_id=linked_account.id if linked_account else None,
            type=o["type"], title=o["title"], buyer=o.get("buyer", ""),
            location=o.get("location", ""), value_estimate=o.get("value_estimate", ""),
            fit_score=o.get("fit_score", 50), urgency_score=o.get("urgency_score", 50),
            recommendation=o.get("recommendation", "Investigate"),
            commercial_route=o.get("commercial_route", ""), timing=o.get("timing", ""),
            why_it_matters=o.get("why_it_matters", ""), the_gap=o.get("the_gap", ""),
            next_step=o.get("next_step", ""), source=o.get("source", ""),
            created_by_id=dylan.id if org.id == htps.id else rts_admin.id,
        )
        db.add(opp)
        db.commit()

        pipe = o.get("pipeline") or {}
        owner = USER_LOOKUP.get(pipe.get("owner"), dylan if org.id == htps.id else rts_admin)
        record = models.PipelineRecord(
            opportunity_id=opp.id, stage=pipe.get("stage", "New Signal"), owner_id=owner.id,
            value=pipe.get("value", 0) or 0, probability=pipe.get("probability", STAGE_PROB.get(pipe.get("stage", "New Signal"), 10)),
            due_date=parse_date(pipe.get("due_date")), action_text=pipe.get("action_text", "Review opportunity."),
            last_activity_summary=pipe.get("last_activity_summary", ""),
        )
        db.add(record)
        db.commit()

        for act in o.get("activity", []):
            db.add(models.ActivityLog(
                opportunity_id=opp.id, user_id=owner.id, result_text=act.get("result_text", ""),
                next_action=act.get("next_action", ""), next_due_date=parse_date(act.get("next_due_date")),
            ))
        db.commit()

    return len(dump["accounts"]), len(dump["projects"]), len(dump["opportunities"])


htps_counts = load_org_data(htps, os.path.join(HERE, "dump_htps.json"), "Dylan")
rts_counts = load_org_data(rts, os.path.join(HERE, "dump_rts.json"), "RTS Admin")

print("Seed complete.")
print(f"  HTPS: {htps_counts[0]} accounts, {htps_counts[1]} projects, {htps_counts[2]} opportunities")
print(f"  RTS Africa: {rts_counts[0]} accounts, {rts_counts[1]} projects, {rts_counts[2]} opportunities")
print()
print("  Logins:")
print("  dylan@htps.co.za / bidradar2026 (HTPS admin)")
print("  sales@htps.co.za / bidradar2026 (HTPS sales)")
print("  admin@rtsafrica.co.za / bidradar2026 (RTS Africa admin)")
db.close()
