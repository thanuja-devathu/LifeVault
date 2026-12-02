"""Benchmark ingestion throughput, query latency, memory and index rebuild time.

Runs against an isolated temporary data directory (never your real data) with a *synthetic*
corpus generated from a fixed random seed. Results describe this machine and this corpus only.

Usage:
    .venv/bin/python scripts/benchmark.py [--docs 200] [--queries 100] [--words 600]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil
from fastapi.testclient import TestClient

from app.core.config import PROJECT_ROOT
from app.core.logging import configure_script
from app.main import create_app
from app.retrieval.filters import SearchFilters
from app.utils.sandbox import sandbox_settings
from app.utils.synthetic_corpus import make_corpus, make_queries

API = "/api/v1"
UPLOAD_BATCH = 25
RESULT_LIMIT = 10
WARMUP_QUERIES = 10
MODES = ("keyword", "semantic", "hybrid")


def rss_mb() -> float:
    return psutil.Process().memory_info().rss / 1024**2


def machine() -> str:
    memory_gb = psutil.virtual_memory().total / 1024**3
    return (
        f"{platform.system()} {platform.machine()}, {os.cpu_count()} logical CPUs, "
        f"{memory_gb:.0f} GB RAM, Python {platform.python_version()}"
    )


def summarize(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "mean": round(statistics.fmean(values), 1),
        "median": round(statistics.median(values), 1),
        "p95": round(ordered[max(0, int(0.95 * len(ordered)) - 1)], 1),
    }


def measure_ingestion(client: TestClient, corpus: list[tuple[Path, str]]) -> dict[str, Any]:
    started = time.perf_counter()
    for start in range(0, len(corpus), UPLOAD_BATCH):
        files = [
            ("files", (path.name, path.read_bytes()))
            for path, _ in corpus[start : start + UPLOAD_BATCH]
        ]
        client.post(f"{API}/documents", files=files).raise_for_status()
    accepted_s = time.perf_counter() - started
    while (summary := client.get(f"{API}/dashboard/summary").json())["files_in_progress"]:
        time.sleep(0.25)
    total_s = time.perf_counter() - started
    chunks = client.get(f"{API}/analytics/overview").json()["chunks"]
    return {
        "upload_accept_seconds": round(accepted_s, 2),
        "total_seconds_to_indexed": round(total_s, 2),
        "docs_per_second": round(len(corpus) / total_s, 2),
        "chunks": chunks,
        "chunks_per_second": round(chunks / total_s, 1),
        "failed": summary["files_failed"],
    }


def measure_queries(client: TestClient, count: int) -> dict[str, dict[str, float]]:
    """Retrieval + grouping + snippets via the search service (no HTTP/JSON transport)."""
    search = client.app.state.container.file_search.search
    queries = make_queries(count)
    for mode in MODES:  # warm-up: loads models and caches, not measured
        for query in queries[:WARMUP_QUERIES]:
            search(query, mode, SearchFilters(), RESULT_LIMIT)
    return {
        mode: summarize(
            [
                search(query_text, mode, SearchFilters(), RESULT_LIMIT).latency_ms
                for query_text in queries
            ]
        )
        for mode in MODES
    }


def measure_faiss_rebuild(client: TestClient) -> dict[str, Any]:
    container = client.app.state.container
    container.vectors.delete_files()
    started = time.perf_counter()
    report = container.index.check(repair=True)
    return {
        "seconds": round(time.perf_counter() - started, 2),
        "vectors": container.vectors.count,
        "consistent_after": report.consistent or container.index.check().consistent,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=int, default=200)
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--words", type=int, default=600)
    args = parser.parse_args()
    _, log = configure_script("benchmark")

    # Models are loaded from the project's cache and never downloaded during a benchmark.
    os.environ.setdefault("HF_HOME", str(PROJECT_ROOT / "data" / "models" / "huggingface"))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    with tempfile.TemporaryDirectory(prefix="lifevault-bench-") as work_dir:
        root = Path(work_dir)
        settings = sandbox_settings(root / "data", ollama_enabled=False)
        corpus = make_corpus(root / "corpus", args.docs, args.words)
        result: dict[str, Any] = {
            "machine": machine(),
            "embedding_model": settings.hf_embedding_model_id,
            "corpus": {
                "documents": args.docs,
                "words_per_doc": args.words,
                "bytes": sum(path.stat().st_size for path, _ in corpus),
                "synthetic": True,
            },
        }
        with TestClient(create_app(settings)) as client:
            client.get(f"{API}/health")
            baseline = rss_mb()
            result["ingestion"] = measure_ingestion(client, corpus)
            result["query_latency_ms"] = measure_queries(client, args.queries)
            result["queries"] = args.queries
            result["memory_mb"] = {
                "after_startup": round(baseline),
                "after_workload": round(rss_mb()),
            }
            result["faiss_rebuild_from_sqlite"] = measure_faiss_rebuild(client)
    log.info("Benchmark finished")
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
