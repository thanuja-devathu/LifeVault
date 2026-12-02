"""Stability: concurrent traffic against a real server, and recovery after a restart."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import Container
from app.main import create_app
from app.utils.synthetic_corpus import make_corpus, make_queries
from tests.conftest import make_settings, upload, wait_for_indexed

API = "/api/v1"
DOCUMENTS = 36
UPLOAD_BATCH = 6


class LiveServer:
    def __init__(self, base_url: str, server: uvicorn.Server) -> None:
        self.base_url = base_url
        self._server = server

    @property
    def container(self) -> Container:
        container: Container = self._server.config.app.state.container
        return container


@pytest.fixture()
def live_server(tmp_path: Path) -> Iterator[LiveServer]:
    # Two ingestion workers exercise concurrent writers on SQLite, FTS5 and FAISS.
    settings = make_settings(tmp_path, ingestion_workers=2)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "server did not start"
    yield LiveServer(f"http://127.0.0.1:{port}", server)
    server.should_exit = True
    thread.join(timeout=30)


def _wait_quiet(client: httpx.Client, timeout: float = 240) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        summary = client.get(f"{API}/dashboard/summary").json()
        if summary["files_in_progress"] == 0:
            return summary
        time.sleep(0.3)
    raise AssertionError("indexing did not settle")


def test_concurrent_traffic_keeps_stores_consistent(
    live_server: LiveServer, tmp_path: Path
) -> None:
    corpus = [path for path, _ in make_corpus(tmp_path / "corpus", DOCUMENTS, 240)]
    queries = make_queries(30)
    bad_responses: list[str] = []

    def record(response: httpx.Response) -> httpx.Response:
        if response.status_code >= 500:
            bad_responses.append(
                f"{response.request.method} {response.url.path} {response.status_code}"
            )
        return response

    with httpx.Client(base_url=live_server.base_url, timeout=120) as client:

        def upload_batch(paths: list[Path]) -> None:
            files = [
                ("files", (sample_path.name, sample_path.read_bytes())) for sample_path in paths
            ]
            record(client.post(f"{API}/documents", files=files))

        def search_loop(mode: str) -> None:
            for query in queries:
                record(client.post(f"{API}/search", json={"query": query, "mode": mode}))

        def poll_loop() -> None:
            for _ in range(40):
                record(client.get(f"{API}/dashboard/summary"))
                record(client.get(f"{API}/documents", params={"page_size": 50}))
                time.sleep(0.05)

        batches = [corpus[i : i + UPLOAD_BATCH] for i in range(0, DOCUMENTS, UPLOAD_BATCH)]
        jobs: list[Callable[[], None]] = [
            lambda batch=batch: upload_batch(batch) for batch in batches
        ]
        jobs += [
            lambda search_mode=search_mode: search_loop(search_mode)
            for search_mode in ("keyword", "semantic", "hybrid")
        ]
        jobs += [poll_loop, poll_loop]
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            for future in [pool.submit(job) for job in jobs]:
                future.result()
        _wait_quiet(client)

        documents = client.get(f"{API}/documents", params={"page_size": 100}).json()["items"]
        assert len(documents) == DOCUMENTS
        assert {document["status"] for document in documents} == {"indexed"}, [
            document["error_message"] for document in documents if document["status"] != "indexed"
        ]

        # Mutations (delete / re-index / rename) racing with searches.
        deleted = [document["id"] for document in documents[:6]]
        reindexed = [document["id"] for document in documents[6:12]]
        renamed = [
            (document["id"], f"renamed-{i}.txt") for i, document in enumerate(documents[12:15])
        ]

        def mutate() -> None:
            for doc_id in deleted:
                record(client.delete(f"{API}/documents/{doc_id}"))
            for doc_id in reindexed:
                record(client.post(f"{API}/documents/{doc_id}/reindex"))
            for doc_id, name in renamed:
                record(client.patch(f"{API}/documents/{doc_id}", json={"display_name": name}))

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(mutate)] + [
                pool.submit(search_loop, search_mode) for search_mode in ("hybrid", "keyword")
            ]
            for future in futures:
                future.result()
        summary = _wait_quiet(client)

        assert not bad_responses, bad_responses[:5]
        assert summary["files_total"] == DOCUMENTS - len(deleted)
        assert summary["files_failed"] == 0
        report = live_server.container.index.check()
        assert report.consistent, report.as_dict()
        overview = client.get(f"{API}/analytics/overview").json()
        assert overview["index"]["vector_count"] == overview["chunks"] == report.sqlite_chunks

        # Deleted documents are gone from search; renamed ones answer to their new names.
        hits = client.post(f"{API}/search", json={"query": queries[0], "limit": 50}).json()[
            "results"
        ]
        assert not {hit["document_id"] for hit in hits} & set(deleted)
        found = client.post(f"{API}/search", json={"query": "renamed-0", "mode": "keyword"}).json()
        assert found["results"] and found["results"][0]["document_id"] == renamed[0][0]


def test_restart_recovers_documents_left_in_the_queue(settings: Settings, sample_files) -> None:
    with TestClient(create_app(settings)) as client:
        # With auto-index off, uploads stay queued (as documented), like an interrupted run.
        client.patch(f"{API}/settings", json={"general": {"auto_index": False}})
        items = upload(client, [sample_files["txt"], sample_files["csv"]])
        ids = [i["document"]["id"] for i in items]
        time.sleep(1)
        statuses = [
            document["status"]
            for document in client.get(f"{API}/documents", params={"ids": ",".join(ids)}).json()[
                "items"
            ]
        ]
        assert statuses == ["queued", "queued"]
        client.patch(f"{API}/settings", json={"general": {"auto_index": True}})

    with TestClient(create_app(settings)) as client:  # restart: queued jobs are re-queued
        documents = wait_for_indexed(client, ids)
        assert {document["status"] for document in documents} == {"indexed"}
        assert client.app.state.container.index.check().consistent


def test_failed_file_does_not_block_others(
    client: TestClient, sample_files, tmp_path: Path
) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4\nthis is not a real pdf body")
    items = upload(client, [broken, sample_files["txt"], sample_files["csv"]])
    docs = wait_for_indexed(client, [i["document"]["id"] for i in items])
    by_name = {document["original_filename"]: document for document in docs}
    assert by_name["broken.pdf"]["status"] == "failed" and by_name["broken.pdf"]["error_code"]
    assert by_name["travel_notes.txt"]["status"] == "indexed"
    assert by_name["universities.csv"]["status"] == "indexed"
    # A failed file can be retried and fails again cleanly without duplicating anything.
    client.post(f"{API}/documents/{by_name['broken.pdf']['id']}/reindex")
    again = wait_for_indexed(client, [by_name["broken.pdf"]["id"]])[0]
    assert again["status"] == "failed" and again["chunk_count"] == 0
    assert client.app.state.container.index.check().consistent


def test_deleting_documents_while_they_are_being_indexed(
    live_server: LiveServer, tmp_path: Path
) -> None:
    corpus = [path for path, _ in make_corpus(tmp_path / "corpus", 16, 600, seed=3)]
    with httpx.Client(base_url=live_server.base_url, timeout=120) as client:
        files = [("files", (sample_path.name, sample_path.read_bytes())) for sample_path in corpus]
        items = client.post(f"{API}/documents", files=files).json()["items"]
        ids = [i["document"]["id"] for i in items]
        # Delete everything immediately: most documents are still queued or mid-pipeline.
        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(
                pool.map(lambda i: client.delete(f"{API}/documents/{i}").status_code, ids)
            )
        assert set(statuses) <= {204, 404}, statuses
        _wait_quiet(client)
        assert client.get(f"{API}/documents").json()["total"] == 0
        report = live_server.container.index.check()
        assert report.consistent and report.sqlite_chunks == 0 and report.faiss_vectors == 0
        assert not any((tmp_path / "uploads").rglob("*.txt")), "orphaned originals left behind"


def test_simultaneous_uploads_of_the_same_file_store_it_once(
    live_server: LiveServer, tmp_path: Path
) -> None:
    path = make_corpus(tmp_path / "corpus", 1, 300, seed=5)[0][0]
    payload = path.read_bytes()
    with httpx.Client(base_url=live_server.base_url, timeout=120) as client:

        def send(_: int) -> str:
            response = client.post(f"{API}/documents", files=[("files", (path.name, payload))])
            return response.json()["items"][0]["outcome"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes = list(pool.map(send, range(6)))
        _wait_quiet(client)
        assert outcomes.count("accepted") == 1 and outcomes.count("duplicate") == 5, outcomes
        assert client.get(f"{API}/documents").json()["total"] == 1
        assert live_server.container.index.check().consistent


def test_index_writes_are_debounced_but_never_lost(client: TestClient, sample_files) -> None:
    items = upload(client, [sample_files[sample_key] for sample_key in ("txt", "csv", "docx")])
    wait_for_indexed(client, [i["document"]["id"] for i in items])
    container = client.app.state.container
    container.index.flush()
    manifest = container.vectors.manifest_path
    assert manifest.exists()
    # Simulate a crash that loses un-persisted FAISS changes: reload the stale file from disk.
    persisted = container.vectors.count
    container.vectors.remove(sorted(container.vectors.ids())[:2])
    report = container.index.check(repair=True)
    assert report.missing_in_faiss == 2 and report.repaired
    assert container.vectors.count == persisted and container.index.check().consistent
