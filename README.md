# Tallyr

Invoice-to-ledger reconciliation with human-in-the-loop review.

Tallyr matches each supplier invoice to its purchase order and goods receipt, flags duplicates and suspicious vendor changes, and sends only uncertain cases to a human reviewer. Reviewer corrections feed back into retraining.

> **Status:** early development (Phases 0 to 3 complete). Only the rule-based baseline is measured so far. All results use synthetic data, so they do not show performance on real accounts payable data.

## Planned pipeline

Ingest, extract, match, detect anomalies, calibrate, route, review, learn. The routing step is deterministic, and models and LLMs sit behind it as specialist components. See [ADR-001](docs/adr/001-core-decisions.md) for the design decisions. The synthetic data design is described in the [data card](docs/data_card.md).

## Baseline results

Rule-based baseline on the held-out test split (3,066 invoices from 60 unseen vendors). Intervals are 95% bootstrap intervals over vendors. Design: [ADR-003](docs/adr/003-rule-baseline.md). Metric definitions: [ADR-002](docs/adr/002-evaluation-protocol.md).

| Metric | Test, v2 | Hard test, v1 | Hard test, v2 |
|---|---|---|---|
| Match recall | 0.995 [0.993, 0.998] | 0.853 [0.841, 0.865] | 0.972 [0.965, 0.978] |
| Match recall, no PO reference | 0.958 [0.934, 0.978] | 0.785 [0.769, 0.802] | 0.960 [0.949, 0.968] |
| Automation rate | 0.872 [0.862, 0.883] | 0.696 [0.679, 0.713] | 0.850 [0.837, 0.861] |
| Error rate among auto-posted | 0.001 [0.000, 0.002] | 0.005 [0.003, 0.008] | 0.001 [0.000, 0.003] |
| Review recall | 0.992 [0.983, 1.000] | 0.974 [0.957, 0.987] | 0.992 [0.982, 1.000] |
| Near-duplicate recall (held-out type) | 1.000 | 0.844 [0.750, 0.932] | 0.956 [0.889, 1.000] |

v1 looks up item descriptions exactly and v2 uses fuzzy matching. The hard test split adds dropped and mistyped PO references and typos in names and descriptions. The automation ceiling is about 0.87, the share of clean invoices, so later models can gain mainly on error rate, multi-PO matching and mistyped references. Near-duplicates are easy here because the generator only changes the number and a few days of date.

## Local setup

Requirements: Docker Desktop, [uv](https://docs.astral.sh/uv/). Postgres is exposed on port 5433, to avoid clashing with a local PostgreSQL install. Tests read `TEST_DB_BASE_URL` if you need another address.

```bash
uv sync
docker compose -f infra/docker-compose.yml up -d
uv run dvc pull
uv run pytest
```
## API

The walking skeleton accepts a structured invoice, matches it with the rule baseline, auto-posts clean invoices and holds the rest for review. Every step is written to a hash-chained audit log. The default install includes PyTorch with CUDA on Windows (several GB). Use `uv sync --no-group ocr` for a light install without OCR.

```bash
uv run alembic -c services/api/alembic.ini upgrade head
uv run uvicorn tallyr_api.main:app --port 8000
```

| Endpoint | Purpose |
|---|---|
| `POST /invoices` | Submit an invoice. Needs an `Idempotency-Key` header, and a repeated key returns the first result |
| `GET /invoices/{id}` | Read an invoice and its decision |
| `GET /reviews/queue` | Invoices waiting for a reviewer |
| `POST /invoices/{id}/review` | Approve, reject or correct the match |
| `GET /audit/verify` | Recompute the audit chain and report the first broken entry |

On Windows PowerShell, send JSON bodies from a file with `curl.exe --data "@body.json"`, because inline JSON loses its quotes.

Limits of this version: processing runs inside the request, extraction is a stub because the API takes structured invoices, and there is no authentication yet. The event-driven pipeline, the review UI and roles come in later phases. Set `DATABASE_URL`, `TALLYR_DATA_DIR` and `TALLYR_SPLIT` to change the database and the reference data.

## License

MIT