from __future__ import annotations

import hashlib
import re
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile


SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def safe_filename(filename: str) -> str:
    stem = Path(filename).stem or "resume"
    suffix = Path(filename).suffix.lower()
    clean_stem = SAFE_FILENAME_RE.sub("_", stem).strip("._")[:80] or "resume"
    return f"{clean_stem}-{uuid4().hex}{suffix}"


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_resume_upload(file: UploadFile) -> None:
    allowed = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
    }
    suffixes = {".pdf", ".docx", ".txt"}
    content_type = file.content_type or ""
    suffix = Path(file.filename or "").suffix.lower()
    if content_type not in allowed and suffix not in suffixes:
        raise ValueError("Only PDF, DOCX, and TXT resumes are supported.")

