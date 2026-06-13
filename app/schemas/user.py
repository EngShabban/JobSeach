from uuid import UUID

from pydantic import BaseModel, EmailStr

from app.schemas.common import TimestampedResponse


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str | None = None
    phone: str | None = None
    location: str | None = None


class UserUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    location: str | None = None


class UserResponse(TimestampedResponse):
    id: UUID
    email: EmailStr
    full_name: str | None = None
    phone: str | None = None
    location: str | None = None
