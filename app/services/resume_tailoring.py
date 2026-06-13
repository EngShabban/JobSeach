from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.schemas.job import JobRequirementData
from app.schemas.tailoring import TailoredResumeResponse
from app.services.compliance import assert_compliant, validate_resume_compliance


def _canonical(value: str) -> str:
    return " ".join(value.casefold().strip().split())


def _ordered_existing_skills(
    existing_skills: list[str], requirements: JobRequirementData
) -> list[str]:
    priority_terms = [
        *requirements.required_skills,
        *requirements.tools_technologies,
        *requirements.preferred_skills,
    ]
    priority = {_canonical(term): index for index, term in enumerate(priority_terms)}

    def sort_key(skill: str) -> tuple[int, int, str]:
        canonical = _canonical(skill)
        if canonical in priority:
            return (0, priority[canonical], canonical)
        return (1, len(priority), canonical)

    return sorted(existing_skills, key=sort_key)


def _summary_from_existing_skills(
    original_summary: str | None, ordered_skills: list[str], requirements: JobRequirementData
) -> str:
    matched = {
        _canonical(term)
        for term in [
            *requirements.required_skills,
            *requirements.preferred_skills,
            *requirements.tools_technologies,
        ]
    }
    highlighted = [skill for skill in ordered_skills if _canonical(skill) in matched][:8]
    if not highlighted:
        return original_summary or "Professional summary available in the uploaded resume."

    skill_phrase = ", ".join(highlighted)
    base = original_summary.strip() if original_summary else "Professional profile"
    return f"{base}\n\nRelevant resume-documented skills: {skill_phrase}."


def tailor_resume(
    original_resume_json: dict[str, Any], requirements: JobRequirementData
) -> TailoredResumeResponse:
    tailored = deepcopy(original_resume_json)
    existing_skills = [str(skill) for skill in tailored.get("skills", []) if str(skill).strip()]
    ordered_skills = _ordered_existing_skills(existing_skills, requirements)
    tailored["skills"] = ordered_skills
    tailored["professional_summary"] = _summary_from_existing_skills(
        tailored.get("professional_summary"), ordered_skills, requirements
    )

    report = validate_resume_compliance(original_resume_json, tailored)
    if report.status != "PASS":
        stricter = deepcopy(original_resume_json)
        stricter["skills"] = ordered_skills
        tailored = stricter
        report = assert_compliant(original_resume_json, tailored)
    return TailoredResumeResponse(tailored_resume_json=tailored, compliance_report=report)
