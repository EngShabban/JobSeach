from fastapi import APIRouter

from app.api.routes import applications, cover_letters, jobs, resumes, tailoring, users

api_router = APIRouter(prefix="/api")
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(resumes.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(tailoring.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(cover_letters.router, prefix="/cover-letters", tags=["cover letters"])
api_router.include_router(applications.router, prefix="/applications", tags=["applications"])
