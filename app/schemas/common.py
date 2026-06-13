from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str


class CreatedResponse(BaseModel):
    id: UUID
    message: str


class TimestampedResponse(ORMModel):
    id: UUID
    created_at: datetime
    updated_at: datetime

