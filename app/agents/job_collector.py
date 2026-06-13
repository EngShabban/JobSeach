from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin

from playwright.async_api import Browser, Page
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.models.job import Job
from app.playwright.browser import chromium_browser
from app.schemas.job import JobCollectionRequest, JobCollectionSource

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CollectedJob:
    company: str
    title: str
    description: str
    url: str
    location: str | None
    external_id: str
    raw_html: str
    raw_text: str


class JobCollector:
    def __init__(self) -> None:
        settings = get_settings()
        self.max_concurrency = settings.scraper_max_concurrency
        self.min_delay = settings.scraper_min_delay_seconds
        self.max_delay = settings.scraper_max_delay_seconds
        self.semaphore = asyncio.Semaphore(self.max_concurrency)

    async def collect_and_store(
        self, request: JobCollectionRequest, session: AsyncSession
    ) -> list[Job]:
        collected = await self.collect(request)
        stored: list[Job] = []
        for item in collected:
            job = await self._upsert_job(session, item)
            if job:
                stored.append(job)
        await session.commit()
        return stored

    async def collect(self, request: JobCollectionRequest) -> list[CollectedJob]:
        async with chromium_browser(headless=True) as browser:
            tasks = [
                self._collect_source(browser, source, request)
                for source in request.sources
            ]
            groups = await asyncio.gather(*tasks)
        deduped: dict[str, CollectedJob] = {}
        for group in groups:
            for job in group:
                deduped[job.external_id] = job
        return list(deduped.values())

    async def _collect_source(
        self, browser: Browser, source: JobCollectionSource, request: JobCollectionRequest
    ) -> list[CollectedJob]:
        async with self.semaphore:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception_type(Exception),
                wait=wait_exponential(multiplier=1, min=2, max=30),
                stop=stop_after_attempt(3),
                reraise=True,
            ):
                with attempt:
                    await self._random_delay()
                    context = await browser.new_context()
                    page = await context.new_page()
                    try:
                        await page.goto(str(source.url), wait_until="domcontentloaded", timeout=60000)
                        await page.wait_for_load_state("networkidle", timeout=15000)
                        links = await self._candidate_links(page, str(source.url), request)
                        jobs: list[CollectedJob] = []
                        for url, anchor_text in links[:20]:
                            await self._random_delay()
                            jobs.append(
                                await self._collect_detail(page, source, request, url, anchor_text)
                            )
                        return jobs
                    finally:
                        await context.close()
        return []

    async def _candidate_links(
        self, page: Page, base_url: str, request: JobCollectionRequest
    ) -> list[tuple[str, str]]:
        anchors = await page.locator("a").evaluate_all(
            """els => els.map(a => ({
                href: a.href || a.getAttribute('href') || '',
                text: (a.innerText || a.textContent || '').trim()
            }))"""
        )
        terms = self._filter_terms(request)
        links: list[tuple[str, str]] = []
        seen: set[str] = set()
        for anchor in anchors:
            href = str(anchor.get("href") or "")
            text = str(anchor.get("text") or "")
            combined = f"{href} {text}".casefold()
            if not href or href in seen:
                continue
            if terms and not any(term in combined for term in terms):
                continue
            absolute = urljoin(base_url, href)
            links.append((absolute, text))
            seen.add(href)
        return links

    async def _collect_detail(
        self,
        page: Page,
        source: JobCollectionSource,
        request: JobCollectionRequest,
        url: str,
        anchor_text: str,
    ) -> CollectedJob:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_load_state("networkidle", timeout=15000)
        raw_html = await page.content()
        raw_text = await page.locator("body").inner_text(timeout=10000)
        title = await self._best_title(page, anchor_text)
        company = source.company or source.name
        location = self._infer_location(raw_text, request.location)
        external_id = self._external_id(source.name, url, raw_html)
        return CollectedJob(
            company=company,
            title=title,
            description=raw_text,
            url=url,
            location=location,
            external_id=external_id,
            raw_html=raw_html,
            raw_text=raw_text,
        )

    async def _best_title(self, page: Page, fallback: str) -> str:
        for selector in ("h1", "[data-testid*='title']", ".job-title", "title"):
            locator = page.locator(selector).first
            try:
                text = await locator.inner_text(timeout=1000)
                if text.strip():
                    return text.strip()[:255]
            except Exception:
                continue
        return (fallback or "Untitled Job").strip()[:255]

    def _filter_terms(self, request: JobCollectionRequest) -> list[str]:
        terms = [request.job_title or "", *request.keywords]
        if request.remote_preference and request.remote_preference != "no_preference":
            terms.append(request.remote_preference)
        return [term.casefold() for term in terms if term.strip()]

    def _infer_location(self, text: str, preferred: str | None) -> str | None:
        if preferred and preferred.casefold() in text.casefold():
            return preferred
        for line in text.splitlines()[:80]:
            normalized = line.strip()
            if "remote" in normalized.casefold():
                return normalized[:255]
            if "location" in normalized.casefold() and len(normalized) < 255:
                return normalized
        return None

    def _external_id(self, source_name: str, url: str, raw_html: str) -> str:
        haystack = f"{url}\n{raw_html[:50000]}"
        patterns = (
            r"(?:jobId|job_id|job-id|requisitionId|requisition_id|reqId|req_id)[\"'=:/\s-]+([A-Za-z0-9_-]{4,80})",
            r"/(?:jobs|job|careers|positions|position)/([A-Za-z0-9_-]{4,80})",
        )
        for pattern in patterns:
            match = re.search(pattern, haystack, flags=re.IGNORECASE)
            if match:
                return f"{source_name}:{match.group(1)}"[:255]
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    async def _upsert_job(self, session: AsyncSession, item: CollectedJob) -> Job | None:
        existing = await session.scalar(
            select(Job).where(or_(Job.url == item.url, Job.external_id == item.external_id))
        )
        if existing:
            return existing
        job = Job(
            company=item.company,
            title=item.title,
            description=item.description,
            url=item.url,
            location=item.location,
            external_id=item.external_id,
            date_found=datetime.now(UTC),
            raw_html=item.raw_html,
            raw_text=item.raw_text,
        )
        session.add(job)
        try:
            await session.flush()
            return job
        except IntegrityError:
            await session.rollback()
            return await session.scalar(
                select(Job).where(or_(Job.url == item.url, Job.external_id == item.external_id))
            )

    async def _random_delay(self) -> None:
        if self.max_delay <= 0:
            return
        await asyncio.sleep(random.uniform(self.min_delay, self.max_delay))


def titles_from_jobs(jobs: Iterable[Job]) -> list[str]:
    return [job.title for job in jobs]
