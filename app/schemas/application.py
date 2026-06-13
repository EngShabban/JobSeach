from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.application import ApplicationStatus
from app.schemas.common import TimestampedResponse


class ApplicationCreate(BaseModel):
    resume_id: UUID
    job_id: UUID
    cover_letter_id: UUID | None = None
    tailored_resume_json: dict[str, Any] | None = None
    compliance_report: dict[str, Any] | None = None


class ApplicationLogResponse(TimestampedResponse):
    application_id: UUID
    action: str
    message: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    screenshot_path: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ApplicationResponse(TimestampedResponse):
    user_id: UUID
    resume_id: UUID
    job_id: UUID
    cover_letter_id: UUID | None = None
    status: ApplicationStatus
    tailored_resume_json: dict[str, Any] | None = None
    compliance_report: dict[str, Any] | None = None
    submission_result: dict[str, Any] | None = None


class SubmitApplicationResponse(BaseModel):
    application_id: UUID
    status: ApplicationStatus
    result: dict[str, Any]
