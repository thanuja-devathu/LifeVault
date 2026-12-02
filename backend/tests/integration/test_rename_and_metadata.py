"""Rename, offsets, section summaries and metadata persisted by ingestion."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from tests.conftest import upload, wait_for_indexed

API = "/api/v1"


def _index(client: TestClient, sample_files: dict, keys: list[str]) -> dict[str, dict]:
    items = upload(client, [sample_files[sample_key] for sample_key in keys])
    docs = wait_for_indexed(client, [i["document"]["id"] for i in items])
    assert all(document["status"] == "indexed" for document in docs), [
        document["error_message"] for document in docs
    ]
    return {document["original_filename"]: document for document in docs}


def test_rename_updates_name_and_keyword_index(client: TestClient, sample_files) -> None:
    docs = _index(client, sample_files, ["txt"])
    doc = docs["travel_notes.txt"]

    renamed = client.patch(
        f"{API}/documents/{doc['id']}", json={"display_name": "Atlanta trip.txt"}
    )
    assert renamed.status_code == 200 and renamed.json()["original_filename"] == "Atlanta trip.txt"
    assert (
        client.get(f"{API}/documents/{doc['id']}").json()["original_filename"] == "Atlanta trip.txt"
    )

    # The filename is a searchable FTS column, so the new name is findable immediately.
    found = client.post(f"{API}/search", json={"query": "Atlanta trip", "mode": "keyword"}).json()
    assert found["results"][0]["document_id"] == doc["id"]
    assert found["results"][0]["filename"] == "Atlanta trip.txt"
    old = client.post(f"{API}/search", json={"query": "travel_notes", "mode": "keyword"}).json()
    assert old["results"] == [] or old["results"][0]["filename"] != "travel_notes.txt"
    assert client.get(f"{API}/documents/{doc['id']}/download").headers["content-disposition"]


def test_rename_validation(client: TestClient, sample_files) -> None:
    doc = _index(client, sample_files, ["txt"])["travel_notes.txt"]
    url = f"{API}/documents/{doc['id']}"
    for bad in ("", "   ", "other.pdf", "no-extension", "a/b.txt", "a\\b.txt", "x" * 300 + ".txt"):
        response = client.patch(url, json={"display_name": bad})
        assert response.status_code == 422, bad
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert (
        client.patch(f"{API}/documents/missing", json={"display_name": "a.txt"}).status_code == 404
    )
    assert client.get(url).json()["original_filename"] == "travel_notes.txt"


def test_ingestion_stores_offsets_section_summaries_and_metadata(
    client: TestClient, sample_files, settings
) -> None:
    docs = _index(client, sample_files, ["docx"])
    doc = docs["SOP_Draft_v3.docx"]
    assert doc["category"] or doc["keywords"] or doc["summary"]
    assert doc["summary_source"] == "rule"

    connection = sqlite3.connect(settings.database_path)
    chunks = connection.execute(
        "SELECT char_start, char_end, length(text) FROM document_chunks WHERE document_id=?",
        (doc["id"],),
    ).fetchall()
    assert chunks and all(
        start is not None and end is not None and end > start for start, end, _ in chunks
    )
    sections = connection.execute(
        "SELECT heading, summary, metadata_json FROM document_sections WHERE document_id=?",
        (doc["id"],),
    ).fetchall()
    assert [heading for heading, _, _ in sections] == ["Statement of Purpose", "Research Interests"]
    assert all(summary for _, summary, _ in sections)
    assert all('"summary_source": "rule"' in meta for _, _, meta in sections)
