"""End-to-end: upload all formats -> index -> search -> viewer -> collections -> delete."""

from __future__ import annotations

import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.errors import SearchNotReady
from app.ingestion.ocr import OcrResult
from tests.conftest import upload, wait_for_indexed

API = "/api/v1"


def test_indexing_reports_unavailable_embedding_model(client: TestClient, tmp_path, monkeypatch):
    source = tmp_path / "note.txt"
    source.write_text("A document that needs an embedding model.")

    def unavailable_model(*args, **kwargs):
        raise SearchNotReady("Internal model failure containing a private path")

    monkeypatch.setattr(
        "app.ingestion.orchestrator.IngestionOrchestrator._embed", unavailable_model
    )
    item = upload(client, [source])[0]
    document = wait_for_indexed(client, [item["document"]["id"]])[0]
    job = client.get(f"{API}/jobs/{item['job_id']}").json()

    assert document["status"] == "failed"
    assert document["error_code"] == job["error_code"] == "SEARCH_NOT_READY"
    assert document["error_message"] == job["error_message"]
    assert "Settings" in document["error_message"]
    assert "scripts/download_models.py" in document["error_message"]
    assert "private path" not in document["error_message"]


def test_image_search_indexes_visual_content_with_or_without_ocr(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    files = [tmp_path / "photo.jpg", tmp_path / "scan.png"]
    Image.new("RGB", (40, 30), "green").save(files[0])
    Image.new("RGB", (40, 30), "blue").save(files[1])
    monkeypatch.setattr(
        "app.ingestion.extractors.image_extractor.tesseract_available", lambda: True
    )
    monkeypatch.setattr(
        "app.ingestion.extractors.image_extractor.ocr_image",
        lambda image, language: OcrResult(
            ["Trail permit ZX-90412"] if image.getpixel((0, 0))[2] > 200 else [], None
        ),
    )

    def vision_response(url, *, json, **kwargs):
        body = (
            {"model_info": {"general.architecture": "qwen3vl"}, "capabilities": ["vision"]}
            if url.endswith("/api/show")
            else {"message": {"content": "Snowy mountains rise behind a green meadow."}}
        )
        if url.endswith("/api/chat"):
            assert json["messages"][0]["images"]
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.ingestion.image_description.httpx.post", vision_response)
    ids = [row["document"]["id"] for row in upload(client, files)]
    docs = {doc["id"]: doc for doc in wait_for_indexed(client, ids)}
    assert all(doc["status"] == "indexed" for doc in docs.values())
    assert not docs[ids[0]]["ocr_used"]
    assert docs[ids[1]]["ocr_used"]
    for mode in ("keyword", "semantic", "hybrid"):
        response = client.post(f"{API}/search", json={"query": "mountains", "mode": mode})
        assert response.status_code == 200, response.text
        results = response.json()["results"]
        assert {hit["document_id"] for hit in results} == set(ids)
        assert all("AI-generated image description" in hit["source"]["label"] for hit in results)
    response = client.post(f"{API}/search", json={"query": "ZX-90412", "mode": "keyword"})
    assert [hit["document_id"] for hit in response.json()["results"]] == [ids[1]]
    blocks = client.get(f"{API}/documents/{ids[1]}/content").json()["blocks"]
    assert [block["locator"]["ocr"] for block in blocks] == [True, False]


@pytest.mark.parametrize("has_ocr", [True, False])
def test_image_vision_failure_preserves_ocr_or_explains_failure(
    client: TestClient, tmp_path, monkeypatch, has_ocr
) -> None:
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (30, 30), "blue").save(path)
    monkeypatch.setattr(
        "app.ingestion.extractors.image_extractor.tesseract_available", lambda: True
    )
    monkeypatch.setattr(
        "app.ingestion.extractors.image_extractor.ocr_image",
        lambda image, language: OcrResult(["Written words"] if has_ocr else [], None),
    )

    def missing_model(url, **kwargs):
        assert url.endswith("/api/show")
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.ingestion.image_description.httpx.post", missing_model)
    document_id = upload(client, [path])[0]["document"]["id"]
    doc = wait_for_indexed(client, [document_id])[0]
    if has_ocr:
        assert doc["status"] == "indexed"
        assert any("Vision model unavailable" in message for message in doc["warnings"])
    else:
        assert doc["status"] == "failed"
        assert "OCR found no readable image text" in doc["error_message"]
        assert "Vision model unavailable" in doc["error_message"]


