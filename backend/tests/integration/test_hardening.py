"""Hardening tests: reranker, backup/restore round trip, offline behaviour, security checks."""

from __future__ import annotations

import os
import sqlite3
import subprocess
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app.ingestion.embeddings.hf_embedder import model_cached
from app.main import create_app
from tests.conftest import make_settings, upload, wait_for_indexed

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _index(client: TestClient, sample_files: dict, keys: list[str]) -> dict[str, dict]:
    items = upload(client, [sample_files[sample_key] for sample_key in keys])
    docs = wait_for_indexed(client, [i["document"]["id"] for i in items])
    assert all(document["status"] == "indexed" for document in docs)
    return {document["original_filename"]: document for document in docs}


@pytest.mark.skipif(not model_cached(RERANKER), reason="reranker model not cached")
def test_reranker_mode(client: TestClient, sample_files) -> None:
    _index(client, sample_files, ["pdf", "txt", "csv"])
    # Disabled by default: falls back to hybrid with a warning.
    body = client.post(f"{API}/search", json={"query": "IELTS", "mode": "hybrid_rerank"}).json()
    assert body["mode"] == "hybrid" and any("disabled" in warning for warning in body["warnings"])
    client.patch(f"{API}/settings", json={"indexing": {"reranker_enabled": True}})
    body = client.post(f"{API}/search", json={"query": "IELTS", "mode": "hybrid_rerank"}).json()
    assert body["mode"] == "hybrid_rerank" and "rerank_ms" in body["timings"]
    assert body["results"][0]["score_label"] == "Reranker ranking score"
    assert body["results"][0]["filename"].startswith("Georgia")


