"""Shared fixtures: an isolated app (temp data dir) using the real local embedding model."""

from __future__ import annotations

import os
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

REAL_HF_HOME = Path(__file__).resolve().parents[2] / "data" / "models" / "huggingface"
os.environ["HF_HOME"] = str(REAL_HF_HOME)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
# Scripts run as subprocesses by tests must not write into the real project log.
os.environ["LOG_DIR"] = tempfile.mkdtemp(prefix="lifevault-test-logs-")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.utils.sandbox import sandbox_settings  # noqa: E402
from tests import samples  # noqa: E402


def make_settings(base_dir: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "database_url": f"sqlite:///{base_dir / 'test.db'}",
        "log_level": "INFO",
    }
    base.update(overrides)
    return sandbox_settings(base_dir, **base)


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture()
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def sample_files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    return samples.make_all(tmp_path_factory.mktemp("samples"))


def wait_for_indexed(client: TestClient, ids: list[str], timeout: float = 240) -> list[dict]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        docs = client.get("/api/v1/documents", params={"ids": ",".join(ids)}).json()["items"]
        if len(docs) == len(ids) and all(
            document["status"] in ("indexed", "failed") for document in docs
        ):
            return docs
        time.sleep(0.5)
    raise AssertionError("Indexing did not finish in time")


def upload(client: TestClient, paths: list[Path], **params: str) -> list[dict]:
    files = [("files", (path.name, path.read_bytes())) for path in paths]
    response = client.post("/api/v1/documents", files=files, params=params)
    assert response.status_code == 200, response.text
    return response.json()["items"]
