from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_session
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.models.resume import Resume
from app.models.user import User
from app.schemas.job import JobRequirementData
from app.schemas.tailoring import TailoredResumeResponse
from app.services.llm import OpenAIService
from app.services.resume_tailoring import tailor_resume

router = APIRouter()


@router.post("/{resume_id}/tailor/{job_id}", response_model=TailoredResumeResponse)
async def tailor_resume_for_job(
    resume_id: UUID,
    job_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> TailoredResumeResponse:
    resume = await session.get(Resume, resume_id)
    job = await session.get(Job, job_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
    if not requirement:
        data = await OpenAIService().extract_requirements(job.description)
        requirement = JobRequirement(job_id=job.id, **data.model_dump())
        session.add(requirement)
        await session.commit()
        await session.refresh(requirement)

    data = JobRequirementData(
        required_skills=requirement.required_skills,
        preferred_skills=requirement.preferred_skills,
        tools_technologies=requirement.tools_technologies,
        experience_level=requirement.experience_level,
        education_requirement=requirement.education_requirement,
        certifications=requirement.certifications,
        source_model=requirement.source_model,
    )
    try:
        return tailor_resume(resume.parsed_json, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

