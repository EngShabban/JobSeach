from __future__ import annotations

import json
import logging
import re
from typing import Any

from openai import AsyncOpenAI

from app.core.config import get_settings
from app.schemas.job import JobRequirementData
from app.services.resume_parser import resume_json_to_plain_facts

logger = logging.getLogger(__name__)

COMMON_SKILL_TERMS = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "Redis",
    "Celery",
    "Docker",
    "Kubernetes",
    "AWS",
    "Azure",
    "GCP",
    "React",
    "TypeScript",
    "JavaScript",
    "Playwright",
    "Selenium",
    "OpenAI",
    "LLM",
    "Machine Learning",
    "Data Engineering",
    "Airflow",
    "Pandas",
    "NumPy",
    "PyTorch",
    "TensorFlow",
]


class OpenAIService:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.openai_model
        self.client = AsyncOpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None

    async def extract_requirements(self, description: str) -> JobRequirementData:
        if not self.client:
            return self._fallback_requirements(description)

        prompt = (
            "Extract job requirements as strict JSON with keys: required_skills, preferred_skills, "
            "tools_technologies, experience_level, education_requirement, certifications. "
            "Only include information stated in the job description. Do not infer hidden requirements."
        )
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": description[:20000]},
                ],
                temperature=0,
            )
            content = response.choices[0].message.content or "{}"
            data = json.loads(content)
            data.pop("source_model", None)
            return JobRequirementData(**data, source_model=self.model)
        except Exception:
            logger.exception("LLM requirement extraction failed; using deterministic fallback")
            return self._fallback_requirements(description)

    async def generate_cover_letter(
        self,
        resume_json: dict[str, Any],
        job_title: str,
        company: str,
        job_description: str,
    ) -> tuple[str, str]:
        facts = resume_json_to_plain_facts(resume_json)
        if not self.client:
            return self._fallback_cover_letter(resume_json, job_title, company), "deterministic"

        prompt = (
            "Write a concise company-specific cover letter. Use only facts present in the resume "
            "and job description. Do not invent tools, years, achievements, degrees, employers, "
            "certifications, or projects. If a detail is not in the provided facts, omit it."
        )
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": (
                            f"Company: {company}\nJob title: {job_title}\n\n"
                            f"Resume facts:\n{facts[:12000]}\n\n"
                            f"Job description:\n{job_description[:12000]}"
                        ),
                    },
                ],
                temperature=0.2,
            )
            content = (response.choices[0].message.content or "").strip()
            if not content:
                return self._fallback_cover_letter(resume_json, job_title, company), "deterministic"
            if not self._cover_letter_is_safe(content, resume_json, job_title, company):
                logger.warning("LLM cover letter failed conservative safety guard; using fallback")
                return self._fallback_cover_letter(resume_json, job_title, company), "deterministic"
            return content, self.model
        except Exception:
            logger.exception("LLM cover letter failed; using deterministic fallback")
            return self._fallback_cover_letter(resume_json, job_title, company), "deterministic"

    def _fallback_requirements(self, description: str) -> JobRequirementData:
        lower = description.casefold()
        found_terms = [term for term in COMMON_SKILL_TERMS if term.casefold() in lower]
        years_match = re.search(r"(\d+\+?\s+years?[^.\n]*)", description, flags=re.IGNORECASE)
        education_match = re.search(
            r"((?:bachelor|master|phd|degree)[^.\n]*)", description, flags=re.IGNORECASE
        )
        certs = [
            line.strip(" -•\t")
            for line in description.splitlines()
            if "certification" in line.casefold() or "certified" in line.casefold()
        ][:10]
        midpoint = max(1, len(found_terms) // 2)
        return JobRequirementData(
            required_skills=found_terms[:midpoint],
            preferred_skills=found_terms[midpoint:],
            tools_technologies=found_terms,
            experience_level=years_match.group(1) if years_match else None,
            education_requirement=education_match.group(1) if education_match else None,
            certifications=certs,
            source_model="deterministic",
        )

    def _fallback_cover_letter(
        self, resume_json: dict[str, Any], job_title: str, company: str
    ) -> str:
        skills = ", ".join(str(skill) for skill in resume_json.get("skills", [])[:6])
        summary = resume_json.get("professional_summary") or "I am interested in this opportunity"
        return (
            f"Dear {company} hiring team,\n\n"
            f"{summary}\n\n"
            f"I am applying for the {job_title} role at {company}. "
            f"My resume documents relevant skills including {skills or 'the skills listed in my resume'}. "
            "I would welcome the opportunity to discuss how my background aligns with this role.\n\n"
            "Sincerely,\n"
            "Applicant"
        )

    def _cover_letter_is_safe(
        self,
        content: str,
        resume_json: dict[str, Any],
        job_title: str,
        company: str,
    ) -> bool:
        content_lower = content.casefold()
        allowed_context = f"{job_title} {company}".casefold()
        resume_skills = {
            " ".join(str(skill).casefold().split())
            for skill in resume_json.get("skills", [])
            if str(skill).strip()
        }
        for term in COMMON_SKILL_TERMS:
            canonical = " ".join(term.casefold().split())
            if canonical in content_lower and canonical not in resume_skills:
                if canonical not in allowed_context:
                    return False
        return True
