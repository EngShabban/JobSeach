from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import TimestampedResponse


class ExperienceItem(BaseModel):
    title: str | None = None
    company: str | None = None
    dates: str | None = None
    location: str | None = None
    description: list[str] = Field(default_factory=list)
    raw_text: str

    model_config = ConfigDict(extra="allow")


class EducationItem(BaseModel):
    degree: str | None = None
    institution: str | None = None
    dates: str | None = None
    raw_text: str

    model_config = ConfigDict(extra="allow")


class CertificationItem(BaseModel):
    name: str
    issuer: str | None = None
    date: str | None = None
    raw_text: str

    model_config = ConfigDict(extra="allow")


class ProjectItem(BaseModel):
    name: str | None = None
    description: list[str] = Field(default_factory=list)
    raw_text: str

    model_config = ConfigDict(extra="allow")


class ResumeJSON(BaseModel):
    professional_summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    raw_sections: dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(extra="allow")


class ResumeResponse(TimestampedResponse):
    user_id: UUID
    original_filename: str
    content_hash: str
    parsed_json: dict[str, Any]
