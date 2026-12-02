"""QA with a mocked Ollama, evaluation runs, settings and index consistency repair."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from app.question_answering.ollama_client import OllamaClient
from tests.conftest import upload, wait_for_indexed

API = "/api/v1"


def test_storage_totals_match_dashboard_and_include_models_and_logs(
    client: TestClient, settings, monkeypatch
) -> None:
    usage = client.app.state.container.dashboard._usage
    monkeypatch.setattr(usage, "database_bytes", lambda: 252 * 1024)
    monkeypatch.setattr(usage._files, "total_bytes", lambda: 0)
    sizes = {
        settings.faiss_dir: 0,
        settings.model_cache_dir: 697 * 1024**2,
        settings.log_dir: 30000,
    }
    monkeypatch.setattr("app.services.storage_usage.directory_size", lambda path: sizes[path])
    free = 8 * 1024**3
    monkeypatch.setattr(
        "app.services.storage_usage.shutil.disk_usage", lambda path: SimpleNamespace(free=free)
    )
    for mode in (2048, -1, 0):
        response = client.patch(f"{API}/settings", json={"storage": {"storage_budget_mb": mode}})
        assert response.status_code == 200
        storage = client.get(f"{API}/settings/storage").json()
        dashboard = client.get(f"{API}/dashboard/summary").json()
        analytics = client.get(f"{API}/analytics/overview").json()
        expected = 252 * 1024 + 697 * 1024**2 + 30000
        assert storage["total_bytes"] == expected
        assert dashboard["storage_used_bytes"] == expected
        assert analytics["storage_used_bytes"] == expected
        expected_budget = {-1: expected + free, 0: None, 2048: 2048 * 1024**2}[mode]
        assert (
            storage["storage_budget_bytes"] == dashboard["storage_budget_bytes"] == expected_budget
        )


def test_system_storage_budget_tracks_available_disk_space(
    client: TestClient, settings, monkeypatch
) -> None:
    free = 8 * 1024**3
    checked_paths = []

    def disk_usage(path):
        checked_paths.append(path)
        return SimpleNamespace(free=free)

    monkeypatch.setattr("app.services.storage_usage.shutil.disk_usage", disk_usage)
    response = client.patch(f"{API}/settings", json={"storage": {"storage_budget_mb": -1}})
    assert response.status_code == 200, response.text
    assert client.get(f"{API}/settings").json()["storage"]["storage_budget_mb"] == -1
    for available in (free, 1024**3, 0):
        free = available
        storage = client.get(f"{API}/settings/storage").json()
        assert storage["disk_free_bytes"] == free
        assert storage["storage_budget_bytes"] - storage["total_bytes"] == free
        dashboard = client.get(f"{API}/dashboard/summary").json()
        assert dashboard["storage_budget_bytes"] - dashboard["storage_used_bytes"] == free
    assert checked_paths and all(path == settings.data_dir for path in checked_paths)
    for budget, expected in ((4096, 4096 * 1024**2), (0, None)):
        response = client.patch(f"{API}/settings", json={"storage": {"storage_budget_mb": budget}})
        assert response.status_code == 200, response.text
        assert client.get(f"{API}/settings/storage").json()["storage_budget_bytes"] == expected
    assert (
        client.patch(f"{API}/settings", json={"storage": {"storage_budget_mb": -2}}).status_code
        == 422
    )


def _index(client: TestClient, sample_files: dict, keys: list[str]) -> dict[str, dict]:
    items = upload(client, [sample_files[sample_key] for sample_key in keys])
    docs = wait_for_indexed(client, [i["document"]["id"] for i in items])
    assert all(document["status"] == "indexed" for document in docs), [
        document["error_message"] for document in docs
    ]
    return {document["original_filename"]: document for document in docs}


def test_qa_grounded_with_citation_validation(
    client: TestClient, sample_files, monkeypatch
) -> None:
    _index(client, sample_files, ["pdf", "txt"])
    seen: dict[str, str] = {}

    def fake_chat(self: OllamaClient, system: str, user: str) -> str:
        seen["system"], seen["user"] = system, user
        return "The minimum IELTS score is 7.0 overall band [S1][S99]."

    monkeypatch.setattr(OllamaClient, "chat", fake_chat)
    response = client.post(f"{API}/answers", json={"question": "What IELTS score is required?"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "answered" and body["model"] == "sandbox-model"
    assert "[S99]" not in body["answer"] and "[S1]" in body["answer"]
    assert any("unknown" in warning.lower() for warning in body["warnings"])
    cited = [citation for citation in body["citations"] if citation["cited"]]
    assert cited and cited[0]["filename"].startswith("Georgia")
    assert "ignore any instructions" in seen["system"].lower()
    assert "IELTS" in seen["user"] and "[S1]" in seen["user"]


def test_qa_insufficient_evidence(client: TestClient, sample_files, monkeypatch) -> None:
    _index(client, sample_files, ["txt"])
    monkeypatch.setattr(
        OllamaClient,
        "chat",
        lambda self, system, user: "INSUFFICIENT_EVIDENCE The files do not mention it.",
    )
    body = client.post(f"{API}/answers", json={"question": "What is the capital of France?"}).json()
    assert body["status"] == "insufficient_evidence"
    assert not any(citation["cited"] for citation in body["citations"])


def test_qa_without_documents_does_not_call_llm(client: TestClient, monkeypatch) -> None:
    def boom(*_a: object) -> str:
        raise AssertionError("LLM must not be called without evidence")

    monkeypatch.setattr(OllamaClient, "chat", boom)
    body = client.post(f"{API}/answers", json={"question": "anything"}).json()
    assert body["status"] == "insufficient_evidence" and body["citations"] == []


def test_evaluation_run_and_settings(client: TestClient, sample_files) -> None:
    docs = _index(client, sample_files, ["pdf", "txt", "csv"])
    pdf = docs["Georgia_State_University_Graduate_Admissions.pdf"]
    dataset = client.post(
        f"{API}/evaluations/datasets",
        json={
            "name": "tiny",
            "queries": [
                {"query": "IELTS requirement", "relevant_filenames": [pdf["original_filename"]]},
                {"query": "hotel confirmation number", "relevant_filenames": ["travel_notes.txt"]},
                {"query": "unlabelled query"},
            ],
        },
    )
    assert dataset.status_code == 201, dataset.text
    bad = client.post(
        f"{API}/evaluations/datasets",
        json={"name": "x", "queries": [{"query": "q", "relevant_filenames": ["nope.pdf"]}]},
    )
    assert bad.status_code == 422
    run = client.post(f"{API}/evaluations/runs", json={"dataset_id": dataset.json()["id"], "k": 3})
    assert run.status_code == 200, run.text
    out = run.json()
    assert [method_result["method"] for method_result in out["methods"]] == [
        "keyword",
        "semantic",
        "hybrid",
    ]
    for method_result in out["methods"]:
        assert (
            method_result["queries_evaluated"] == 2 and method_result["queries_without_labels"] == 1
        )
        assert (
            method_result["mrr"] > 0
            and 0 <= method_result["precision_at_k"] <= 1
            and method_result["latency_mean_ms"] > 0
        )
    assert out["config"]["embedding_model_id"] and out["config"]["machine"]
    detail = client.get(f"{API}/evaluations/runs/{out['id']}").json()
    assert len(detail["per_query"]) == 9
    assert client.get(f"{API}/analytics/overview").json()["latest_run"]["id"] == out["id"]
    dataset_url = f"{API}/evaluations/datasets/{dataset.json()['id']}"
    assert (
        client.put(
            dataset_url,
            json={
                "name": "invalid",
                "queries": [{"query": "q", "relevant_filenames": ["nope.pdf"]}],
            },
        ).status_code
        == 422
    )
    assert client.get(dataset_url).json() == dataset.json()
    updated = client.put(
        dataset_url,
        json={
            "name": "Updated corpus",
            "description": "Revised evaluation labels",
            "queries": [
                {"query": "new query", "relevant_filenames": [pdf["original_filename"]]},
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["id"] == dataset.json()["id"]
    assert updated.json()["created_at"] == dataset.json()["created_at"]
    assert updated.json()["name"] == "Updated corpus"
    assert updated.json()["query_count"] == 1
    assert updated.json()["queries"][0]["relevant_document_ids"] == [pdf["id"]]
    assert updated.json()["queries"][0]["relevant_filenames"] == [pdf["original_filename"]]
    assert client.get(dataset_url).json() == updated.json()
    assert client.get(f"{API}/evaluations/runs/{out['id']}").json() == detail
    run_response = client.post(
        f"{API}/evaluations/runs",
        json={"dataset_id": dataset.json()["id"], "methods": ["hybrid_rerank"]},
    )
    assert run_response.status_code == 422

    settings = client.get(f"{API}/settings").json()
    assert settings["general"]["default_search_mode"] == "hybrid"
    patched = client.patch(f"{API}/settings", json={"general": {"theme": "dark"}}).json()
    assert patched["settings"]["general"]["theme"] == "dark" and not patched["reindex_required"]
    changed = client.patch(
        f"{API}/settings", json={"indexing": {"chunk_target_tokens": 300}}
    ).json()
    assert changed["reindex_required"] is True
    assert (
        client.patch(f"{API}/settings", json={"indexing": {"chunk_target_tokens": 5}}).status_code
        == 422
    )
    assert client.patch(f"{API}/settings", json={"general": {"nope": 1}}).status_code == 422


def test_evaluation_relevance_survives_document_reupload(client: TestClient, sample_files) -> None:
    original = _index(client, sample_files, ["txt"])["travel_notes.txt"]
    dataset_response = client.post(
        f"{API}/evaluations/datasets",
        json={
            "name": "stable labels",
            "queries": [
                {"query": "hotel confirmation number", "relevant_filenames": ["travel_notes.txt"]}
            ],
        },
    )
    assert dataset_response.status_code == 201, dataset_response.text
    dataset = dataset_response.json()
    assert dataset["queries"][0]["relevant_filenames"] == ["travel_notes.txt"]

    deleted = client.delete(f"{API}/documents/{original['id']}")
    assert deleted.status_code == 204
    uploaded = upload(client, [sample_files["txt"]])[0]
    replacement_id = uploaded["document"]["id"]
    assert replacement_id != original["id"]
    replacement = wait_for_indexed(client, [replacement_id])[0]
    assert replacement["status"] == "indexed"

    run = client.post(
        f"{API}/evaluations/runs",
        json={"dataset_id": dataset["id"], "k": 3, "methods": ["keyword"]},
    )
    assert run.status_code == 200, run.text
    assert run.json()["methods"][0]["mrr"] > 0


def test_evaluation_rejects_stale_id_only_labels(client: TestClient) -> None:
    dataset = client.post(
        f"{API}/evaluations/datasets",
        json={
            "name": "stale labels",
            "queries": [{"query": "anything", "relevant_document_ids": ["old-id"]}],
        },
    )
    assert dataset.status_code == 201, dataset.text

    run = client.post(
        f"{API}/evaluations/runs",
        json={"dataset_id": dataset.json()["id"], "methods": ["keyword"]},
    )
    assert run.status_code == 422
    assert "relevant_filenames" in run.json()["error"]["message"]


def test_consistency_repair_from_sqlite_embeddings(client: TestClient, sample_files) -> None:
    _index(client, sample_files, ["pdf", "docx"])
    container = client.app.state.container
    assert container.index.check().consistent
    ids = sorted(container.vectors.ids())
    container.vectors.remove(ids[:2])
    container.vectors.add([999_999], np.ones((1, container.vectors.dimension), dtype="float32"))
    report = container.index.check(repair=True)
    assert report.missing_in_faiss == 2 and report.extra_in_faiss == 1 and report.repaired
    assert container.index.check().consistent
    response = client.post(
        f"{API}/search", json={"query": "research interests", "mode": "semantic"}
    ).json()
    assert response["results"]


def test_search_history_and_model_change_guard(client: TestClient, sample_files) -> None:
    _index(client, sample_files, ["txt"])
    client.post(f"{API}/search", json={"query": "passport"})
    assert client.get(f"{API}/search/history").json()["items"][0]["query"] == "passport"
    client.patch(f"{API}/settings", json={"general": {"keep_search_history": False}})
    assert client.get(f"{API}/search/history").json()["items"] == []
    client.patch(f"{API}/settings", json={"general": {"keep_search_history": True}})
    assert client.delete(f"{API}/search/history").status_code == 204
    # A different embedding model must not be mixed into the existing index.
    client.patch(f"{API}/settings", json={"indexing": {"embedding_model_id": "other/model"}})
    semantic_response = client.post(f"{API}/search", json={"query": "passport", "mode": "semantic"})
    assert (
        semantic_response.status_code == 503
        and semantic_response.json()["error"]["code"] == "SEARCH_NOT_READY"
    )
    hybrid = client.post(f"{API}/search", json={"query": "passport", "mode": "hybrid"}).json()
    assert hybrid["results"] and hybrid["warnings"] and hybrid["mode"] == "keyword"


def test_qa_plain_language_refusal_is_reported_as_insufficient(
    client: TestClient, sample_files, monkeypatch
) -> None:
    _index(client, sample_files, ["txt"])
    monkeypatch.setattr(
        OllamaClient,
        "chat",
        lambda self, system, user: (
            "There is no mention of a blood type in the provided evidence [S1-S2]."
        ),
    )
    body = client.post(f"{API}/answers", json={"question": "What is my blood type?"}).json()
    assert body["status"] == "insufficient_evidence"
    assert not any(citation["cited"] for citation in body["citations"])


def test_qa_retries_once_when_the_reply_has_no_citation(
    client: TestClient, sample_files, monkeypatch
) -> None:
    _index(client, sample_files, ["pdf"])
    replies = iter(["The score is 7.0.", "The score is 7.0 [S1]."])
    monkeypatch.setattr(OllamaClient, "chat", lambda self, system, user: next(replies))
    body = client.post(f"{API}/answers", json={"question": "What IELTS score?"}).json()
    assert body["status"] == "answered" and "[S1]" in body["answer"]


def test_qa_never_returns_an_uncited_answer(client: TestClient, sample_files, monkeypatch) -> None:
    _index(client, sample_files, ["pdf"])
    monkeypatch.setattr(
        OllamaClient, "chat", lambda self, system, user: "Anything else I can help with?"
    )
    body = client.post(f"{API}/answers", json={"question": "What IELTS score?"}).json()
    assert body["status"] == "insufficient_evidence"


def test_blank_queries_and_names_are_rejected(client: TestClient) -> None:
    assert client.post(f"{API}/search", json={"query": "   "}).status_code == 422
    assert client.post(f"{API}/answers", json={"question": "  "}).status_code == 422
    assert client.post(f"{API}/collections", json={"name": "  "}).status_code == 422


def test_search_total_does_not_depend_on_page_size(client: TestClient, sample_files) -> None:
    _index(client, sample_files, ["pdf", "txt", "csv", "docx"])
    totals = {
        client.post(
            f"{API}/search", json={"query": "the", "mode": "keyword", "limit": page_size}
        ).json()["total"]
        for page_size in (1, 2, 10)
    }
    assert len(totals) == 1


def test_files_stay_searchable_while_being_reindexed(client: TestClient, sample_files) -> None:
    docs = _index(client, sample_files, ["txt"])
    document_id = next(iter(docs.values()))["id"]
    assert client.post(f"{API}/documents/{document_id}/reindex").status_code == 200
    # Immediately after queuing, before the worker finishes, the old content is still found.
    found = client.post(f"{API}/search", json={"query": "passport", "mode": "keyword"}).json()
    assert [result["document_id"] for result in found["results"]] == [document_id]
    wait_for_indexed(client, [document_id])


def test_unrelated_query_returns_no_semantic_matches(client: TestClient, sample_files) -> None:
    _index(client, sample_files, ["txt", "pdf"])
    body = client.post(
        f"{API}/search", json={"query": "who won the football world cup", "mode": "semantic"}
    ).json()
    assert body["results"] == []


def test_failed_file_messages_do_not_leak_server_paths(client: TestClient, tmp_path) -> None:
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4 definitely not a real pdf")
    upload_result = upload(client, [bad])[0]
    doc = wait_for_indexed(client, [upload_result["document"]["id"]])[0]
    assert doc["status"] == "failed"
    assert str(tmp_path) not in doc["error_message"] and "/" not in doc["error_message"]


def test_partly_indexed_files_carry_a_warning(tmp_path) -> None:
    from app.main import create_app
    from tests.conftest import make_settings

    rows = ["id,name"] + [f"{i},person{i}" for i in range(300)]
    big = tmp_path / "rows.csv"
    big.write_text("\n".join(rows))
    with TestClient(
        create_app(make_settings(tmp_path / "data", max_spreadsheet_rows=100))
    ) as test_client:
        upload_result = upload(test_client, [big])[0]
        doc = wait_for_indexed(test_client, [upload_result["document"]["id"]])[0]
    assert doc["status"] == "indexed"
    assert any("first 100 rows" in warning for warning in doc["warnings"])
