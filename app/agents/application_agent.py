from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from playwright.async_api import Page
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.application import Application, ApplicationStatus
from app.models.application_log import ApplicationLog
from app.models.cover_letter import CoverLetter
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import User
from app.playwright.browser import chromium_browser

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SubmissionContext:
    application: Application
    user: User
    resume: Resume
    job: Job
    cover_letter: CoverLetter | None


class UnknownRequiredFieldError(RuntimeError):
    pass


class ApplicationAgent:
    async def submit(
        self, context: SubmissionContext, session: AsyncSession, click_final_submit: bool = False
    ) -> dict[str, Any]:
        if context.application.status != ApplicationStatus.approved:
            raise ValueError("Application must be approved before submission.")

        await self._log(session, context.application.id, "start", "Opening job application URL.")
        settings = get_settings()
        screenshot_dir = settings.storage_dir / "screenshots" / str(context.application.id)
        screenshot_dir.mkdir(parents=True, exist_ok=True)

        async with chromium_browser(headless=True) as browser:
            page_context = await browser.new_context()
            page = await page_context.new_page()
            try:
                await page.goto(context.job.url, wait_until="domcontentloaded", timeout=60000)
                await page.wait_for_load_state("networkidle", timeout=15000)
                await self._screenshot(page, screenshot_dir, "opened")
                await self._log(session, context.application.id, "opened", "Job URL opened.")

                await self._fill_known_fields(page, context, session)
                await self._upload_files(page, context, session)
                await self._stop_if_unknown_required_fields(page)
                if click_final_submit:
                    await self._click_final_submit(page)
                    await page.wait_for_load_state("networkidle", timeout=15000)
                    await self._screenshot(page, screenshot_dir, "submitted")
                    await self._log(
                        session,
                        context.application.id,
                        "submitted",
                        "Clicked a recognized final submit control after approval.",
                    )
                    result = {
                        "status": "submitted",
                        "message": "Application submitted after explicit approval.",
                        "screenshots": [str(path) for path in screenshot_dir.glob("*.png")],
                    }
                    context.application.status = ApplicationStatus.submitted
                else:
                    await self._screenshot(page, screenshot_dir, "ready_for_submit")
                    await self._log(
                        session,
                        context.application.id,
                        "ready_for_submit",
                        "Known fields completed. Final submit click was not requested.",
                    )
                    result = {
                        "status": "prepared",
                        "message": "Application form prepared. Final submit click was not requested.",
                        "screenshots": [str(path) for path in screenshot_dir.glob("*.png")],
                    }
                    context.application.status = ApplicationStatus.approved
                context.application.submission_result = result
                await session.commit()
                return result
            except UnknownRequiredFieldError as exc:
                await self._log(
                    session,
                    context.application.id,
                    "stopped_unknown_field",
                    str(exc),
                )
                context.application.status = ApplicationStatus.failed
                context.application.submission_result = {"status": "stopped", "reason": str(exc)}
                await session.commit()
                raise
            finally:
                await page_context.close()

    async def _fill_known_fields(
        self, page: Page, context: SubmissionContext, session: AsyncSession
    ) -> None:
        values = {
            "name": context.user.full_name or "",
            "full name": context.user.full_name or "",
            "email": context.user.email,
            "phone": context.user.phone or "",
            "location": context.user.location or context.job.location or "",
        }
        for label, value in values.items():
            if not value:
                continue
            locator = page.get_by_label(label, exact=False)
            try:
                if await locator.count() > 0:
                    await locator.first.fill(value, timeout=1500)
                    await self._log(
                        session,
                        context.application.id,
                        "field_filled",
                        f"Filled known field: {label}.",
                    )
            except Exception:
                logger.debug("Could not fill field %s", label, exc_info=True)

    async def _upload_files(
        self, page: Page, context: SubmissionContext, session: AsyncSession
    ) -> None:
        resume_path = Path(context.resume.file_path)
        upload_inputs = page.locator("input[type='file']")
        count = await upload_inputs.count()
        for index in range(count):
            input_locator = upload_inputs.nth(index)
            name = (
                await input_locator.get_attribute("name")
                or await input_locator.get_attribute("aria-label")
                or ""
            )
            lowered = name.casefold()
            if "resume" in lowered or "cv" in lowered or count == 1:
                await input_locator.set_input_files(str(resume_path))
                await self._log(session, context.application.id, "resume_uploaded", "Uploaded resume.")
            elif "cover" in lowered and context.cover_letter:
                path = self._cover_letter_file(context.cover_letter)
                await input_locator.set_input_files(str(path))
                await self._log(
                    session,
                    context.application.id,
                    "cover_letter_uploaded",
                    "Uploaded cover letter.",
                )

    def _cover_letter_file(self, cover_letter: CoverLetter) -> Path:
        settings = get_settings()
        path = settings.storage_dir / "generated" / f"cover-letter-{cover_letter.id}.txt"
        path.write_text(cover_letter.content, encoding="utf-8")
        return path

    async def _stop_if_unknown_required_fields(self, page: Page) -> None:
        required_fields = page.locator("input[required], textarea[required], select[required]")
        count = await required_fields.count()
        unknown: list[str] = []
        known_terms = ("name", "email", "phone", "location", "resume", "cv", "cover")
        for index in range(count):
            field = required_fields.nth(index)
            label = (
                await field.get_attribute("name")
                or await field.get_attribute("aria-label")
                or await field.get_attribute("id")
                or ""
            )
            try:
                value = await field.input_value() if await field.evaluate("el => 'value' in el") else ""
            except Exception:
                value = ""
            if not value and not any(term in label.casefold() for term in known_terms):
                unknown.append(label or f"required field #{index + 1}")
        if unknown:
            raise UnknownRequiredFieldError(
                "Unknown required field(s) encountered: " + ", ".join(unknown)
            )

    async def _click_final_submit(self, page: Page) -> None:
        button = page.get_by_role("button", name=re.compile(r"(submit|apply)", re.IGNORECASE))
        if await button.count() > 0:
            await button.first.click(timeout=5000)
            return
        submit_input = page.locator("input[type='submit']")
        if await submit_input.count() > 0:
            await submit_input.first.click(timeout=5000)
            return
        raise UnknownRequiredFieldError("No clear final submit control was found.")

    async def _screenshot(self, page: Page, directory: Path, name: str) -> Path:
        path = directory / f"{name}.png"
        await page.screenshot(path=str(path), full_page=True)
        return path

    async def _log(
        self,
        session: AsyncSession,
        application_id: UUID,
        action: str,
        message: str,
        metadata: dict[str, Any] | None = None,
        screenshot_path: str | None = None,
    ) -> None:
        session.add(
            ApplicationLog(
                application_id=application_id,
                action=action,
                message=message,
                metadata_json=metadata or {},
                screenshot_path=screenshot_path,
            )
        )
        await session.flush()
