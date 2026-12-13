# ADR-004: Rule-based extraction baseline

Status: accepted

## Context

Invoices arrive as scans, so a model that reads them has to beat a sensible non-learned reader, measured the same way on documents it never saw. The reference is a rule-based extractor on OCR output. The OCR is docTR (fast_base detector, crnn_vgg16_bn reader) on a GPU.

## Decision

The extractor reads only the OCR words and their boxes. It never uses label wording, so unseen layouts are not a special case.

| Part | Rule |
|---|---|
| Page tilt | Median slope of word pairs on the same text line, then rows are rebuilt after removing the tilt |
| Header | Built from text lines (words that follow each other horizontally), so staggered blocks cannot mix |
| Invoice number, PO, bank numbers | Shape patterns: three invoice number styles, PO ids, 8 and 10 digit numbers |
| Date | Formats seen in training only. A new format stays unread, by design |
| Vendor | The text line above the table that contains no digits |
| Amounts | Parsed through common OCR damage: `,` or `:` for the decimal point, `S` for `$`, a trailing period |
| Line items | Rows with two amounts. Quantity is the integer where quantity times price equals amount, or amount divided by price when the quantity was lost. If the arithmetic fails, the quantity stays unknown |

An extraction that lacks a date or a quantity cannot become an invoice and goes to review.

## Results (200 sampled pages per split, rules frozen before the test run)

Document exact means every field is right. Usable means every field except the lines is exact, and the lines have the right quantities and prices with descriptions within the 90 percent similarity the pipeline accepts.

| Split | Noise | Documents | Usable |
|---|---|---|---|
| validation (templates 0 to 3) | light | 200 | 1.000 |
| validation | heavy | 200 | 0.670 |
| test, template 4 | clean and light | 92 | 1.000 |
| test, template 4 | heavy | 92 | 0.391 |
| test, template 5 | all levels | 108 | 0.000 |

Template 5 prints dates as mm-dd-yyyy, a format the rules were not given. This is a deliberate choice that makes the rules look weaker than a generic date parser would. Comparisons against learned models therefore also report results for template 4 alone.

End to end on the test sample, the same baseline pipeline fed with OCR output instead of printed fields:

| Template 4 | Automation, printed | Automation, from OCR | Sent to review as unreadable | Error rate among auto-posted |
|---|---|---|---|---|
| clean | 0.880 | 0.880 | 0.000 | 0 of about 80 |
| light | 0.880 | 0.880 | 0.000 | 0 of about 80 |
| heavy | 0.880 | 0.467 | 0.315 | 0 of about 43 |

## Consequences

- Extraction errors cost automation, not accuracy: no misread document was auto-posted wrongly in the sample.
- Zero errors in about 43 auto-posted documents allows a true error rate up to about 7 percent. The bootstrap interval of [0, 0] is not a guarantee. The full test split will be read to tighten this.
- The learned layout model has to recover heavy-noise automation on template 4 (0.467 toward 0.88) and read the unseen date format on template 5.
- Results come from synthetic data and one OCR engine.