from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document
from pypdf import PdfReader

from app.schemas.resume import (
    CertificationItem,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResumeJSON,
)


SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "professional_summary": (
        "summary",
        "professional summary",
        "profile",
        "career summary",
    ),
    "skills": ("skills", "technical skills", "core skills", "technologies"),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment history",
    ),
    "education": ("education", "academic background"),
    "certifications": ("certifications", "certificates", "licenses"),
    "projects": ("projects", "selected projects", "project experience"),
}

DATE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+)?"
    r"\d{4}\s*(?:-|–|—|to)\s*(?:present|current|now|\d{4})",
    re.IGNORECASE,
)
COMPANY_SPLIT_RE = re.compile(r"\s+(?:at|@|-|–|—|\|)\s+")


class ResumeParser:
    def parse_file(self, path: Path) -> ResumeJSON:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            text = self._extract_pdf_text(path)
        elif suffix == ".docx":
            text = self._extract_docx_text(path)
        elif suffix == ".txt":
            text = path.read_text(encoding="utf-8")
        else:
            raise ValueError("Unsupported resume format.")
        return self.parse_text(text)

    def parse_text(self, raw_text: str) -> ResumeJSON:
        sections = self._split_sections(raw_text)
        summary = sections.get("professional_summary")
        skills = self._parse_skills(sections.get("skills", ""))
        return ResumeJSON(
            professional_summary=summary.strip() if summary else None,
            skills=skills,
            experience=self._parse_experience(sections.get("experience", "")),
            education=self._parse_education(sections.get("education", "")),
            certifications=self._parse_certifications(sections.get("certifications", "")),
            projects=self._parse_projects(sections.get("projects", "")),
            raw_sections=sections,
        )

    def _extract_pdf_text(self, path: Path) -> str:
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)

    def _extract_docx_text(self, path: Path) -> str:
        doc = Document(str(path))
        paragraphs = [paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()]
        return "\n".join(paragraphs)

    def _split_sections(self, raw_text: str) -> dict[str, str]:
        lines = raw_text.splitlines()
        heading_map: dict[str, str] = {}
        for canonical, aliases in SECTION_ALIASES.items():
            for alias in aliases:
                heading_map[alias.casefold()] = canonical

        sections: dict[str, list[str]] = {"raw_text": [raw_text]}
        active: str | None = None

        for line in lines:
            normalized = line.strip().strip(":").casefold()
            if normalized in heading_map:
                active = heading_map[normalized]
                sections.setdefault(active, [])
                continue
            if active:
                sections[active].append(line)

        return {key: "\n".join(value).strip() for key, value in sections.items() if value}

    def _parse_skills(self, text: str) -> list[str]:
        if not text:
            return []
        parts = re.split(r"[,;•\n|]+", text)
        skills: list[str] = []
        seen: set[str] = set()
        for part in parts:
            skill = part.strip(" \t-•")
            key = skill.casefold()
            if skill and key not in seen:
                skills.append(skill)
                seen.add(key)
        return skills

    def _blocks(self, text: str) -> list[str]:
        if not text.strip():
            return []
        blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
        if len(blocks) == 1:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if len(lines) > 5:
                return ["\n".join(lines[index : index + 5]) for index in range(0, len(lines), 5)]
        return blocks

    def _parse_experience(self, text: str) -> list[ExperienceItem]:
        items: list[ExperienceItem] = []
        for block in self._blocks(text):
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            first = lines[0] if lines else block
            dates_match = DATE_RE.search(block)
            title: str | None = None
            company: str | None = None
            split = COMPANY_SPLIT_RE.split(first, maxsplit=1)
            if len(split) == 2:
                title, company = split[0].strip(), split[1].strip()
            else:
                title = first
            description = lines[1:] if len(lines) > 1 else []
            items.append(
                ExperienceItem(
                    title=title,
                    company=company,
                    dates=dates_match.group(0) if dates_match else None,
                    description=description,
                    raw_text=block,
                )
            )
        return items

    def _parse_education(self, text: str) -> list[EducationItem]:
        items: list[EducationItem] = []
        for block in self._blocks(text):
            first_line = next((line.strip() for line in block.splitlines() if line.strip()), block)
            dates_match = DATE_RE.search(block)
            items.append(
                EducationItem(
                    degree=first_line,
                    institution=None,
                    dates=dates_match.group(0) if dates_match else None,
                    raw_text=block,
                )
            )
        return items

    def _parse_certifications(self, text: str) -> list[CertificationItem]:
        items: list[CertificationItem] = []
        for line in [line.strip(" -•\t") for line in text.splitlines() if line.strip()]:
            items.append(CertificationItem(name=line, raw_text=line))
        return items

    def _parse_projects(self, text: str) -> list[ProjectItem]:
        items: list[ProjectItem] = []
        for block in self._blocks(text):
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            items.append(
                ProjectItem(
                    name=lines[0] if lines else None,
                    description=lines[1:] if len(lines) > 1 else [],
                    raw_text=block,
                )
            )
        return items


def resume_json_to_plain_facts(resume_json: dict[str, Any]) -> str:
    parts: list[str] = []
    summary = resume_json.get("professional_summary")
    if summary:
        parts.append(f"Summary: {summary}")
    skills = resume_json.get("skills") or []
    if skills:
        parts.append("Skills: " + ", ".join(str(skill) for skill in skills))
    for section in ("experience", "education", "certifications", "projects"):
        values = resume_json.get(section) or []
        if values:
            parts.append(section.title() + ":")
            for value in values:
                if isinstance(value, dict):
                    parts.append(str(value.get("raw_text") or value))
                else:
                    parts.append(str(value))
    return "\n".join(parts)

