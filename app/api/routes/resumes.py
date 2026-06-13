from pathlib import Path
from typing import Annotated
from uuid import UUID

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_session
from app.core.security import safe_filename, sha256_bytes, validate_resume_upload
from app.models.resume import Resume
from app.models.user import User
from app.schemas.resume import ResumeResponse
from app.services.resume_parser import ResumeParser

router = APIRouter()


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: Annotated[UploadFile, File()],
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> Resume:
    try:
        validate_resume_upload(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Resume file must be 10MB or smaller.")

    settings = get_settings()
    filename = safe_filename(file.filename or "resume")
    path = (settings.storage_dir / "resumes" / filename).resolve()
    async with aiofiles.open(path, "wb") as handle:
        await handle.write(content)

    parser = ResumeParser()
    try:
        parsed = parser.parse_file(Path(path))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse resume: {exc}") from exc

    resume = Resume(
        user_id=user.id,
        original_filename=file.filename or filename,
        file_path=str(path),
        content_hash=sha256_bytes(content),
        raw_text=parsed.raw_sections.get("raw_text", ""),
        parsed_json=parsed.model_dump(mode="json"),
    )
    session.add(resume)
    await session.commit()
    await session.refresh(resume)
    return resume


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> Resume:
    resume = await session.get(Resume, resume_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return resume
