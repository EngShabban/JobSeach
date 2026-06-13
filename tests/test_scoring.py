from app.schemas.job import JobRequirementData
from app.services.job_scoring import score_job_fit


def test_score_job_fit_uses_weighted_components() -> None:
    resume = {
        "skills": ["Python", "FastAPI", "PostgreSQL"],
        "experience": [
            {
                "title": "Senior Software Engineer",
                "raw_text": "Senior Software Engineer\n2019 - 2024",
            }
        ],
    }
    requirements = JobRequirementData(
        required_skills=["Python", "FastAPI"],
        preferred_skills=["Docker"],
        tools_technologies=["PostgreSQL"],
        experience_level="3+ years senior backend experience",
    )

    result = score_job_fit(resume, requirements, "Remote", "Remote")

    assert result["score"] > 80
    assert result["skill_match_percentage"] == 75.0
    assert "docker" in result["details"]["missing_skills"]

