from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampedModel


class JobRequirement(TimestampedModel):
    __tablename__ = "job_requirements"

    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, index=True
    )
    required_skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    preferred_skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    tools_technologies: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    experience_level: Mapped[str | None] = mapped_column(nullable=True)
    education_requirement: Mapped[str | None] = mapped_column(nullable=True)
    certifications: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    source_model: Mapped[str] = mapped_column(default="deterministic", nullable=False)

    job = relationship("Job", back_populates="requirements")

