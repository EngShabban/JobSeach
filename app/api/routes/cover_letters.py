from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models.cover_letter import CoverLetter
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import User
from app.schemas.cover_letter import CoverLetterCreate, CoverLetterResponse
from app.services.llm import OpenAIService

router = APIRouter()


@router.post("", response_model=CoverLetterResponse, status_code=status.HTTP_201_CREATED)
async def generate_cover_letter(
    request: CoverLetterCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> CoverLetter:
    resume = await session.get(Resume, request.resume_id)
    job = await session.get(Job, request.job_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    content, source_model = await OpenAIService().generate_cover_letter(
        resume.parsed_json, job.title, job.company, job.description
    )
    cover_letter = CoverLetter(
        user_id=user.id,
        resume_id=resume.id,
        job_id=job.id,
        content=content,
        source_model=source_model,
    )
    session.add(cover_letter)
    await session.commit()
    await session.refresh(cover_letter)
    return cover_letter

