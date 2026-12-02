"""API contract tests: spec endpoints, frontend<->backend agreement and error envelope shapes."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import upload, wait_for_indexed

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]

# Endpoints required by docs/requirements.md §8 (plus the additions documented in docs/api.md).
SPEC_ENDPOINTS = {
    ("GET", "/health"),
    ("GET", "/health/dependencies"),
    ("GET", "/dashboard/summary"),
    ("POST", "/documents"),
    ("GET", "/documents"),
    ("GET", "/documents/{id}"),
    ("PATCH", "/documents/{id}"),
    ("GET", "/documents/{id}/content"),
    ("GET", "/documents/{id}/matches"),
    ("GET", "/documents/{id}/file"),
    ("GET", "/documents/{id}/download"),
    ("DELETE", "/documents/{id}"),
    ("POST", "/documents/{id}/reindex"),
    ("POST", "/documents/bulk-delete"),
    ("POST", "/index/rebuild"),
    ("GET", "/jobs/{id}"),
    ("GET", "/jobs"),
    ("POST", "/search"),
    ("GET", "/search/history"),
    ("DELETE", "/search/history"),
    ("POST", "/answers"),
    ("GET", "/collections"),
    ("POST", "/collections"),
    ("PATCH", "/collections/{id}"),
    ("DELETE", "/collections/{id}"),
    ("POST", "/collections/{id}/documents"),
    ("DELETE", "/collections/{id}/documents/{id}"),
    ("GET", "/analytics/overview"),
    ("POST", "/evaluations/datasets"),
    ("GET", "/evaluations/datasets"),
    ("PUT", "/evaluations/datasets/{id}"),
    ("POST", "/evaluations/runs"),
    ("GET", "/evaluations/runs"),
    ("GET", "/evaluations/runs/{id}"),
    ("GET", "/settings"),
    ("PATCH", "/settings"),
    ("GET", "/settings/storage"),
    ("GET", "/settings/backup"),
    ("GET", "/settings/about"),
}


def _normalise(path: str) -> str:
    """``/documents/{document_id}`` and ``/documents/${id}`` both become ``/documents/{id}``."""
    return re.sub(r"\{[^}]+\}|\$\{[^}]+\}", "{id}", path)


def _openapi_endpoints(client: TestClient) -> set[tuple[str, str]]:
    spec = client.get("/openapi.json").json()
    endpoints = set()
    for path, operations in spec["paths"].items():
        for method in operations:
            endpoints.add((method.upper(), _normalise(path.removeprefix(API))))
    return endpoints


def test_every_spec_endpoint_exists(client: TestClient) -> None:
    missing = SPEC_ENDPOINTS - _openapi_endpoints(client)
    assert not missing, f"Endpoints required by the spec are missing: {sorted(missing)}"


def test_every_endpoint_the_frontend_calls_exists(client: TestClient) -> None:
    source = (ROOT / "frontend/src/services/endpoints/index.ts").read_text()
    calls = re.findall(
        r"api\.(get|post|put|patch|delete|upload)(?:<[^>]*(?:<[^>]*>)?[^>]*>)?\(\s*([`'])(.+?)\2",
        source,
    )
    assert len(calls) > 25, "could not find the frontend endpoint calls"
    backend = _openapi_endpoints(client)
    frontend = {
        ("POST" if verb == "upload" else verb.upper(), _normalise(path.split("?")[0]))
        for verb, _quote, path in calls
    }
    missing = frontend - backend
    assert not missing, (
        f"The frontend calls endpoints the backend does not serve: {sorted(missing)}"
    )


def _assert_envelope(response: httpx.Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["request_id"] and response.headers["x-request-id"] == error["request_id"]
    assert set(error) == {"code", "message", "request_id", "details"}


def test_error_envelope_shapes(client: TestClient, sample_files, tmp_path) -> None:
    _assert_envelope(client.get(f"{API}/documents/nope"), 404, "NOT_FOUND")
    _assert_envelope(client.get(f"{API}/does-not-exist"), 404, "NOT_FOUND")
    _assert_envelope(client.post(f"{API}/search", json={"query": ""}), 422, "VALIDATION_ERROR")
    _assert_envelope(client.post(f"{API}/answers", json={}), 422, "VALIDATION_ERROR")
    _assert_envelope(client.patch(f"{API}/settings", json={}), 422, "VALIDATION_ERROR")
    _assert_envelope(client.post(f"{API}/collections", json={"name": ""}), 422, "VALIDATION_ERROR")
    _assert_envelope(client.delete(f"{API}/collections/nope"), 404, "NOT_FOUND")
    _assert_envelope(client.get(f"{API}/evaluations/runs/nope"), 404, "NOT_FOUND")
    _assert_envelope(client.get(f"{API}/jobs/nope"), 404, "NOT_FOUND")
    client.post(f"{API}/collections", json={"name": "Dup"})
    _assert_envelope(client.post(f"{API}/collections", json={"name": "dup"}), 409, "CONFLICT")

    items = upload(client, [sample_files["txt"]])
    document_id = items[0]["document"]["id"]
    wait_for_indexed(client, [document_id])
    _assert_envelope(
        client.get(f"{API}/documents/{document_id}/file"), 415, "UNSUPPORTED_FILE_TYPE"
    )
    # No Ollama in tests: QA reports a typed service error and the backend stays healthy.
    _assert_envelope(
        client.post(f"{API}/answers", json={"question": "passport?"}), 503, "LLM_UNAVAILABLE"
    )
    assert client.get(f"{API}/health").status_code == 200


def test_upload_errors_are_reported_per_file(client: TestClient, tmp_path) -> None:
    too_big = tmp_path / "big.txt"
    too_big.write_bytes(b"x" * 2048)
    client.patch(f"{API}/settings", json={"indexing": {"max_upload_mb": 1}})
    huge = tmp_path / "huge.txt"
    huge.write_bytes(b"y" * (1024 * 1024 + 1))
    items = upload(client, [too_big, huge])
    assert [i["outcome"] for i in items] == ["accepted", "rejected"]
    assert items[1]["error"]["code"] == "FILE_TOO_LARGE"


@pytest.mark.parametrize(
    ("path", "keys"),
    [
        (
            "/dashboard/summary",
            {
                "files_total",
                "files_indexed",
                "text_chunks",
                "storage_used_bytes",
                "index_status",
                "recent_files",
            },
        ),
        ("/health", {"status", "database", "version", "time"}),
        ("/health/dependencies", {"search_ready", "qa_ready", "components"}),
        ("/analytics/overview", {"documents", "chunks", "file_type_counts", "index", "latest_run"}),
        ("/settings", {"general", "indexing", "storage"}),
        (
            "/settings/storage",
            {"uploads_bytes", "database_bytes", "index_bytes", "backup_guidance"},
        ),
        ("/settings/about", {"version", "python_version", "sqlite_version", "licenses"}),
        ("/documents", {"items", "total", "page", "page_size"}),
        ("/collections", {"items"}),
        ("/search/history", {"items"}),
        ("/evaluations/datasets", {"items"}),
        ("/evaluations/runs", {"items"}),
    ],
)
def test_response_shapes_match_the_documented_contract(
    client: TestClient, path: str, keys: set[str]
) -> None:
    response = client.get(f"{API}{path}")
    assert response.status_code == 200
    assert keys <= set(response.json()), f"{path} is missing {keys - set(response.json())}"


def test_empty_database_returns_honest_empty_state(client: TestClient) -> None:
    summary = client.get(f"{API}/dashboard/summary").json()
    assert summary["files_total"] == 0 and summary["text_chunks"] == 0
    assert summary["index_status"] == "empty" and summary["recent_files"] == []
    overview = client.get(f"{API}/analytics/overview").json()
    assert overview["latest_run"] is None and overview["dataset_count"] == 0
    assert client.get(f"{API}/evaluations/runs").json()["items"] == []
    assert client.post(f"{API}/search", json={"query": "anything"}).json()["results"] == []
