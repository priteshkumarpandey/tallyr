# ADR-003: Rule-based baseline

Status: accepted

## Context

Every learned component must beat a sensible rule-based system, measured the same way, on data it never saw. The baseline therefore has to be strong enough that beating it means something.

## Decision

The baseline sees only what a real AP system sees: the printed invoice, the vendor master, purchase orders, goods receipts and earlier invoices. It never reads vendor_id, po_ids, grn_ids or problem from the labeled invoice.

| Component | Rule |
|---|---|
| Vendor resolver | Normalized exact name, then fuzzy name (cutoff 92), then bank account |
| Item resolver | Exact description. Version 2 adds a fuzzy match (cutoff 90) |
| PO matcher | Use cited POs that belong to the vendor. Otherwise search the vendor's earlier POs by items and closest total, trying pairs only when no single PO fits |
| Three-way checks | Receipt present by invoice date, price within 2%, quantity within 2% of received minus already invoiced |
| Duplicates | Exact: same vendor and number seen earlier. Near: same vendor, POs and total, different number, within 5 days |
| Bank | Printed account must equal the account on file |
| Router | Auto-post only if matched and no rule fired, otherwise review |

Version 1 uses exact item lookup and version 2 uses fuzzy item lookup. Both are reported. Version 2 is the reference the models must beat.

## Validation results (3,022 invoices, vendor-level 95% intervals)

| Metric | Easy v1 | Hard v1 | Hard v2 |
|---|---|---|---|
| Match recall, all | 0.995 | 0.843 | 0.974 |
| Match recall, no PO reference | 0.954 | 0.772 | 0.963 |
| Automation rate | 0.885 | 0.697 | 0.863 |
| Error rate among auto-posted | 0.000 | 0.002 | 0.002 |
| Review recall | 0.997 | 0.997 | 0.997 |

## Consequences

- Rules are frozen once the test run is made. They are not tuned on test.
- The automation ceiling is about 0.88, the share of clean invoices, so gains from models are expected mainly in error rate, multi-PO matching and mistyped PO references.
- Near-duplicates were never seen in validation, so that rule is first measured on test.
- Results come from synthetic data and do not show performance on real AP data.