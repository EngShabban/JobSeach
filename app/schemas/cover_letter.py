from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import TimestampedResponse


class CoverLetterCreate(BaseModel):
    resume_id: UUID
    job_id: UUID


class CoverLetterResponse(TimestampedResponse):
    user_id: UUID
    resume_id: UUID
    job_id: UUID
    content: str
    source_model: str

