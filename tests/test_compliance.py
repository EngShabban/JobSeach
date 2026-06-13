import pytest

from app.schemas.job import JobRequirementData
from app.services.compliance import validate_resume_compliance
from app.services.resume_tailoring import tailor_resume


def sample_resume() -> dict:
    return {
        "professional_summary": "Backend engineer.",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
        "experience": [
            {
                "title": "Software Engineer",
                "company": "Acme",
                "dates": "2021 - Present",
                "description": ["Built APIs."],
                "raw_text": "Software Engineer at Acme\n2021 - Present\nBuilt APIs.",
            }
        ],
        "education": [
            {
                "degree": "BS Computer Science",
                "institution": "State University",
                "dates": "2017 - 2021",
                "raw_text": "BS Computer Science\nState University\n2017 - 2021",
            }
        ],
        "certifications": [],
        "projects": [
            {
                "name": "Queue System",
                "description": ["Used Celery."],
                "raw_text": "Queue System\nUsed Celery.",
            }
        ],
        "raw_sections": {},
    }


def test_tailoring_reorders_existing_skills_and_keeps_protected_sections() -> None:
    resume = sample_resume()
    requirements = JobRequirementData(
        required_skills=["Docker", "Python"],
        preferred_skills=["FastAPI"],
        tools_technologies=["PostgreSQL"],
    )

    result = tailor_resume(resume, requirements)

    assert result.compliance_report.status == "PASS"
    assert result.tailored_resume_json["skills"][:4] == [
        "Docker",
        "Python",
        "PostgreSQL",
        "FastAPI",
    ]
    assert result.tailored_resume_json["experience"] == resume["experience"]
    assert result.tailored_resume_json["education"] == resume["education"]
    assert result.tailored_resume_json["projects"] == resume["projects"]


def test_compliance_fails_when_new_skill_is_added() -> None:
    original = sample_resume()
    modified = sample_resume()
    modified["skills"] = [*modified["skills"], "Kubernetes"]

    report = validate_resume_compliance(original, modified)

    assert report.status == "FAIL"
    assert report.new_skills_added == 1
    assert any("New skills added" in violation for violation in report.violations)


def test_compliance_fails_when_experience_changes() -> None:
    original = sample_resume()
    modified = sample_resume()
    modified["experience"][0]["description"] = ["Built APIs and led migrations."]

    report = validate_resume_compliance(original, modified)

    assert report.status == "FAIL"
    assert "experience" in report.modified_sections
    assert any("Protected section changed: experience" == violation for violation in report.violations)


def test_tailoring_rejects_mutated_input_with_new_skill() -> None:
    original = sample_resume()
    modified = sample_resume()
    modified["skills"].append("React")

    report = validate_resume_compliance(original, modified)
    assert report.status == "FAIL"