def _run(script: str, data_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "DATA_DIR": str(data_dir),
        "DATABASE_URL": f"sqlite:///{data_dir / 'lifevault.db'}",
        "UPLOAD_DIR": str(data_dir / "uploads"),
        "FAISS_DIR": str(data_dir / "index"),
        "LOG_DIR": str(data_dir / "logs"),
    }
    return subprocess.run(
        ["bash", str(ROOT / "scripts" / script), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_backup_reports_copy_failure_instead_of_succeeding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "uploads").mkdir(parents=True)
    with sqlite3.connect(data_dir / "lifevault.db") as connection:
        connection.execute("CREATE TABLE example (id INTEGER)")
    commands = tmp_path / "commands"
    commands.mkdir()
    copy_command = commands / "cp"
    copy_command.write_text("#!/bin/sh\nexit 42\n")
    copy_command.chmod(0o755)
    monkeypatch.setenv("PATH", f"{commands}{os.pathsep}{os.environ['PATH']}")

    outcome = _run("backup.sh", data_dir, str(tmp_path / "backup"))

    assert outcome.returncode != 0
    assert "backup is incomplete" in outcome.stderr
    assert "Backup written" not in outcome.stdout
    assert (data_dir / "lifevault.db").is_file()


def test_backup_refuses_to_overwrite_an_existing_backup(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    with sqlite3.connect(data_dir / "lifevault.db") as connection:
        connection.execute("CREATE TABLE example (id INTEGER)")
    backup = tmp_path / "backup"
    backup.mkdir()
    previous_backup = backup / "lifevault.db"
    previous_backup.write_text("existing backup")

    outcome = _run("backup.sh", data_dir, str(backup))

    assert outcome.returncode != 0
    assert "not empty" in outcome.stderr
    assert previous_backup.read_text() == "existing backup"


@pytest.mark.parametrize("source", ["script", "zip"])
def test_backup_and_restore_round_trip(tmp_path: Path, sample_files, source: str) -> None:
    data_dir = tmp_path / "data"
    settings = make_settings(
        data_dir,
        database_url=f"sqlite:///{data_dir / 'lifevault.db'}",
        upload_dir=data_dir / "uploads",
        faiss_dir=data_dir / "index",
    )
    with TestClient(create_app(settings)) as client:
        docs = _index(client, sample_files, ["pdf", "txt"])
        pdf_id = docs["Georgia_State_University_Graduate_Admissions.pdf"]["id"]
        chunks_before = client.get(f"{API}/analytics/overview").json()["chunks"]

        backup = tmp_path / "backup"
        if source == "zip":
            response = client.get(f"{API}/settings/backup")
            assert response.status_code == 200, response.text if not response.is_success else ""
            assert response.headers["content-type"] == "application/zip"
            assert len(response.content) == int(response.headers["content-length"])
            with ZipFile(BytesIO(response.content)) as archive:
                assert archive.testzip() is None
                assert len([name for name in archive.namelist() if name.endswith(".pdf")]) == 1
            backup = tmp_path / "backup with spaces.zip"
            backup.write_bytes(response.content)
        else:
            result = _run("backup.sh", data_dir, str(backup))
            assert result.returncode == 0, result.stderr
            assert (backup / "lifevault.db").exists() and (backup / "uploads").is_dir()

        # Destroy data after the backup, as a disaster would.
        client.delete(f"{API}/documents/{pdf_id}")
        assert client.get(f"{API}/analytics/overview").json()["chunks"] < chunks_before

    args = ("--zip", str(backup)) if source == "zip" else (str(backup),)
    result = _run("restore.sh", data_dir, *args)
    assert result.returncode == 0, result.stderr
    assert any(
        entry.name.startswith("restore-previous-") for entry in data_dir.iterdir()
    )  # nothing deleted

    with TestClient(create_app(settings)) as client:
        assert client.get(f"{API}/analytics/overview").json()["chunks"] == chunks_before
        found = client.post(f"{API}/search", json={"query": "IELTS requirement"}).json()
        assert found["results"][0]["document_id"] == pdf_id
        original = client.get(f"{API}/documents/{pdf_id}/download")
        assert original.content == sample_files["pdf"].read_bytes()
        assert client.get(f"{API}/documents/{pdf_id}/download").status_code == 200
        assert client.app.state.container.index.check().consistent


def test_restore_rejects_archive_entries_outside_the_vault(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    existing = data_dir / "lifevault.db"
    existing.write_bytes(b"existing vault")
    backup = tmp_path / "bad.zip"
    with ZipFile(backup, "w") as archive:
        archive.writestr("../outside.txt", "unexpected")
    result = _run("restore.sh", data_dir, "--zip", str(backup))
    assert result.returncode != 0 and "failed" in result.stderr.lower()
    assert "Unexpected ZIP entry" in result.stdout
    assert existing.read_bytes() == b"existing vault"
    assert not (data_dir / "outside.txt").exists()
    assert not list(data_dir.glob(".restore-staging.*"))


def test_restore_refuses_bad_input(tmp_path: Path) -> None:
    result = _run("restore.sh", tmp_path / "data", str(tmp_path / "nope"))
    assert result.returncode != 0


def test_models_load_with_hub_offline(client: TestClient, sample_files) -> None:
    """conftest sets HF_HUB_OFFLINE=1: indexing + semantic search must not need the network."""
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    _index(client, sample_files, ["txt"])
    body = client.post(f"{API}/search", json={"query": "passport", "mode": "semantic"}).json()
    assert body["results"] and body["mode"] == "semantic"


def test_security_headers_paths_and_errors(client: TestClient, sample_files) -> None:
    docs = _index(client, sample_files, ["txt"])
    doc = docs["travel_notes.txt"]
    # No absolute paths in API payloads.
    assert "stored_relative_path" not in doc and "/home" not in str(doc)
    response = client.get(f"{API}/documents/{doc['id']}/download")
    assert "attachment" in response.headers["content-disposition"]
    assert (
        response.headers["x-content-type-options"] == "nosniff" and response.headers["x-request-id"]
    )
    # Text files have no inline preview endpoint.
    assert client.get(f"{API}/documents/{doc['id']}/file").status_code == 415
    # Path traversal style IDs are just unknown IDs.
    assert client.get(f"{API}/documents/..%2F..%2Fetc%2Fpasswd/download").status_code == 404
    # Typed error envelope.
    error = client.get(f"{API}/documents/does-not-exist").json()["error"]
    assert error["code"] == "NOT_FOUND" and error["request_id"]
    # FTS syntax injection is neutralised.
    response = client.post(
        f"{API}/search", json={"query": 'passport" OR NEAR(a b) * -', "mode": "keyword"}
    )
    assert response.status_code == 200
    # Upload names are sanitised.
    from tests.conftest import upload as up

    evil = sample_files["txt"].parent / "x.txt"
    evil.write_text("hello world sanitise me")
    items = client.post(
        f"{API}/documents", files=[("files", ("../../etc/evil.txt", evil.read_bytes()))]
    ).json()["items"]
    assert items[0]["document"]["original_filename"] == "evil.txt"
    _ = up


@pytest.mark.skipif(
    not model_cached("sentence-transformers/all-MiniLM-L6-v2"), reason="model not cached"
)
def test_download_script_check_finds_the_project_model_cache() -> None:
    """Regression: start.sh re-downloaded models because the script read the wrong HF cache."""
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in {"HF_HOME", "HF_HUB_OFFLINE"}
    }
    result = subprocess.run(
        [
            str(ROOT / ".venv" / "bin" / "python"),
            str(ROOT / "scripts" / "download_models.py"),
            "--check",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
