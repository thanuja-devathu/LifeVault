"""Retrieval ablation: compare chunk sizes, embedding models and the reranker on YOUR corpus.

Each configuration is indexed from scratch in an isolated temporary directory (your real data is
never touched), then the same labelled queries are run through every retrieval method with the
same K. Results are printed as a Markdown table (or JSON) for the research report.

Usage:
    .venv/bin/python scripts/run_ablation.py --files ~/Documents/corpus --dataset labels.json \\
        --chunk-sizes 200,500 --models sentence-transformers/all-MiniLM-L6-v2 --rerank

``labels.json`` uses the evaluation dataset format (see docs/retrieval-evaluation.md):
{"name": "...", "queries": [{"query": "...", "relevant_filenames": ["file.pdf"]}]}

Models must already be cached (python scripts/download_models.py <model-id>). Small labelled sets
give noisy results; the tool prints the query count so conclusions stay honest.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import PROJECT_ROOT
from app.core.logging import configure_script, get_logger
from app.ingestion.embeddings.hf_embedder import model_cached
from app.main import create_app
from app.utils.sandbox import sandbox_settings

API = "/api/v1"
ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "png", "jpg", "jpeg", "csv", "xlsx"}
OVERLAP_RATIO = 0.15
INDEX_TIMEOUT_SECONDS = 1800
log = get_logger("ablation")
DEFAULT_RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"


@dataclass(frozen=True)
class AblationConfig:
    model_id: str
    chunk_size: int
    overlap: int
    rerank: bool

    @property
    def label(self) -> str:
        short_model = self.model_id.rsplit("/", 1)[-1]
        return f"{short_model} · chunk {self.chunk_size}/{self.overlap}" + (
            " · rerank" if self.rerank else ""
        )


def build_configs(models: list[str], chunk_sizes: list[int], rerank: bool) -> list[AblationConfig]:
    return [
        AblationConfig(model, size, int(size * OVERLAP_RATIO), rerank)
        for model in models
        for size in chunk_sizes
    ]


def collect_files(directory: Path) -> list[Path]:
    files = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lstrip(".").lower() in ALLOWED_EXTENSIONS
    )
    if not files:
        raise SystemExit(f"No supported files found in {directory}")
    return files


def index_corpus(client: TestClient, files: list[Path]) -> None:
    for start in range(0, len(files), 20):
        batch = [("files", (path.name, path.read_bytes())) for path in files[start : start + 20]]
        client.post(f"{API}/documents", files=batch).raise_for_status()
    deadline = time.time() + INDEX_TIMEOUT_SECONDS
    while time.time() < deadline:
        summary = client.get(f"{API}/dashboard/summary").json()
        if summary["files_in_progress"] == 0:
            if summary["files_failed"]:
                log.warning("%d file(s) failed to index", summary["files_failed"])
            return
        time.sleep(0.5)
    log.critical("Indexing did not finish within %d seconds", INDEX_TIMEOUT_SECONDS)
    raise SystemExit(1)


def run_config(
    config: AblationConfig, files: list[Path], dataset: dict[str, Any], cutoff: int
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lifevault-ablation-") as work_dir:
        settings = sandbox_settings(
            Path(work_dir),
            ollama_enabled=False,
            hf_embedding_model_id=config.model_id,
            chunk_target_tokens=config.chunk_size,
            chunk_overlap_tokens=config.overlap,
            hf_reranker_enabled=config.rerank,
            hf_reranker_model_id=DEFAULT_RERANKER,
        )
        with TestClient(create_app(settings)) as client:
            started = time.perf_counter()
            index_corpus(client, files)
            index_seconds = time.perf_counter() - started
            created = client.post(f"{API}/evaluations/datasets", json=dataset)
            if created.status_code != 201:
                raise SystemExit(f"Dataset rejected: {created.json()['error']['message']}")
            methods = ["keyword", "semantic", "hybrid"] + (
                ["hybrid_rerank"] if config.rerank else []
            )
            run = client.post(
                f"{API}/evaluations/runs",
                json={"dataset_id": created.json()["id"], "k": cutoff, "methods": methods},
            )
            run.raise_for_status()
            chunks = client.get(f"{API}/analytics/overview").json()["chunks"]
            return {
                "config": config,
                "run": run.json(),
                "chunks": chunks,
                "index_seconds": index_seconds,
            }


def render_markdown(results: list[dict[str, Any]], cutoff: int, queries: int) -> str:
    first = results[0]["run"]
    lines = [
        f"## Retrieval ablation ({queries} labelled queries, K={cutoff}, {first['config']['corpus_documents']} documents)",
        "",
        f"Machine: {first['config']['machine']}",
        "",
        f"| Configuration | Chunks | Method | P@{cutoff} | R@{cutoff} | MRR | NDCG@{cutoff} | Latency mean (ms) | p95 (ms) |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for result in results:
        for method in result["run"]["methods"]:
            lines.append(
                f"| {result['config'].label} | {result['chunks']} | {method['method']} | "
                f"{method['precision_at_k']:.3f} | {method['recall_at_k']:.3f} | {method['mrr']:.3f} | "
                f"{method['ndcg_at_k']:.3f} | {method['latency_mean_ms']:.1f} | {method['latency_p95_ms']:.1f} |"
            )
    lines += [
        "",
        "Queries without labelled relevant files are excluded from the averages. "
        "Report only differences that are large relative to this sample size.",
    ]
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--files", type=Path, required=True, help="directory with your documents")
    parser.add_argument("--dataset", type=Path, required=True, help="labelled dataset JSON")
    parser.add_argument(
        "--chunk-sizes", default="500", help="comma-separated token sizes, e.g. 200,500"
    )
    parser.add_argument("--models", default="sentence-transformers/all-MiniLM-L6-v2")
    parser.add_argument("--rerank", action="store_true", help="also evaluate hybrid + reranker")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_script("ablation")
    os.environ.setdefault("HF_HOME", str(PROJECT_ROOT / "data" / "models" / "huggingface"))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    models = [model.strip() for model in args.models.split(",") if model.strip()]
    wanted = models + ([DEFAULT_RERANKER] if args.rerank else [])
    uncached = [model for model in wanted if not model_cached(model)]
    if uncached:
        log.critical(
            "Not cached: %s. Run: python scripts/download_models.py %s",
            ", ".join(uncached),
            uncached[0],
        )
        return 1

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    files = collect_files(args.files)
    configs = build_configs(
        models, [int(size) for size in args.chunk_sizes.split(",")], args.rerank
    )
    log.info(
        "%d files, %d queries, %d configurations",
        len(files),
        len(dataset["queries"]),
        len(configs),
    )

    results = []
    for config in configs:
        log.info("Running %s", config.label)
        results.append(run_config(config, files, dataset, args.k))

    if args.json:
        report = json.dumps(
            [
                {
                    "config": result["config"].label,
                    "chunks": result["chunks"],
                    "run": result["run"],
                }
                for result in results
            ],
            indent=2,
        )
    else:
        report = render_markdown(results, args.k, len(dataset["queries"]))
    log.info("Ablation finished")
    sys.stdout.write(report + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
