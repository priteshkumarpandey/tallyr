# ADR-001: Core design decisions

Status: accepted

## Context

Tallyr reconciles supplier invoices against purchase orders and goods receipts. Input documents are messy (PDFs, scans), real AP data cannot be published, and every quality claim must be measurable.

## Decisions

1. **Synthetic data is the backbone.** Public receipt datasets such as SROIE have no purchase orders or line items, so they cannot support matching. We generate a full procure-to-pay world with injected errors and known ground truth. Public data is used only for an out-of-domain extraction check, after its license is verified.
2. **Evaluation and baselines come before models.** Every improvement is measured against a rule-based baseline on a held-out split.
3. **The control plane is deterministic.** A policy engine routes each document using calibrated scores, hard rules and risk tiers. No LLM decides routing.
4. **LLMs are used in three places**, each benchmarked against a non-LLM alternative: extraction of messy documents, exception explanation, and retrieval over policy and past cases.
5. **Avoid circular evaluation.** Test data uses unseen vendor templates and generator seeds, whole anomaly types are held out, and results are reported per anomaly type.
6. **Reviewer time savings are modeled, not observed.** Review times are measured on a small sample using our own UI, and the cost model uses those values with intervals.
7. **Redpanda for the event pipeline**, chosen for replayable events and per-stage scaling. If it proves to be over-engineering, a Postgres queue is the fallback.

## Consequences

- All reported numbers come from synthetic data, and the README must say so.
- The generator's assumptions need a data card that states where it likely differs from real AP data.