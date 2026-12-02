"""Validate a LifeVault ZIP and unpack it into an empty staging directory."""

import shutil
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


def unpack_backup(source: Path, destination: Path) -> None:
    seen: set[str] = set()
    with ZipFile(source) as archive:
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            name = path.as_posix()
            is_upload = path.parts[:1] == ("uploads",)
            is_root = (name == "lifevault.db" and not member.is_dir()) or (
                name == "index" and member.is_dir()
            )
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in member.filename
                or stat.S_ISLNK(member.external_attr >> 16)
                or name in seen
                or not (is_root or is_upload)
                or (name == "uploads" and not member.is_dir())
            ):
                raise ValueError(f"Unexpected ZIP entry: {member.filename!r}")
            seen.add(name)
            target = destination / name
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer)
    if not {"lifevault.db", "uploads", "index"} <= seen:
        raise ValueError("This is not a LifeVault backup ZIP.")
    database = destination / "lifevault.db"
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("The backup database failed its integrity check.")
        for (relative,) in db.execute("SELECT stored_relative_path FROM documents"):
            path = PurePosixPath(relative)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in relative
                or not (destination / "uploads" / path).is_file()
            ):
                raise ValueError("The backup is missing an original upload.")


if __name__ == "__main__":
    try:
        unpack_backup(Path(sys.argv[1]), Path(sys.argv[2]))
    except (BadZipFile, OSError, RuntimeError, sqlite3.Error, ValueError) as error:
        sys.exit(f"Invalid or unreadable LifeVault backup: {error}")
