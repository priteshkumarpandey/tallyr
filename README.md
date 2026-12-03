# Tallyr

Invoice-to-ledger reconciliation with human-in-the-loop review.

Tallyr matches each supplier invoice to its purchase order and goods receipt, flags duplicates and suspicious vendor changes, and sends only uncertain cases to a human reviewer. Reviewer corrections feed back into retraining.

> **Status:** early development (Phase 0 complete). No results yet. All evaluation will use synthetic data, and the README will say so wherever numbers appear.

## Planned pipeline

Ingest, extract, match, detect anomalies, calibrate, route, review, learn. The routing step is deterministic, and models and LLMs sit behind it as specialist components. See [ADR-001](docs/adr/001-core-decisions.md) for the design decisions. The synthetic data design is described in the [data card](docs/data_card.md).

## Local setup

Requirements: Docker Desktop, [uv](https://docs.astral.sh/uv/).

```bash
uv sync
docker compose -f infra/docker-compose.yml up -d
uv run pytest
```

## License

MIT