# ADR-002: Evaluation protocol

Status: accepted

## Context

Every result in this project must be measured the same way against a rule-based baseline, on data the models never saw. This record fixes the definitions before any model exists.

## What is scored

For each invoice the system outputs a match (PO and receipt ids), a set of problem flags and a route (auto-post or review). Invoices are processed in date order. Detectors may only use invoices that arrived earlier, so duplicate and bank-history checks cannot see the future.

## Ground truth

- A route is correct to auto-post only if the match is right and the invoice carries no problem that needs review.
- Problems that need review: price_mismatch, quantity_mismatch, missing_grn, exact_duplicate, near_duplicate, bank_change.
- vendor_name_variant is benign. Auto-posting it with the right match is correct, and flagging it counts as a false flag.
- For duplicates, only the later invoice is the problem. The original must be auto-postable.

## Metrics

| Area | Metric |
|---|---|
| Vendor | Resolution accuracy from printed name and bank details, never from vendor_id |
| Matching | Exact-set precision and recall on PO ids, plus match rate |
| Anomaly | Recall per problem type, where any flag on the invoice counts as caught |
| Anomaly | Recall and precision at review budgets of 10% and 15%, with the ceiling reported and random review as reference |
| Anomaly | Review rate, precision and recall at the operating point of binary systems |
| Routing | Automation rate and error rate among auto-posted invoices |
| Routing | Automation versus error curve, with automation rate at 1% and 0.5% error |
| Calibration | Expected calibration error and Brier score, once models output scores |
| Robustness | False-flag rate on vendor_name_variant invoices |

All results are also sliced by PO reference present or absent, single-PO or multi-PO, and problem type. near_duplicate is reported separately as the held-out type.

## Uncertainty

95% intervals from 1,000 bootstrap resamples over vendors, not invoices, because invoices from one vendor are correlated.

## Test discipline

Thresholds, features and model choices are tuned on validation only. The test split is used only to report final numbers.

## Cost model

Inputs are minutes per review by invoice type, minutes for a fully manual invoice, and the cost of an error that slips through. Until review times are measured with our own review UI, the values are placeholders (3 minutes for a clean check, 8 for an exception, 10 for fully manual) and no result that depends on them is quoted. Savings are reported against both the fully manual workflow and the rule baseline, and the rule baseline comparison is the headline.

## Known risks

- Invoice numbers for missing_grn start at 9001 per vendor. Invoice number magnitude is excluded from features until a leakage audit in the anomaly phase.
- Results come from synthetic data and are not evidence of performance on real accounts payable data.