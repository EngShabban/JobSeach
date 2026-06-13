from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.agents.application_agent import ApplicationAgent, SubmissionContext
from app.agents.job_collector import JobCollector
from app.core.database import AsyncSessionLocal
from app.models.application import Application
from app.models.cover_letter import CoverLetter
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.models.job_score import JobScore
from app.models.resume import Resume
from app.models.user import User
from app.schemas.job import JobCollectionRequest, JobRequirementData
from app.services.compliance import assert_compliant
from app.services.job_scoring import score_job_fit
from app.services.llm import OpenAIService
from app.workers.celery_app import celery_app


@celery_app.task(name="jobs.collect")
def collect_jobs_task(payload: dict[str, Any]) -> list[str]:
    return asyncio.run(_collect_jobs(payload))


@celery_app.task(name="jobs.extract_requirements")
def extract_requirements_task(job_id: str) -> str:
    return asyncio.run(_extract_requirements(UUID(job_id)))


@celery_app.task(name="jobs.score")
def score_job_task(job_id: str, resume_id: str, preferred_location: str | None = None) -> str:
    return asyncio.run(_score_job(UUID(job_id), UUID(resume_id), preferred_location))


@celery_app.task(name="applications.submit")
def submit_application_task(
    application_id: str, click_final_submit: bool = False
) -> dict[str, Any]:
    return asyncio.run(_submit_application(UUID(application_id), click_final_submit))


async def _collect_jobs(payload: dict[str, Any]) -> list[str]:
    request = JobCollectionRequest.model_validate(payload)
    async with AsyncSessionLocal() as session:
        jobs = await JobCollector().collect_and_store(request, session)
        return [str(job.id) for job in jobs]


async def _extract_requirements(job_id: UUID) -> str:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            raise ValueError("Job not found.")
        data = await OpenAIService().extract_requirements(job.description)
        requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
        if requirement:
            for key, value in data.model_dump().items():
                setattr(requirement, key, value)
        else:
            requirement = JobRequirement(job_id=job.id, **data.model_dump())
            session.add(requirement)
        await session.commit()
        return str(requirement.id)


async def _score_job(job_id: UUID, resume_id: UUID, preferred_location: str | None) -> str:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        resume = await session.get(Resume, resume_id)
        if not job or not resume:
            raise ValueError("Job or resume not found.")
        requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
        if not requirement:
            await _extract_requirements(job.id)
            requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
        if not requirement:
            raise ValueError("Requirement extraction failed.")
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
        score = await session.scalar(
            select(JobScore).where(JobScore.job_id == job.id, JobScore.resume_id == resume.id)
        )
        if score:
            for key, value in result.items():
                setattr(score, key, value)
        else:
            score = JobScore(job_id=job.id, resume_id=resume.id, **result)
            session.add(score)
        await session.commit()
        return str(score.id)


async def _submit_application(application_id: UUID, click_final_submit: bool) -> dict[str, Any]:
    async with AsyncSessionLocal() as session:
        application = await session.get(Application, application_id)
        if not application:
            raise ValueError("Application not found.")
        user = await session.get(User, application.user_id)
        resume = await session.get(Resume, application.resume_id)
        job = await session.get(Job, application.job_id)
        cover_letter = (
            await session.get(CoverLetter, application.cover_letter_id)
            if application.cover_letter_id
            else None
        )
        if not user or not resume or not job:
            raise ValueError("Application dependencies are missing.")
        if application.compliance_report and application.compliance_report.get("status") != "PASS":
            raise ValueError("Application compliance report is not PASS.")
        if application.tailored_resume_json:
            assert_compliant(resume.parsed_json, application.tailored_resume_json)
        context = SubmissionContext(
            application=application,
            user=user,
            resume=resume,
            job=job,
            cover_letter=cover_letter,
        )
        return await ApplicationAgent().submit(
            context, session, click_final_submit=click_final_submit
        )
