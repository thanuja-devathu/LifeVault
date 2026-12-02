# Contributing

## Setup

```bash
test -e config.env || cp config.env.example config.env  # edit the local configuration
./start.sh --setup-only                  # runtimes, packages, models, database, UI build
.venv/bin/pip install -e ".[dev]"        # test and lint tools
```

For optional Ollama model downloads, configure `OLLAMA_AUTO_PULL` and
`OLLAMA_AUTO_PULL_VISION` as described in [operations](docs/operations.md#models).

## Checks (all must pass)

```bash
.venv/bin/ruff check backend scripts && .venv/bin/ruff format --check backend scripts
.venv/bin/mypy
.venv/bin/python -m pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

## Style

- Follow the component boundaries and data flow in [the architecture](docs/architecture.md).
- Python: type hints on public functions, Ruff (line length 100), small modules, no blanket
  `except Exception` except at process/API boundaries (with logging). Routes contain no business
  logic; services/repositories do.
- TypeScript: `strict`, no `any`, feature-based folders, React Query for server state.
- Names say what a thing is or does (`calculateOrderTax`, not `processData`); no one-letter or
  generic names (`data`, `item`, `tmp`). Add a file only for a distinct responsibility.
- Every external call, file operation and config read handles its failure with context in the
  message; nothing is swallowed. Log through `app.core.logging` (no `print`).
- Settings live only in `config.env`; read them through `app.core.config`.
- Never log document text or user queries. Never add cloud dependencies.
- Behaviour changes need tests. Schema changes need an Alembic migration
  (`cd backend && ../.venv/bin/alembic revision --autogenerate -m "..."`).
- Update `docs/api.md` when the API contract changes.
