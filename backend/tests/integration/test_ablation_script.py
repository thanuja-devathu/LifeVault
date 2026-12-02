"""The ablation script runs end to end on a small labelled corpus."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.ingestion.embeddings.hf_embedder import model_cached
from app.utils.synthetic_corpus import make_corpus

ROOT = Path(__file__).resolve().parents[3]
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"

DATASET = {
    "name": "ablation smoke",
    "queries": [
        {
            "query": "IELTS requirement",
            "relevant_filenames": ["Georgia_State_University_Graduate_Admissions.pdf"],
        },
        {"query": "hotel confirmation number", "relevant_filenames": ["travel_notes.txt"]},
        {"query": "tuition of universities", "relevant_filenames": ["universities.csv"]},
        {"query": "unlabelled query"},
    ],
}


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_ablation.py"), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )


@pytest.mark.skipif(not model_cached(RERANKER), reason="reranker model not cached")
def test_ablation_compares_chunk_sizes_and_reranker(
    sample_files: dict[str, Path], tmp_path: Path
) -> None:
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(DATASET))
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for path in sample_files.values():
        shutil.copy(path, corpus / path.name)
    make_corpus(corpus, 1, 2000)  # a long file, so chunk size visibly changes the chunk count
    result = _run(
        [
            "--files",
            str(corpus),
            "--dataset",
            str(labels),
            "--chunk-sizes",
            "60,400",
            "--rerank",
            "--json",
        ]
    )
    assert result.returncode == 0, result.stderr[-2000:]
    runs = json.loads(result.stdout[result.stdout.index("[") :])
    assert [run_result["config"].split(" · ")[1] for run_result in runs] == [
        "chunk 60/9",
        "chunk 400/60",
    ]
    for run in runs:
        methods = {
            method_result["method"]: method_result for method_result in run["run"]["methods"]
        }
        assert set(methods) == {"keyword", "semantic", "hybrid", "hybrid_rerank"}
        assert all(
            method_result["queries_evaluated"] == 3 and method_result["queries_without_labels"] == 1
            for method_result in methods.values()
        )
    # Smaller chunks must produce more chunks from the same files.
    assert runs[0]["chunks"] > runs[1]["chunks"]


def test_ablation_rejects_uncached_models(sample_files: dict[str, Path], tmp_path: Path) -> None:
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(DATASET))
    result = _run(
        [
            "--files",
            str(sample_files["pdf"].parent),
            "--dataset",
            str(labels),
            "--models",
            "nobody/not-a-model",
        ]
    )
    assert result.returncode != 0 and "Not cached" in (result.stderr + result.stdout)
