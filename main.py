import re
from datetime import date, datetime
from typing import Optional, List

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
import os

from database import engine, get_db
import models
import schemas
from auth import (
    hash_password, verify_password, create_access_token, get_current_user
)

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="BidRadar API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local testing only - restrict this before any real deployment
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STAGE_PROBABILITY = {
    "New Signal": 10, "Qualified": 25, "Pursuing": 45,
    "Opportunity / RFQ": 65, "Won": 100, "Lost": 0,
}

# Same methodology as the Project Radar feature in the artifact version: procurement
# signals count most because they're closest to real spend. Computed at request time,
# never stored stale.
LAYER_WEIGHTS = {"strategic": 15, "financial": 20, "development": 20, "procurement": 25, "commercial": 20}
IMPACT_MULT = {"low": 0.5, "medium": 0.75, "high": 1.0}


def compute_readiness(signals) -> int:
    score = 0.0
    for layer, weight in LAYER_WEIGHTS.items():
        in_layer = [s for s in signals if s.layer == layer]
        if not in_layer:
            continue
        best_mult = max(IMPACT_MULT.get(s.impact, 0.5) for s in in_layer)
        score += weight * best_mult
    return round(min(100, score))


def scoped(db: Session, model, user: models.User):
    """Helper: always filter by the current user's org so tenants can't see each other's data."""
    return db.query(model).filter(model.org_id == user.org_id)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "company"


