from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.models.user import User


async def get_current_user(
    session: Annotated[AsyncSession, Depends(get_session)],
    x_user_email: Annotated[str | None, Header()] = None,
) -> User:
    settings = get_settings()
    email = x_user_email or settings.default_user_email
    user = await session.scalar(select(User).where(User.email == email))
    if user:
        return user
    user = User(email=email)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
