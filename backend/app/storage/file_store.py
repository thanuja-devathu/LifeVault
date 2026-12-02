"""Safe original-file storage: generated UUID paths, streaming SHA-256, no path traversal."""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.errors import FileTooLarge
from app.core.logging import get_logger

log = get_logger("storage")
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class StagedFile:
    """An upload fully written to a temp file but not yet in permanent storage."""

    temp_path: Path
    sha256: str
    size_bytes: int


class FileStore:
    """Stores original uploads under server-generated paths so user filenames never touch disk.

    Uploads are staged in ``temp_dir`` and moved into ``upload_dir`` on commit. All paths handed
    in from outside are resolved against ``upload_dir`` and rejected if they escape it.
    """

    def __init__(self, upload_dir: Path, temp_dir: Path) -> None:
        self.upload_dir = upload_dir
        self.temp_dir = temp_dir
        upload_dir.mkdir(parents=True, exist_ok=True)
        temp_dir.mkdir(parents=True, exist_ok=True)

    def stage(self, stream: BinaryIO, max_bytes: int) -> StagedFile:
        """Copy an upload to a temp file while hashing; abort if it exceeds ``max_bytes``."""
        temp_path = self.temp_dir / f"upload-{uuid.uuid4().hex}.part"
        digest = hashlib.sha256()
        size = 0
        try:
            with temp_path.open("wb") as out:
                while chunk := stream.read(CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FileTooLarge(
                            f"File exceeds the maximum size of {max_bytes // (1024 * 1024)} MB"
                        )
                    digest.update(chunk)
                    out.write(chunk)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
        return StagedFile(temp_path, digest.hexdigest(), size)

    def commit(self, staged: StagedFile, document_id: str, extension: str) -> str:
        """Move a staged file into permanent storage; returns the relative stored path."""
        relative = f"{document_id[:2]}/{document_id}.{extension}"
        target = self.upload_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staged.temp_path), target)
        return relative

    def discard(self, staged: StagedFile) -> None:
        staged.temp_path.unlink(missing_ok=True)

    def resolve(self, relative_path: str) -> Path:
        """Return the absolute path for a stored file; raises ``ValueError`` if it escapes."""
        base = self.upload_dir.resolve()
        target = (base / relative_path).resolve()
        if base != target and base not in target.parents:
            raise ValueError("Path escapes the upload directory")
        return target

    def delete(self, relative_path: str) -> None:
        self.resolve(relative_path).unlink(missing_ok=True)

    def total_bytes(self) -> int:
        return directory_size(self.upload_dir)


def directory_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError as error:
                log.warning("Skipped %s while measuring storage: %s", Path(root) / name, error)
    return total
