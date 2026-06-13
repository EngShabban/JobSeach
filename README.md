# AI Job Application Agent

A production-oriented FastAPI system for finding jobs, extracting requirements, scoring fit, safely tailoring resumes, generating cover letters, and preparing applications for human approval before optional Playwright submission.

The critical safety rule is enforced in deterministic Python code: immutable resume sections are never changed, new skills are blocked, and unsafe tailored output is rejected before it can be attached to an application.

## Quick Start

1. Copy environment settings:

   ```bash
   cp .env.example .env
   ```

2. Add `OPENAI_API_KEY` to `.env` if you want LLM-backed extraction and cover letters. Without it, the app uses conservative deterministic fallbacks.

3. Start the stack:

   ```bash
   docker compose up --build
   ```

4. Run migrations:

   ```bash
   docker compose exec api alembic upgrade head
   ```

5. Open the API docs:

   ```text
   http://localhost:8000/docs
   ```

## Safety Guarantees

- `Experience`, `Education`, `Certifications`, `Projects`, titles, companies, dates, degrees, and project descriptions are copied exactly from the parsed resume.
- Tailoring can only modify the professional summary, reorder existing skills, and format allowed output.
- The compliance layer compares original and tailored resume JSON before saving output.
- Applications are created as `pending_approval`; no automatic submission happens.
- Playwright submission only runs for `approved` applications and stops on unknown required fields.

## Core Services

- FastAPI API server
- PostgreSQL database
- Redis broker/cache
- Celery workers
- Playwright scraping and application automation
- OpenAI API integration
- Alembic migrations
- Pytest unit tests

## Useful Commands

```bash
docker compose up --build
docker compose exec api alembic upgrade head
docker compose exec api pytest
docker compose exec worker celery -A app.workers.celery_app.celery_app inspect active
```

## API Flow

1. `PUT /api/users/me` with contact fields for form filling
2. `POST /api/resumes/upload`
3. `POST /api/jobs/collect`
4. `POST /api/jobs/{job_id}/extract-requirements`
5. `POST /api/jobs/{job_id}/score?resume_id=...`
6. `POST /api/resumes/{resume_id}/tailor/{job_id}`
7. `POST /api/cover-letters`
8. `POST /api/applications`
9. `POST /api/applications/{application_id}/approve`
10. `POST /api/applications/{application_id}/submit`

By default, the Playwright submit endpoint prepares known fields and uploads files but does not click the final submit control. To allow the agent to click a recognized final submit/apply button after approval, call:

```text
POST /api/applications/{application_id}/submit?click_final_submit=true
```
