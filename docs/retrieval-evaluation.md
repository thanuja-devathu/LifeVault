# Retrieval evaluation

Metrics come only from a labelled evaluation set that **you** create (**New dataset** at the
right of the Analytics header on desktop, or
`POST /api/v1/evaluations/datasets`). Nothing is hardcoded.

As shown in the [architecture diagram](architecture.md), evaluations run labelled queries
through the same file-search and shared retrieval services used by Search. Datasets and runs
are stored in SQLite; evaluation does not call Ollama to generate answers.

## Dataset format

The **Datasets** card shows the total number of saved datasets. Search by name to narrow the
list, then select the dataset you want to use. Searching does not change the selection.
On desktop, **Datasets** is the wider card on the right, and **Run evaluation** is on the left.
Set K and the methods in **Run evaluation**. Use **Download** on a
dataset to save its queries, filters, and relevance labels as JSON. You can import the file
through **New dataset**. Exported labels include filenames so the same files remain relevant
after a restore or re-upload assigns new document IDs. The download does not include original
files or run results.
Use **View** to inspect saved queries and their labels, then **Edit JSON** to update the same
dataset. Previous evaluations keep their original dataset name, query text, and results.

```json
{
  "name": "My corpus v1",
  "description": "Queries I actually ask",
  "queries": [
    {
      "query": "IELTS requirement for Georgia State University",
      "category": "factual",
      "relevant_filenames": [
        "Georgia_State_University_Graduate_Admissions.pdf"
      ],
      "filters": { "file_types": ["pdf"] }
    }
  ]
}
```

`relevant_filenames` are resolved to the current document IDs and retained as stable labels
(unknown names are rejected). `relevant_document_ids` / `relevant_chunk_ids` are also accepted;
when possible, their filenames are saved as well. Chunk labels are mapped to their documents.
If a dataset has old ID-only labels that no longer match files in the vault, update it to use
`relevant_filenames` rather than trusting zero scores from stale labels.

## Metrics (document level, top K, same filters/corpus for every method)

In **Method comparison**, hover over a metric group to highlight its bars and see the exact
score for each method.

- Precision@K = relevant documents in top K / K
- Recall@K = relevant documents in top K / number of known relevant documents
- MRR = mean of 1 / rank of the first relevant document (0 if none in the list)
- NDCG@K (binary relevance); latency mean / median / p95 (wall-clock of retrieval + grouping)

Queries with no labelled relevant document are **excluded** from Precision/Recall/MRR/NDCG averages
and reported as `queries_without_labels`. A method that cannot run as configured (e.g. semantic
search with a missing model) fails the run instead of silently falling back.

## Reporting checklist (Phase 8 / research quality)

In Analytics → Run history, **Viewing** marks the run already on screen. Select **View** on
another row to switch to that run.

Each persisted run stores: timestamp, dataset, K, method list, RRF/top-K parameters, embedding and
reranker model IDs, chunk size/overlap, index version, corpus size and machine description. For a
write-up also record: how queries were written and labelled, failure cases, and ablations —
keyword vs semantic vs hybrid, with/without reranker, different chunk sizes (change settings →
re-index → run again) and embedding models. Report only measured results.

## Running the ablation experiments

`scripts/run_ablation.py` indexes your own files once per configuration in an isolated temporary
directory and runs the same labelled queries through every method:

```bash
.venv/bin/python scripts/run_ablation.py --files ~/Documents/my-corpus --dataset labels.json \
    --chunk-sizes 200,350,500 --models sentence-transformers/all-MiniLM-L6-v2 --rerank --k 5
```

- `--chunk-sizes` varies chunk target size (overlap is 15% of it); `--models` varies the embedding
  model (models must be cached first: `python scripts/download_models.py <id>`; multilingual E5
  models get their `query:`/`passage:` prefixes automatically); `--rerank` adds Hybrid + Reranker.
- The output table lists chunks, Precision@K, Recall@K, MRR, NDCG@K and latency per
  configuration × method. Add `--json` for machine-readable output.
- No results are shipped with the project: the numbers depend entirely on your corpus and labels.
  With few labelled queries, only report differences that are large relative to the noise.
