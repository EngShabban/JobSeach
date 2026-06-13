from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.job_collector import JobCollector
from app.core.database import get_session
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.models.job_score import JobScore
from app.models.resume import Resume
from app.schemas.job import (
    JobCollectionRequest,
    JobRequirementData,
    JobRequirementResponse,
    JobResponse,
    JobScoreResponse,
)
from app.services.job_scoring import score_job_fit
from app.services.llm import OpenAIService

router = APIRouter()


@router.get("", response_model=list[JobResponse])
async def get_jobs(
    session: Annotated[AsyncSession, Depends(get_session)],
    title: Annotated[str | None, Query()] = None,
    company: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Job]:
    stmt = select(Job).order_by(Job.date_found.desc()).limit(limit).offset(offset)
    if title:
        stmt = stmt.where(Job.title.ilike(f"%{title}%"))
    if company:
        stmt = stmt.where(Job.company.ilike(f"%{company}%"))
    return list((await session.scalars(stmt)).all())


@router.post("/collect", response_model=list[JobResponse], status_code=status.HTTP_201_CREATED)
async def collect_jobs(
    request: JobCollectionRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[Job]:
    collector = JobCollector()
    return await collector.collect_and_store(request, session)


@router.post("/{job_id}/extract-requirements", response_model=JobRequirementResponse)
async def extract_requirements(
    job_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> JobRequirement:
    job = await session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    data = await OpenAIService().extract_requirements(job.description)
    existing = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
    if existing:
        _apply_requirement_data(existing, data)
        requirement = existing
    else:
        requirement = JobRequirement(job_id=job.id, **data.model_dump())
        session.add(requirement)
    await session.commit()
    await session.refresh(requirement)
    return requirement


@router.post("/{job_id}/score", response_model=JobScoreResponse)
async def score_job(
    job_id: UUID,
    resume_id: Annotated[UUID, Query()],
    session: Annotated[AsyncSession, Depends(get_session)],
    preferred_location: Annotated[str | None, Query()] = None,
) -> JobScore:
    job = await session.get(Job, job_id)
    resume = await session.get(Resume, resume_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")

    requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
    if not requirement:
        requirement = await extract_requirements(job.id, session)

    data = JobRequirementData(
        required_skills=requirement.required_skills,
        preferred_skills=requirement.preferred_skills,
        tools_technologies=requirement.tools_technologies,
        experience_level=requirement.experience_level,
        education_requirement=requirement.education_requirement,
        certifications=requirement.certifications,
        source_model=requirement.source_model,
    )
    result = score_job_fit(resume.parsed_json, data, job.location, preferred_location)
    existing = await session.scalar(
        select(JobScore).where(JobScore.job_id == job.id, JobScore.resume_id == resume.id)
    )
    if existing:
        _apply_score(existing, result)
        score = existing
    else:
        score = JobScore(job_id=job.id, resume_id=resume.id, **result)
        session.add(score)
    await session.commit()
    await session.refresh(score)
    return score


def _apply_requirement_data(requirement: JobRequirement, data: JobRequirementData) -> None:
    for key, value in data.model_dump().items():
        setattr(requirement, key, value)


def _apply_score(score: JobScore, result: dict) -> None:
    for key, value in result.items():
        setattr(score, key, value)

