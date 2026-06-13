from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.common import TimestampedResponse


class JobCollectionSource(BaseModel):
    name: str
    url: HttpUrl
    company: str | None = None


class JobCollectionRequest(BaseModel):
    sources: list[JobCollectionSource]
    job_title: str | None = None
    keywords: list[str] = Field(default_factory=list)
    location: str | None = None
    remote_preference: str | None = Field(
        default=None, description="remote, hybrid, onsite, or no_preference"
    )


class JobRequirementData(BaseModel):
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    tools_technologies: list[str] = Field(default_factory=list)
    experience_level: str | None = None
    education_requirement: str | None = None
    certifications: list[str] = Field(default_factory=list)
    source_model: str = "deterministic"


class JobResponse(TimestampedResponse):
    company: str
    title: str
    description: str
    url: str
    location: str | None = None
    external_id: str | None = None
    date_found: datetime


class JobRequirementResponse(TimestampedResponse):
    job_id: UUID
    required_skills: list[str]
    preferred_skills: list[str]
    tools_technologies: list[str]
    experience_level: str | None = None
    education_requirement: str | None = None
    certifications: list[str]
    source_model: str


class JobScoreResponse(TimestampedResponse):
    job_id: UUID
    resume_id: UUID
    score: float
    skill_match_percentage: float
    experience_match: float
    location_fit: float
    seniority_match: float
    details: dict[str, Any]
