from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.application_agent import ApplicationAgent, SubmissionContext, UnknownRequiredFieldError
from app.api.deps import get_current_user
from app.core.database import get_session
from app.models.application import Application, ApplicationStatus
from app.models.application_log import ApplicationLog
from app.models.cover_letter import CoverLetter
from app.models.job import Job
from app.models.job_requirement import JobRequirement
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationLogResponse,
    ApplicationResponse,
    SubmitApplicationResponse,
)
from app.schemas.job import JobRequirementData
from app.services.compliance import assert_compliant
from app.services.llm import OpenAIService
from app.services.resume_tailoring import tailor_resume

router = APIRouter()


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def prepare_application(
    request: ApplicationCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> Application:
    resume = await session.get(Resume, request.resume_id)
    job = await session.get(Job, request.job_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    cover_letter: CoverLetter | None = None
    if request.cover_letter_id:
        cover_letter = await session.get(CoverLetter, request.cover_letter_id)
        if not cover_letter or cover_letter.user_id != user.id:
            raise HTTPException(status_code=404, detail="Cover letter not found.")
        if cover_letter.job_id != job.id or cover_letter.resume_id != resume.id:
            raise HTTPException(
                status_code=409,
                detail="Cover letter must match the selected job and resume.",
            )

    tailored_resume_json = request.tailored_resume_json
    compliance_report = request.compliance_report
    if tailored_resume_json:
        try:
            report = assert_compliant(resume.parsed_json, tailored_resume_json)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        compliance_report = report.model_dump(mode="json")
    else:
        requirement_data = await _requirements_for_job(job, session)
        tailored = tailor_resume(resume.parsed_json, requirement_data)
        tailored_resume_json = tailored.tailored_resume_json
        compliance_report = tailored.compliance_report.model_dump(mode="json")

    application = Application(
        user_id=user.id,
        resume_id=resume.id,
        job_id=job.id,
        cover_letter_id=cover_letter.id if cover_letter else None,
        status=ApplicationStatus.pending_approval,
        tailored_resume_json=tailored_resume_json,
        compliance_report=compliance_report,
    )
    session.add(application)
    await session.flush()
    session.add(
        ApplicationLog(
            application_id=application.id,
            action="prepared",
            message="Application prepared and waiting for user approval.",
            metadata_json={},
        )
    )
    await session.commit()
    await session.refresh(application)
    return application


@router.post("/{application_id}/approve", response_model=ApplicationResponse)
async def approve_application(
    application_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> Application:
    application = await _owned_application(application_id, user, session)
    if application.status != ApplicationStatus.pending_approval:
        raise HTTPException(status_code=409, detail="Only pending applications can be approved.")
    application.status = ApplicationStatus.approved
    session.add(
        ApplicationLog(
            application_id=application.id,
            action="approved",
            message="User approved application for optional submission.",
            metadata_json={},
        )
    )
    await session.commit()
    await session.refresh(application)
    return application


@router.post("/{application_id}/reject", response_model=ApplicationResponse)
async def reject_application(
    application_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> Application:
    application = await _owned_application(application_id, user, session)
    application.status = ApplicationStatus.rejected
    session.add(
        ApplicationLog(
            application_id=application.id,
            action="rejected",
            message="User rejected application.",
            metadata_json={},
        )
    )
    await session.commit()
    await session.refresh(application)
    return application


@router.post("/{application_id}/submit", response_model=SubmitApplicationResponse)
async def submit_application(
    application_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
    click_final_submit: Annotated[bool, Query()] = False,
) -> SubmitApplicationResponse:
    application = await _owned_application(application_id, user, session)
    if application.status != ApplicationStatus.approved:
        raise HTTPException(status_code=409, detail="Application must be approved before submission.")

    resume = await session.get(Resume, application.resume_id)
    job = await session.get(Job, application.job_id)
    cover_letter = (
        await session.get(CoverLetter, application.cover_letter_id)
        if application.cover_letter_id
        else None
    )
    if not resume or not job:
        raise HTTPException(status_code=404, detail="Application dependencies are missing.")
    if application.compliance_report and application.compliance_report.get("status") != "PASS":
        raise HTTPException(status_code=422, detail="Application compliance report is not PASS.")
    if application.tailored_resume_json:
        try:
            assert_compliant(resume.parsed_json, application.tailored_resume_json)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    context = SubmissionContext(
        application=application,
        user=user,
        resume=resume,
        job=job,
        cover_letter=cover_letter,
    )
    try:
        result = await ApplicationAgent().submit(context, session, click_final_submit=click_final_submit)
    except UnknownRequiredFieldError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return SubmitApplicationResponse(
        application_id=application.id, status=application.status, result=result
    )


@router.get("/history", response_model=list[ApplicationResponse])
async def view_history(
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
) -> list[Application]:
    stmt = select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc())
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    return list((await session.scalars(stmt)).all())


@router.get("/{application_id}/logs", response_model=list[ApplicationLogResponse])
async def view_logs(
    application_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[ApplicationLog]:
    application = await _owned_application(application_id, user, session)
    stmt = (
        select(ApplicationLog)
        .where(ApplicationLog.application_id == application.id)
        .order_by(ApplicationLog.created_at.asc())
    )
    return list((await session.scalars(stmt)).all())


async def _owned_application(
    application_id: UUID, user: User, session: AsyncSession
) -> Application:
    application = await session.get(Application, application_id)
    if not application or application.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found.")
    return application


async def _requirements_for_job(job: Job, session: AsyncSession) -> JobRequirementData:
    requirement = await session.scalar(select(JobRequirement).where(JobRequirement.job_id == job.id))
    if not requirement:
        data = await OpenAIService().extract_requirements(job.description)
        requirement = JobRequirement(job_id=job.id, **data.model_dump())
        session.add(requirement)
        await session.flush()
    return JobRequirementData(
        required_skills=requirement.required_skills,
        preferred_skills=requirement.preferred_skills,
        tools_technologies=requirement.tools_technologies,
        experience_level=requirement.experience_level,
        education_requirement=requirement.education_requirement,
        certifications=requirement.certifications,
        source_model=requirement.source_model,
    )
