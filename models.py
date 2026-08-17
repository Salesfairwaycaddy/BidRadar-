"""
BidRadar data model.

Chain: Organization (tenant, e.g. HTPS) -> Account (buyer, e.g. Ivanhoe Mines)
       -> Project (e.g. Platreef Expansion) -> Signal (CAPEX approval, EPCM appointed...)
       -> Opportunity (RFQ/BOQ/Tender/Project/Signal) -> PipelineRecord (stage/owner/value/action)
       -> ActivityLog (what actually happened)

Each Organization is a paying tenant (HTPS, RTS Africa, Company #3...).
Users belong to exactly one Organization. All data is scoped by org_id so
tenants never see each other's opportunities.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Text, DateTime, Date, ForeignKey, JSON, Boolean
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class Organization(Base):
    """A paying customer of BidRadar (e.g. HTPS, RTS Africa). The tenant boundary."""
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    slug = Column(String, unique=True, nullable=False)
    subscription_tier = Column(String, default="Starter")  # Starter / Professional / Intelligence
    subscription_status = Column(String, default="trial")  # trial / active / cancelled

    # "Company DNA" - what BidRadar uses to judge fit for this org
    core_offering = Column(Text, default="")
    target_customers = Column(Text, default="")
    geography = Column(Text, default="")
    commercial_typical = Column(String, default="")
    commercial_minimum = Column(String, default="")
    commercial_routes = Column(Text, default="")
    exclusions = Column(Text, default="")
    scoring_weights = Column(JSON, default=lambda: {
        "product_fit": 30, "industry_buyer": 15, "geography": 10,
        "project_value": 10, "technical_fit": 10, "timing": 5,
        "commercial_route": 5, "relationship": 5
    })

    created_at = Column(DateTime, default=datetime.utcnow)

    users = relationship("User", back_populates="organization")
    accounts = relationship("Account", back_populates="organization")
    opportunities = relationship("Opportunity", back_populates="organization")


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="sales")  # sales / admin
    created_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization", back_populates="users")


class Account(Base):
    """A buyer company BidRadar is tracking (e.g. Ivanhoe Mines, Eskom Kriel)."""
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    name = Column(String, nullable=False)
    industry = Column(String, default="")
    geography = Column(String, default="")
    country = Column(String, default="South Africa")
    relationship_status = Column(String, default="None")  # None / Historical / Active / Existing relationship
    notes = Column(Text, default="")
    fit_score = Column(Integer, nullable=True)  # 0-100, human-assessed - null means not yet scored
    recommendation = Column(String, default="")  # Pursue / Investigate / Monitor / Ignore
    operator = Column(String, default="")  # parent company / owner, where known
    epmc = Column(String, default="")  # engineering/procurement/construction contractors, where known
    contacts = Column(JSON, default=list)  # [{name, role, email}]
    source = Column(Text, default="")  # provenance note - handbook page, general knowledge, manually added, etc.
    created_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization", back_populates="accounts")
    projects = relationship("Project", back_populates="account", cascade="all, delete-orphan")
    opportunities = relationship("Opportunity", back_populates="account")


class Project(Base):
    """A capital project at an account (e.g. Platreef Phase 2 Concentrator Expansion)."""
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    account_name = Column(String, default="")  # display name - set even when account_id can't be resolved
    name = Column(String, nullable=False)
    estimated_value = Column(String, default="")
    stage = Column(String, default="Announced")
    # CAPEX Approved / Project Announced / Feasibility / EPCM Appointed / Engineering /
    # Procurement Strategy / EOI-Prequalification / BOQ-MTO / RFQ / Tender / Award / Construction
    watched = Column(Boolean, default=True)
    description = Column(Text, default="")
    alerts = Column(JSON, default=list)  # [{ts, message}] - lightweight project-level alert feed
    created_at = Column(DateTime, default=datetime.utcnow)

    account = relationship("Account", back_populates="projects")
    signals = relationship("Signal", back_populates="project", cascade="all, delete-orphan")
    opportunities = relationship("Opportunity", back_populates="project")


class Signal(Base):
    """An early-stage commercial signal (CAPEX approval, EPCM appointment, etc.)."""
    __tablename__ = "signals"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    layer = Column(String, default="strategic")
    # strategic / financial / development / procurement / commercial
    description = Column(String, nullable=False)
    detected_date = Column(Date, default=datetime.utcnow)
    impact = Column(String, default="medium")  # low / medium / high

    project = relationship("Project", back_populates="signals")


class Opportunity(Base):
    """A concrete thing to evaluate: RFQ, BOQ/MTO, Tender, Project, Signal, Account Signal."""
    __tablename__ = "opportunities"
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)

    type = Column(String, nullable=False)  # RFQ / BOQ / MTO / Tender / Project / Signal / Account Signal
    title = Column(String, nullable=False)
    buyer = Column(String, default="")
    location = Column(String, default="")
    value_estimate = Column(String, default="")

    # Human-entered assessment (not auto-scored - matching isn't automated yet)
    fit_score = Column(Integer, default=50)      # 0-100
    urgency_score = Column(Integer, default=50)  # 0-100
    recommendation = Column(String, default="Investigate")  # Pursue/Investigate/Monitor/Ignore
    commercial_route = Column(String, default="Direct")
    timing = Column(String, default="")
    why_it_matters = Column(Text, default="")
    the_gap = Column(Text, default="")
    next_step = Column(Text, default="")
    source = Column(String, default="")

    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization", back_populates="opportunities")
    account = relationship("Account", back_populates="opportunities")
    project = relationship("Project", back_populates="opportunities")
    pipeline = relationship("PipelineRecord", back_populates="opportunity", uselist=False,
                             cascade="all, delete-orphan")
    activity_logs = relationship("ActivityLog", back_populates="opportunity",
                                  cascade="all, delete-orphan", order_by="desc(ActivityLog.created_at)")


class PipelineRecord(Base):
    """The sales-pipeline state for one opportunity: stage, owner, value, next action."""
    __tablename__ = "pipeline_records"
    id = Column(Integer, primary_key=True)
    opportunity_id = Column(Integer, ForeignKey("opportunities.id"), unique=True, nullable=False)

    stage = Column(String, default="New Signal")
    # New Signal / Qualified / Pursuing / Opportunity / RFQ / Won / Lost
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    value = Column(Float, default=0)
    probability = Column(Integer, default=10)  # 0-100
    due_date = Column(Date, nullable=True)
    action_text = Column(Text, default="Review opportunity.")
    last_activity_summary = Column(String, default="")
    updated_at = Column(DateTime, default=datetime.utcnow)

    opportunity = relationship("Opportunity", back_populates="pipeline")
    owner = relationship("User")


class ActivityLog(Base):
    """Timeline of what actually happened on an opportunity (calls, RFQs received, etc.)."""
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    opportunity_id = Column(Integer, ForeignKey("opportunities.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    result_text = Column(String, nullable=False)
    next_action = Column(String, default="")
    next_due_date = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    opportunity = relationship("Opportunity", back_populates="activity_logs")
    user = relationship("User")
