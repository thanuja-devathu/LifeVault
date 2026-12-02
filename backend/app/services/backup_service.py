"""Export the canonical vault data as a restorable ZIP."""

import sqlite3
from contextlib import closing
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZipFile

from app.core.errors import ConflictError
from app.storage.file_store import FileStore


def write_backup(database: Path, files: FileStore, output: BinaryIO) -> None:
    with TemporaryDirectory(prefix="backup-", dir=files.temp_dir) as work:
        snapshot = Path(work) / "lifevault.db"
        with (
            closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(snapshot)) as target,
        ):
            source.backup(target)
            uploads = target.execute(
                "SELECT stored_relative_path, status FROM documents"
            ).fetchall()

        with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            archive.write(snapshot, "lifevault.db")
            archive.mkdir("uploads/")
            # The restore script expects this directory; startup rebuilds FAISS from SQLite.
            archive.mkdir("index/")
            for relative, status in uploads:
                member = PurePosixPath(relative)
                if member.is_absolute() or ".." in member.parts or "\\" in relative:
                    raise ConflictError("An upload has an invalid storage path. Backup not saved.")
                original = files.resolve(relative)
                try:
                    if status == "deleting":
                        raise FileNotFoundError(original)
                    archive.write(original, f"uploads/{member.as_posix()}")
                except FileNotFoundError as error:
                    raise ConflictError(
                        "An upload is missing or being removed. Wait for file changes to finish "
                        "and try again."
                    ) from error
