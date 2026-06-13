from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.schemas.tailoring import ComplianceReport


PROTECTED_SECTIONS = ["experience", "education", "certifications", "projects"]
ALLOWED_SECTIONS = ["professional_summary", "skills", "raw_sections"]


def _canonical_skill(skill: str) -> str:
    return " ".join(skill.casefold().strip().split())


def skill_set(resume_json: dict[str, Any]) -> set[str]:
    skills = resume_json.get("skills", [])
    return {_canonical_skill(str(skill)) for skill in skills if str(skill).strip()}


def validate_resume_compliance(
    original_resume_json: dict[str, Any], modified_resume_json: dict[str, Any]
) -> ComplianceReport:
    original = deepcopy(original_resume_json)
    modified = deepcopy(modified_resume_json)
    violations: list[str] = []
    modified_sections: list[str] = []

    for section in sorted(set(original) | set(modified)):
        if original.get(section) != modified.get(section):
            modified_sections.append(section)

    for section in PROTECTED_SECTIONS:
        if original.get(section, []) != modified.get(section, []):
            violations.append(f"Protected section changed: {section}")

    original_skills = skill_set(original)
    modified_skills = skill_set(modified)
    new_skills = sorted(modified_skills - original_skills)
    if new_skills:
        violations.append(f"New skills added: {', '.join(new_skills)}")

    disallowed = [
        section
        for section in modified_sections
        if section not in ALLOWED_SECTIONS and section not in PROTECTED_SECTIONS
    ]
    if disallowed:
        violations.append(f"Unexpected modified sections: {', '.join(disallowed)}")

    return ComplianceReport(
        modified_sections=modified_sections,
        protected_sections=PROTECTED_SECTIONS,
        new_skills_added=len(new_skills),
        violations=violations,
        status="FAIL" if violations else "PASS",
    )


def assert_compliant(original_resume_json: dict[str, Any], modified_resume_json: dict[str, Any]) -> ComplianceReport:
    report = validate_resume_compliance(original_resume_json, modified_resume_json)
    if report.status != "PASS":
        raise ValueError(f"Resume tailoring compliance failed: {report.violations}")
    return report

