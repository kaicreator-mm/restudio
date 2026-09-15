from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

from fastapi import UploadFile

from .config import settings


def make_workdir(prefix: str = "model_api_") -> str:
    """Create a temporary working directory that the caller is responsible for cleaning up."""
    return tempfile.mkdtemp(prefix=prefix)


async def save_upload(upload: UploadFile, dest_dir: str) -> str:
    """Persist an UploadFile to dest_dir and return the absolute path."""
    suffix = Path(upload.filename or "upload").suffix or ".bin"
    dest = os.path.join(dest_dir, f"{uuid.uuid4().hex}{suffix}")
    with open(dest, "wb") as f:
        while chunk := await upload.read(8192):
            f.write(chunk)
    await upload.seek(0)
    return dest


def output_path(extension: str) -> str:
    """Reserve a path in the public output directory."""
    name = f"{uuid.uuid4().hex}{extension}"
    return os.path.join(settings.output_dir, name)


def file_url(filename: str) -> str:
    """Build a public URL for a file stored in the output directory."""
    return f"{settings.base_url.rstrip('/')}/files/{filename}"
