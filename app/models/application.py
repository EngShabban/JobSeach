from __future__ import annotations

import enum
from typing import Any
from uuid import UUID

from sqlalchemy import Enum, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampedModel


class ApplicationStatus(str, enum.Enum):
    pending_approval = "pending_approval"
    approved = "approved"
    rejected = "rejected"
    submitted = "submitted"
    failed = "failed"


class Application(TimestampedModel):
    __tablename__ = "applications"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[UUID] = mapped_column(ForeignKey("resumes.id", ondelete="RESTRICT"), index=True)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"), index=True)
    cover_letter_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("cover_letters.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, name="application_status"),
        default=ApplicationStatus.pending_approval,
        nullable=False,
        index=True,
    )
    tailored_resume_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    compliance_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    submission_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    user = relationship("User", back_populates="applications")
    resume = relationship("Resume", back_populates="applications")
    job = relationship("Job", back_populates="applications")
    cover_letter = relationship("CoverLetter", back_populates="application")
    logs = relationship("ApplicationLog", back_populates="application", cascade="all, delete-orphan")
