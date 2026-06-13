from app.services.resume_parser import ResumeParser


def test_resume_parser_preserves_raw_section_text() -> None:
    text = """Professional Summary
Backend engineer.

Skills
Python, FastAPI, PostgreSQL

Experience
Software Engineer at Acme
2021 - Present
Built APIs.

Education
BS Computer Science
"""
    parsed = ResumeParser().parse_text(text)

    assert parsed.professional_summary == "Backend engineer."
    assert parsed.skills == ["Python", "FastAPI", "PostgreSQL"]
    assert parsed.experience[0].raw_text == "Software Engineer at Acme\n2021 - Present\nBuilt APIs."
    assert parsed.education[0].raw_text == "BS Computer Science"

