from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr


# ---------- Onboarding (adding a new tenant company) ----------
class OnboardingRequest(BaseModel):
    company_name: str
    admin_name: str
    admin_email: EmailStr
    admin_password: str
    core_offering: str = ""
    target_customers: str = ""
    geography: str = ""
    subscription_tier: str = "Starter"


class OnboardingResponse(BaseModel):
    org_id: int
    org_name: str
    org_slug: str
    access_token: str
    token_type: str = "bearer"


# ---------- Auth ----------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    org_id: int

    class Config:
        from_attributes = True


# ---------- Organization / Company DNA ----------
class OrgDNAUpdate(BaseModel):
    core_offering: Optional[str] = None
    target_customers: Optional[str] = None
    geography: Optional[str] = None
    commercial_typical: Optional[str] = None
    commercial_minimum: Optional[str] = None
    commercial_routes: Optional[str] = None
    exclusions: Optional[str] = None
    scoring_weights: Optional[dict] = None


class OrgOut(BaseModel):
    id: int
    name: str
    slug: str
    subscription_tier: str
    subscription_status: str
    core_offering: str
    target_customers: str
    geography: str
    commercial_typical: str
    commercial_minimum: str
    commercial_routes: str
    exclusions: str
    scoring_weights: dict

    class Config:
        from_attributes = True


# ---------- Account ----------
class ContactIn(BaseModel):
    name: str
    role: str = ""
    email: Optional[str] = None


class AccountCreate(BaseModel):
    name: str
    industry: str = ""
    geography: str = ""
    country: str = "South Africa"
    relationship_status: str = "None"
    notes: str = ""
    fit_score: Optional[int] = None
    recommendation: str = ""
    operator: str = ""
    epmc: str = ""
    contacts: List[ContactIn] = []
    source: str = ""


class AccountUpdate(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    geography: Optional[str] = None
    country: Optional[str] = None
    relationship_status: Optional[str] = None
    notes: Optional[str] = None
    fit_score: Optional[int] = None
    recommendation: Optional[str] = None
    operator: Optional[str] = None
    epmc: Optional[str] = None
    contacts: Optional[List[ContactIn]] = None
    source: Optional[str] = None


class AccountOut(BaseModel):
    id: int
    name: str
    industry: str
    geography: str
    country: str
    relationship_status: str
    notes: str
    fit_score: Optional[int]
    recommendation: str
    operator: str
    epmc: str
    contacts: List[dict]
    source: str

    class Config:
        from_attributes = True


# ---------- Project ----------
class SignalCreateSimple(BaseModel):
    layer: str
    description: str
    impact: str = "medium"


class ProjectUpdate(BaseModel):
    stage: Optional[str] = None
    watched: Optional[bool] = None
    description: Optional[str] = None
    estimated_value: Optional[str] = None

class ProjectCreate(BaseModel):
    account_id: Optional[int] = None
    account_name: str = ""
    name: str
    estimated_value: str = ""
    stage: str = "CAPEX Approved"
    description: str = ""
    watched: bool = True


class ProjectOut(BaseModel):
    id: int
    account_id: Optional[int]
    account_name: str
    name: str
    estimated_value: str
    stage: str
    watched: bool
    description: str
    alerts: List[dict] = []
    commercial_readiness: int = 0  # computed from signals at request time, never stored stale

    class Config:
        from_attributes = True


# ---------- Signal ----------
class SignalCreate(BaseModel):
    project_id: int
    layer: str = "strategic"
    description: str
    detected_date: Optional[date] = None
    impact: str = "medium"


class SignalOut(BaseModel):
    id: int
    project_id: int
    layer: str
    description: str
    detected_date: Optional[date]
    impact: str

    class Config:
        from_attributes = True


# ---------- Opportunity ----------
class OpportunityCreate(BaseModel):
    type: str
    title: str
    buyer: str = ""
    location: str = ""
    value_estimate: str = ""
    fit_score: int = 50
    urgency_score: int = 50
    recommendation: str = "Investigate"
    commercial_route: str = "Direct"
    timing: str = ""
    why_it_matters: str = ""
    the_gap: str = ""
    next_step: str = ""
    source: str = ""
    account_id: Optional[int] = None
    project_id: Optional[int] = None


class OpportunityUpdate(BaseModel):
    type: Optional[str] = None
    title: Optional[str] = None
    buyer: Optional[str] = None
    location: Optional[str] = None
    value_estimate: Optional[str] = None
    fit_score: Optional[int] = None
    urgency_score: Optional[int] = None
    recommendation: Optional[str] = None
    commercial_route: Optional[str] = None
    timing: Optional[str] = None
    why_it_matters: Optional[str] = None
    the_gap: Optional[str] = None
    next_step: Optional[str] = None
    source: Optional[str] = None


class OpportunityOut(BaseModel):
    id: int
    org_id: int
    account_id: Optional[int]
    project_id: Optional[int]
    type: str
    title: str
    buyer: str
    location: str
    value_estimate: str
    fit_score: int
    urgency_score: int
    recommendation: str
    commercial_route: str
    timing: str
    why_it_matters: str
    the_gap: str
    next_step: str
    source: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---------- Pipeline ----------
class PipelineUpdate(BaseModel):
    stage: Optional[str] = None
    owner_id: Optional[int] = None
    value: Optional[float] = None
    probability: Optional[int] = None
    due_date: Optional[date] = None
    action_text: Optional[str] = None


class PipelineOut(BaseModel):
    id: int
    opportunity_id: int
    stage: str
    owner_id: Optional[int]
    value: float
    probability: int
    due_date: Optional[date]
    action_text: str
    last_activity_summary: str
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------- Activity log ----------
class ActivityCreate(BaseModel):
    result_text: str
    next_action: str = ""
    next_due_date: Optional[date] = None


class ActivityOut(BaseModel):
    id: int
    opportunity_id: int
    user_id: Optional[int]
    result_text: str
    next_action: str
    next_due_date: Optional[date]
    created_at: datetime

    class Config:
        from_attributes = True


# Composite response: opportunity + its pipeline record, for list views
class OpportunityWithPipeline(OpportunityOut):
    pipeline: Optional[PipelineOut] = None