def test_full_flow(client: TestClient, sample_files: dict, settings) -> None:
    items = upload(client, list(sample_files.values()))
    assert all(i["outcome"] == "accepted" for i in items), items
    ids = [i["document"]["id"] for i in items]
    docs = wait_for_indexed(client, ids)
    by_name = {document["original_filename"]: document for document in docs}
    failed = {
        filename: document["error_message"]
        for filename, document in by_name.items()
        if document["status"] != "indexed"
    }
    assert not failed, failed
    assert by_name["scanned_letter.pdf"]["ocr_used"] is True
    assert by_name["IELTS_Screenshot.png"]["ocr_used"] is True

    # Duplicates are detected via SHA-256 and skipped by default.
    again = upload(client, [sample_files["txt"]])
    assert again[0]["outcome"] == "duplicate"

    # Keyword, semantic and hybrid all work (Ollama is stopped in this test).
    for mode in ("keyword", "semantic", "hybrid"):
        keyword_result = client.post(
            f"{API}/search", json={"query": "IELTS score requirement", "mode": mode}
        )
        assert keyword_result.status_code == 200, keyword_result.text
        body = keyword_result.json()
        assert body["results"], mode
        top_names = [hit["filename"] for hit in body["results"][:3]]
        assert any("Georgia" in filename or "IELTS" in filename for filename in top_names), (
            mode,
            top_names,
        )
        assert body["results"][0]["source"]["label"]
        assert body["latency_ms"] > 0

    # Exact identifier lookup in keyword mode, with source location for text files.
    keyword_result = client.post(
        f"{API}/search", json={"query": "ZX-90412", "mode": "keyword"}
    ).json()
    assert keyword_result["results"][0]["filename"] == "travel_notes.txt"
    assert keyword_result["results"][0]["source"]["line_start"] is not None

    # Spreadsheet rows keep sheet/row coordinates.
    keyword_result = client.post(
        f"{API}/search", json={"query": "Groceries 310", "mode": "keyword"}
    ).json()
    source = keyword_result["results"][0]["source"]
    assert source["sheet_name"] == "Expenses" and source["row_start"] is not None

    # Facets and file-type filter.
    keyword_result = client.post(
        f"{API}/search",
        json={"query": "University", "mode": "keyword", "filters": {"file_types": ["csv"]}},
    ).json()
    assert keyword_result["results"] and all(
        hit["extension"] == "csv" for hit in keyword_result["results"]
    )
    assert (
        "csv" in keyword_result["facets"]["file_types"]
        and len(keyword_result["facets"]["file_types"]) > 1
    )

    # QA returns a typed error (not a crash) when Ollama is down; search stays available.
    keyword_result = client.post(
        f"{API}/answers", json={"question": "What IELTS score is required?"}
    )
    assert (
        keyword_result.status_code == 503
        and keyword_result.json()["error"]["code"] == "LLM_UNAVAILABLE"
    )
    assert client.get(f"{API}/health").json()["status"] == "ok"

    # Viewer content for each kind.
    pdf = by_name["Georgia_State_University_Graduate_Admissions.pdf"]
    assert client.get(f"{API}/documents/{pdf['id']}/content").json()["preview"] == "pdf"
    pdf_file = client.get(f"{API}/documents/{pdf['id']}/file")
    assert pdf_file.headers["content-type"] == "application/pdf"
    xlsx = by_name["budget.xlsx"]
    sheets = client.get(f"{API}/documents/{xlsx['id']}/content").json()["sheets"]
    assert [semantic_result["name"] for semantic_result in sheets] == [
        "Expenses",
        "Savings",
    ] and sheets[0]["rows"]
    docx = by_name["SOP_Draft_v3.docx"]
    assert client.get(f"{API}/documents/{docx['id']}/content").json()["blocks"]
    matches = client.get(f"{API}/documents/{pdf['id']}/matches", params={"q": "IELTS"}).json()
    assert matches["items"]

    # Collections: create, assign, filter, delete (files survive).
    collection = client.post(f"{API}/collections", json={"name": "University"}).json()
    assert client.post(f"{API}/collections", json={"name": "university"}).status_code == 409
    client.post(
        f"{API}/collections/{collection['id']}/documents", json={"document_ids": [pdf["id"]]}
    )
    listed = client.get(f"{API}/documents", params={"collection_id": collection["id"]}).json()
    assert listed["total"] == 1
    semantic_result = client.post(
        f"{API}/search", json={"query": "IELTS", "filters": {"collection_id": collection["id"]}}
    ).json()
    assert {hit["document_id"] for hit in semantic_result["results"]} == {pdf["id"]}
    client.delete(f"{API}/collections/{collection['id']}")
    assert client.get(f"{API}/documents/{pdf['id']}").json()["collections"] == []

    # Re-index does not duplicate chunks or vectors.
    before = client.get(f"{API}/documents/{pdf['id']}").json()["chunk_count"]
    client.post(f"{API}/documents/{pdf['id']}/reindex")
    wait_for_indexed(client, [pdf["id"]])
    assert client.get(f"{API}/documents/{pdf['id']}").json()["chunk_count"] == before
    overview = client.get(f"{API}/analytics/overview").json()
    assert overview["index"]["vector_count"] == overview["chunks"]

    # Delete removes DB rows, FTS rows, vectors and the original file.
    stored = next(settings.upload_dir.rglob(f"{pdf['id']}.pdf"))
    assert client.delete(f"{API}/documents/{pdf['id']}").status_code == 204
    assert not stored.exists()
    after = client.get(f"{API}/analytics/overview").json()
    assert after["index"]["vector_count"] == after["chunks"] < overview["chunks"]
    connection = sqlite3.connect(settings.database_path)
    count = connection.execute("SELECT count(*) FROM chunk_fts WHERE document_id=?", (pdf["id"],))
    assert count.fetchone()[0] == 0
    assert client.app.state.container.index.check().consistent


def test_upload_validation(client: TestClient, tmp_path) -> None:
    bad = tmp_path / "evil.pdf"
    bad.write_text("not a pdf")
    executable = tmp_path / "run.exe"
    executable.write_bytes(b"MZ")
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    items = upload(client, [bad, executable, empty])
    assert [i["outcome"] for i in items] == ["rejected"] * 3
    assert items[0]["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert items[1]["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert items[2]["error"]["code"] == "VALIDATION_ERROR"