# ---------------------------------------------------------------- ONBOARDING
# This is how you add a new paying company (HTPS, RTS Africa, #3, #4...) without
# touching any code or running seed.py by hand. Point a signup page at this,
# or call it directly - either way a brand-new tenant is fully isolated from
# every other tenant from the moment it's created.
@app.post("/api/onboarding/signup", response_model=schemas.OnboardingResponse)
def onboard_company(payload: schemas.OnboardingRequest, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.email == payload.admin_email).first():
        raise HTTPException(400, "That email is already registered.")

    base_slug = slugify(payload.company_name)
    slug = base_slug
    n = 1
    while db.query(models.Organization).filter(models.Organization.slug == slug).first():
        n += 1
        slug = f"{base_slug}-{n}"

    org = models.Organization(
        name=payload.company_name, slug=slug, subscription_tier=payload.subscription_tier,
        subscription_status="trial", core_offering=payload.core_offering,
        target_customers=payload.target_customers, geography=payload.geography,
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    admin = models.User(
        org_id=org.id, name=payload.admin_name, email=payload.admin_email,
        hashed_password=hash_password(payload.admin_password), role="admin",
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_access_token({"sub": str(admin.id)})
    return {"org_id": org.id, "org_name": org.name, "org_slug": org.slug,
            "access_token": token, "token_type": "bearer"}


# ---------------------------------------------------------------- AUTH
@app.post("/api/auth/login", response_model=schemas.Token)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    token = create_access_token({"sub": str(user.id)})
    return {"access_token": token, "token_type": "bearer"}


@app.get("/api/auth/me", response_model=schemas.UserOut)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user


# ---------------------------------------------------------------- ORG / COMPANY DNA
@app.get("/api/org", response_model=schemas.OrgOut)
def get_org(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    org = db.query(models.Organization).get(current_user.org_id)
    return org


@app.patch("/api/org", response_model=schemas.OrgOut)
def update_org(payload: schemas.OrgDNAUpdate, db: Session = Depends(get_db),
                current_user: models.User = Depends(get_current_user)):
    org = db.query(models.Organization).get(current_user.org_id)
    for field, value in payload.dict(exclude_unset=True).items():
        setattr(org, field, value)
    db.commit()
    db.refresh(org)
    return org


# ---------------------------------------------------------------- ACCOUNTS
@app.get("/api/accounts", response_model=List[schemas.AccountOut])
def list_accounts(country: Optional[str] = None, recommendation: Optional[str] = None,
                   db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    q = scoped(db, models.Account, current_user)
    if country:
        q = q.filter(models.Account.country == country)
    if recommendation:
        q = q.filter(models.Account.recommendation == recommendation)
    return q.order_by(models.Account.fit_score.desc().nullslast(), models.Account.name).all()


@app.post("/api/accounts", response_model=schemas.AccountOut)
def create_account(payload: schemas.AccountCreate, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    data = payload.dict()
    data["contacts"] = [c for c in data.get("contacts", [])]
    account = models.Account(org_id=current_user.org_id, **data)
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@app.get("/api/accounts/{account_id}", response_model=schemas.AccountOut)
def get_account(account_id: int, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    account = scoped(db, models.Account, current_user).filter(models.Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "Account not found")
    return account


@app.patch("/api/accounts/{account_id}", response_model=schemas.AccountOut)
def update_account(account_id: int, payload: schemas.AccountUpdate, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    account = scoped(db, models.Account, current_user).filter(models.Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "Account not found")
    data = payload.dict(exclude_unset=True)
    if "contacts" in data and data["contacts"] is not None:
        data["contacts"] = [c for c in data["contacts"]]
    for field, value in data.items():
        setattr(account, field, value)
    db.commit()
    db.refresh(account)
    return account


@app.delete("/api/accounts/{account_id}", status_code=204)
def delete_account(account_id: int, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    """Removes an account - e.g. when a project is lost or you've decided not to pursue it.
    Opportunities and pipeline records already logged elsewhere are untouched."""
    account = scoped(db, models.Account, current_user).filter(models.Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "Account not found")
    db.delete(account)
    db.commit()
    return None


# ---------------------------------------------------------------- PROJECTS
def project_out(p: models.Project) -> dict:
    item = schemas.ProjectOut.from_orm(p).dict()
    item["commercial_readiness"] = compute_readiness(p.signals)
    return item


@app.get("/api/projects", response_model=List[schemas.ProjectOut])
def list_projects(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    projects = scoped(db, models.Project, current_user).all()
    return [project_out(p) for p in projects]


@app.post("/api/projects", response_model=schemas.ProjectOut)
def create_project(payload: schemas.ProjectCreate, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    data = payload.dict()
    if data.get("account_id"):
        account = scoped(db, models.Account, current_user).filter(models.Account.id == data["account_id"]).first()
        if not account:
            raise HTTPException(404, "Account not found")
        if not data.get("account_name"):
            data["account_name"] = account.name
    project = models.Project(org_id=current_user.org_id, alerts=[{
        "ts": datetime.utcnow().isoformat(), "message": "Project added to Radar."
    }], **data)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project_out(project)


@app.patch("/api/projects/{project_id}", response_model=schemas.ProjectOut)
def update_project(project_id: int, payload: schemas.ProjectUpdate, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    project = scoped(db, models.Project, current_user).filter(models.Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    data = payload.dict(exclude_unset=True)
    if "stage" in data and data["stage"] != project.stage:
        alerts = list(project.alerts or [])
        alerts.append({"ts": datetime.utcnow().isoformat(),
                        "message": f"Stage moved: {project.stage} → {data['stage']}."})
        project.alerts = alerts
    for field, value in data.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project_out(project)


# ---------------------------------------------------------------- SIGNALS
@app.get("/api/projects/{project_id}/signals", response_model=List[schemas.SignalOut])
def list_signals(project_id: int, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    project = scoped(db, models.Project, current_user).filter(models.Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    return project.signals


@app.post("/api/projects/{project_id}/signals", response_model=schemas.ProjectOut)
def add_signal(project_id: int, payload: schemas.SignalCreateSimple, db: Session = Depends(get_db),
               current_user: models.User = Depends(get_current_user)):
    """Logs a new signal against a project and raises an alert - including a stronger
    alert specifically when the resulting readiness crosses into a new action bucket."""
    project = scoped(db, models.Project, current_user).filter(models.Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")

    def bucket(score):
        if score >= 80: return "BUILD RELATIONSHIP NOW"
        if score >= 50: return "MONITOR CLOSELY"
        if score >= 20: return "WATCH"
        return "EARLY"

    before = bucket(compute_readiness(project.signals))
    signal = models.Signal(project_id=project.id, layer=payload.layer,
                            description=payload.description, impact=payload.impact,
                            detected_date=date.today())
    db.add(signal)
    db.commit()
    db.refresh(project)
    after = bucket(compute_readiness(project.signals))

    alerts = list(project.alerts or [])
    alerts.append({"ts": datetime.utcnow().isoformat(),
                    "message": f"New signal ({payload.layer}): {payload.description}"})
    if before != after:
        alerts.append({"ts": datetime.utcnow().isoformat(),
                        "message": f"🚨 Commercial readiness moved into {after} territory."})
    project.alerts = alerts
    db.commit()
    db.refresh(project)
    return project_out(project)


@app.post("/api/signals", response_model=schemas.SignalOut)
def create_signal(payload: schemas.SignalCreate, db: Session = Depends(get_db),
                   current_user: models.User = Depends(get_current_user)):
    project = scoped(db, models.Project, current_user).filter(models.Project.id == payload.project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    signal = models.Signal(**payload.dict())
    db.add(signal)
    db.commit()
    db.refresh(signal)
    return signal


# ---------------------------------------------------------------- OPPORTUNITIES
@app.get("/api/opportunities", response_model=List[schemas.OpportunityWithPipeline])
def list_opportunities(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    opps = scoped(db, models.Opportunity, current_user).order_by(models.Opportunity.id).all()
    out = []
    for o in opps:
        item = schemas.OpportunityOut.from_orm(o).dict()
        item["pipeline"] = schemas.PipelineOut.from_orm(o.pipeline).dict() if o.pipeline else None
        out.append(item)
    return out


@app.post("/api/opportunities", response_model=schemas.OpportunityWithPipeline)
def create_opportunity(payload: schemas.OpportunityCreate, db: Session = Depends(get_db),
                        current_user: models.User = Depends(get_current_user)):
    opp = models.Opportunity(org_id=current_user.org_id, created_by_id=current_user.id, **payload.dict())
    db.add(opp)
    db.commit()
    db.refresh(opp)

    # Every new opportunity automatically gets a pipeline record, starting at New Signal
    pipeline = models.PipelineRecord(
        opportunity_id=opp.id,
        stage="New Signal",
        owner_id=current_user.id,
        value=0,
        probability=STAGE_PROBABILITY["New Signal"],
        action_text="Review and qualify this opportunity.",
    )
    db.add(pipeline)
    db.commit()
    db.refresh(opp)

    item = schemas.OpportunityOut.from_orm(opp).dict()
    item["pipeline"] = schemas.PipelineOut.from_orm(pipeline).dict()
    return item


@app.get("/api/opportunities/{opp_id}", response_model=schemas.OpportunityWithPipeline)
def get_opportunity(opp_id: int, db: Session = Depends(get_db),
                     current_user: models.User = Depends(get_current_user)):
    opp = scoped(db, models.Opportunity, current_user).filter(models.Opportunity.id == opp_id).first()
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    item = schemas.OpportunityOut.from_orm(opp).dict()
    item["pipeline"] = schemas.PipelineOut.from_orm(opp.pipeline).dict() if opp.pipeline else None
    return item


@app.patch("/api/opportunities/{opp_id}", response_model=schemas.OpportunityWithPipeline)
def update_opportunity(opp_id: int, payload: schemas.OpportunityUpdate, db: Session = Depends(get_db),
                        current_user: models.User = Depends(get_current_user)):
    opp = scoped(db, models.Opportunity, current_user).filter(models.Opportunity.id == opp_id).first()
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    for field, value in payload.dict(exclude_unset=True).items():
        setattr(opp, field, value)
    db.commit()
    db.refresh(opp)
    item = schemas.OpportunityOut.from_orm(opp).dict()
    item["pipeline"] = schemas.PipelineOut.from_orm(opp.pipeline).dict() if opp.pipeline else None
    return item


# ---------------------------------------------------------------- PIPELINE
@app.patch("/api/opportunities/{opp_id}/pipeline", response_model=schemas.PipelineOut)
def update_pipeline(opp_id: int, payload: schemas.PipelineUpdate, db: Session = Depends(get_db),
                     current_user: models.User = Depends(get_current_user)):
    opp = scoped(db, models.Opportunity, current_user).filter(models.Opportunity.id == opp_id).first()
    if not opp or not opp.pipeline:
        raise HTTPException(404, "Pipeline record not found")
    record = opp.pipeline
    data = payload.dict(exclude_unset=True)
    for field, value in data.items():
        setattr(record, field, value)
    if "stage" in data and "probability" not in data:
        record.probability = STAGE_PROBABILITY.get(data["stage"], record.probability)
    record.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(record)
    return record


# ---------------------------------------------------------------- ACTIVITY LOG
@app.post("/api/opportunities/{opp_id}/activity", response_model=schemas.ActivityOut)
def log_activity(opp_id: int, payload: schemas.ActivityCreate, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    opp = scoped(db, models.Opportunity, current_user).filter(models.Opportunity.id == opp_id).first()
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    log = models.ActivityLog(opportunity_id=opp_id, user_id=current_user.id, **payload.dict())
    db.add(log)

    if opp.pipeline:
        opp.pipeline.last_activity_summary = payload.result_text
        if payload.next_action:
            opp.pipeline.action_text = payload.next_action
        if payload.next_due_date:
            opp.pipeline.due_date = payload.next_due_date
        opp.pipeline.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(log)
    return log


@app.get("/api/opportunities/{opp_id}/activity", response_model=List[schemas.ActivityOut])
def get_activity(opp_id: int, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    opp = scoped(db, models.Opportunity, current_user).filter(models.Opportunity.id == opp_id).first()
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    return opp.activity_logs


# ---------------------------------------------------------------- DASHBOARD / "MY DAY"
@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    opps = scoped(db, models.Opportunity, current_user).all()
    today = date.today()

    def days_away(d):
        if not d:
            return 999
        return (d - today).days

    active = [o for o in opps if o.pipeline and o.pipeline.stage not in ("Won", "Lost")]
    potential = sum(o.pipeline.value or 0 for o in active)
    qualified = sum(o.pipeline.value or 0 for o in active if o.pipeline.stage in
                     ("Qualified", "Pursuing", "Opportunity / RFQ"))
    pursuing = sum(o.pipeline.value or 0 for o in active if o.pipeline.stage in
                    ("Pursuing", "Opportunity / RFQ"))
    weighted = sum((o.pipeline.value or 0) * (o.pipeline.probability or 0) / 100 for o in active)
    overdue = [o for o in active if days_away(o.pipeline.due_date) < 0]
    due_soon = sorted(
        [o for o in active if days_away(o.pipeline.due_date) <= 2],
        key=lambda o: days_away(o.pipeline.due_date)
    )
    high_fit = [o for o in opps if o.fit_score >= 80 and o.recommendation == "Pursue"]

    def action_row(o):
        d = days_away(o.pipeline.due_date)
        return {
            "opportunity_id": o.id, "title": o.title, "buyer": o.buyer,
            "type": o.type, "value": o.pipeline.value, "action": o.pipeline.action_text,
            "days_away": d,
            "urgency": "overdue" if d < 0 else "due_today" if d == 0 else "up_next",
            "owner_id": o.pipeline.owner_id,
        }

    return {
        "counts": {
            "high_fit_opportunities": len(high_fit),
            "tracked_accounts": scoped(db, models.Account, current_user).count(),
            "overdue_actions": len(overdue),
        },
        "pipeline_summary": {
            "potential": potential, "qualified": qualified,
            "pursuing": pursuing, "weighted_forecast": weighted,
        },
        "today_actions": [action_row(o) for o in due_soon[:10]],
        "high_fit_opportunities": [
            {"id": o.id, "title": o.title, "buyer": o.buyer, "fit_score": o.fit_score}
            for o in sorted(high_fit, key=lambda x: -x.fit_score)[:5]
        ],
    }


# ---------------------------------------------------------------- USERS (for owner dropdowns)
@app.get("/api/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.User).filter(models.User.org_id == current_user.org_id).all()


# ---------------------------------------------------------------- STATIC FRONTEND
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
