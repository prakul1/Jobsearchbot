import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


class ApplyType(str, enum.Enum):
    ats_api = "ats_api"
    form = "form"
    email = "email"


class JobStatus(str, enum.Enum):
    discovered = "discovered"
    scored = "scored"
    drafted = "drafted"
    pending_review = "pending_review"
    approved = "approved"
    rejected = "rejected"
    applied = "applied"
    needs_manual_review = "needs_manual_review"
    needs_manual_application = "needs_manual_application"
    scam_flagged = "scam_flagged"


class DecisionAction(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    edited = "edited"


class ApplicationMethod(str, enum.Enum):
    email = "email"
    form = "form"


class ApplicationOutcome(str, enum.Enum):
    no_response = "no_response"
    reply = "reply"
    rejected = "rejected"
    interview = "interview"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    apply_url: Mapped[str] = mapped_column(Text, nullable=True)
    apply_type: Mapped[ApplyType] = mapped_column(Enum(ApplyType), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=True)
    posted_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), nullable=False, default=JobStatus.discovered
    )

    decisions: Mapped[list["Decision"]] = relationship(back_populates="job")
    applications: Mapped[list["Application"]] = relationship(back_populates="job")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=True)
    score_breakdown: Mapped[dict] = mapped_column(JSON, nullable=True)
    scam_risk_flag: Mapped[bool] = mapped_column(default=False, nullable=False)
    draft_text: Mapped[str] = mapped_column(Text, nullable=True)
    action: Mapped[DecisionAction] = mapped_column(
        Enum(DecisionAction), nullable=False, default=DecisionAction.pending
    )
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)

    job: Mapped["Job"] = relationship(back_populates="decisions")
    applications: Mapped[list["Application"]] = relationship(back_populates="decision")


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decisions.id"), nullable=False)
    method: Mapped[ApplicationMethod] = mapped_column(Enum(ApplicationMethod), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[ApplicationOutcome] = mapped_column(
        Enum(ApplicationOutcome), nullable=False, default=ApplicationOutcome.no_response
    )
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    job: Mapped["Job"] = relationship(back_populates="applications")
    decision: Mapped["Decision"] = relationship(back_populates="applications")
