from __future__ import annotations

import re
from typing import Any

from app.schemas.job import JobRequirementData


SENIORITY_LEVELS = {
    "intern": 1,
    "junior": 2,
    "entry": 2,
    "mid": 3,
    "intermediate": 3,
    "senior": 4,
    "staff": 5,
    "principal": 5,
    "lead": 5,
}


def _canonical(value: str) -> str:
    return " ".join(value.casefold().strip().split())


def _resume_skills(resume_json: dict[str, Any]) -> set[str]:
    return {_canonical(str(skill)) for skill in resume_json.get("skills", []) if str(skill).strip()}


def _requirements_skills(requirements: JobRequirementData) -> set[str]:
    return {
        _canonical(skill)
        for skill in [
            *requirements.required_skills,
            *requirements.preferred_skills,
            *requirements.tools_technologies,
        ]
        if str(skill).strip()
    }


def _infer_resume_years(resume_json: dict[str, Any]) -> int:
    text = "\n".join(
        str(item.get("raw_text", ""))
        for item in resume_json.get("experience", [])
        if isinstance(item, dict)
    )
    years = [int(year) for year in re.findall(r"\b(20\d{2}|19\d{2})\b", text)]
    if len(years) >= 2:
        return max(0, max(years) - min(years))
    return 0


def _experience_match(resume_json: dict[str, Any], requirements: JobRequirementData) -> float:
    required_text = " ".join(
        [
            requirements.experience_level or "",
            " ".join(requirements.required_skills),
            " ".join(requirements.preferred_skills),
        ]
    )
    match = re.search(r"(\d+)\+?\s+years?", required_text, flags=re.IGNORECASE)
    if not match:
        return 0.75 if resume_json.get("experience") else 0.35
    required_years = int(match.group(1))
    resume_years = _infer_resume_years(resume_json)
    if required_years == 0:
        return 1.0
    return min(1.0, resume_years / required_years)


def _seniority_match(resume_json: dict[str, Any], requirements: JobRequirementData) -> float:
    req_text = _canonical(requirements.experience_level or "")
    resume_titles = " ".join(
        _canonical(str(item.get("title", "")))
        for item in resume_json.get("experience", [])
        if isinstance(item, dict)
    )
    req_level = next((value for key, value in SENIORITY_LEVELS.items() if key in req_text), 3)
    resume_level = next((value for key, value in SENIORITY_LEVELS.items() if key in resume_titles), 3)
    return max(0.0, 1.0 - abs(req_level - resume_level) / 4)


def _location_fit(job_location: str | None, preferred_location: str | None) -> float:
    if not job_location or not preferred_location:
        return 0.75
    job = _canonical(job_location)
    preferred = _canonical(preferred_location)
    if "remote" in job or "remote" in preferred:
        return 1.0
    return 1.0 if preferred in job or job in preferred else 0.4


def score_job_fit(
    resume_json: dict[str, Any],
    requirements: JobRequirementData,
    job_location: str | None,
    preferred_location: str | None = None,
) -> dict[str, Any]:
    resume_skills = _resume_skills(resume_json)
    required_skills = _requirements_skills(requirements)
    matched_skills = sorted(resume_skills & required_skills)
    missing_skills = sorted(required_skills - resume_skills)

    skill_match = len(matched_skills) / len(required_skills) if required_skills else 0.75
    experience_match = _experience_match(resume_json, requirements)
    location_fit = _location_fit(job_location, preferred_location)
    seniority_match = _seniority_match(resume_json, requirements)

    score = (
        skill_match * 45
        + experience_match * 25
        + location_fit * 15
        + seniority_match * 15
    )
    return {
        "score": round(score, 2),
        "skill_match_percentage": round(skill_match * 100, 2),
        "experience_match": round(experience_match * 100, 2),
        "location_fit": round(location_fit * 100, 2),
        "seniority_match": round(seniority_match * 100, 2),
        "details": {
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "weights": {
                "skills": 45,
                "experience": 25,
                "location": 15,
                "seniority": 15,
            },
        },
    }

