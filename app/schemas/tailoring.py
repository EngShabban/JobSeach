from typing import Any

from pydantic import BaseModel, Field


class ComplianceReport(BaseModel):
    modified_sections: list[str] = Field(default_factory=list)
    protected_sections: list[str] = Field(default_factory=list)
    new_skills_added: int = 0
    violations: list[str] = Field(default_factory=list)
    status: str


class TailoredResumeResponse(BaseModel):
    tailored_resume_json: dict[str, Any]
    compliance_report: ComplianceReport
