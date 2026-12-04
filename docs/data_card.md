# Data card: Tallyr synthetic procure-to-pay world

Status: draft, written before the generator exists.

## Purpose

Provide invoices, purchase orders and goods receipts with exact ground truth, so extraction, matching and anomaly detection can be measured honestly. All results in this project come from this data, not from real accounts payable (AP) systems.

## Scale (defaults, configurable)

| Entity | Count |
|---|---|
| Vendors | 400 |
| Catalog items | 1,500 |
| Purchase orders | 19,000 |
| Invoices | about 20,600 (clean invoices measured at about 1.03 per PO, plus duplicates) |

Currency: USD only. Multi-currency is out of scope for now.

## Entities

- **Vendor:** id, legal name, name variants, bank account, payment terms, invoice template id.
- **Purchase order (PO):** id, vendor, date, lines (item, quantity, agreed unit price).
- **Goods receipt (GRN):** id, PO, received date, received quantity per line, possibly partial.
- **Invoice:** the `tallyr_core` schema, plus ground-truth links to its PO and GRN.

## Clean cases

- One invoice matches one PO that was fully received.
- Partial deliveries: several invoices against one PO.
- Multi-PO invoices: one invoice covering two POs from the same vendor.
- Tolerances: price and quantity differences within a configured percent still match.

## Injected problems

| Label | Description |
|---|---|
| price_mismatch | Unit price above the PO price beyond tolerance |
| quantity_mismatch | Invoiced quantity above received quantity |
| missing_grn | Invoice with no goods receipt |
| exact_duplicate | Same invoice submitted twice |
| near_duplicate | Same invoice with a changed number or date format |
| bank_change | Bank account differs from the vendor's history |
| vendor_name_variant | Valid vendor written with a different spelling |

Target rates: about 85% of invoices are clean and 15% carry a problem, with each type between 1% and 3%. These are assumptions, not measurements of real AP data.
Rates apply to the number of clean invoices. Price, quantity, bank and name problems rewrite an existing invoice. Duplicates add a new invoice, and `missing_grn` invoices are created for purchase orders that were never received. Because of the added rows, about 14.2% of the final invoices carry a problem. Price errors are 5% to 30%, quantity errors 5% to 50%, so subtle errors under 5% are not covered.

## Splits

- Whole vendors are assigned to one split: 70% train, 15% validation, 15% test, using a seeded shuffle. Purchase orders, receipts and invoices follow their vendor.
- Train and validation vendors use templates 0 to 3, and test vendors use templates 4 and 5. A vendor keeps its template if it is allowed in its split, and otherwise gets a seeded random one, so template ids are reassigned for some vendors.
- `near_duplicate` is held out: it appears in the test split only, and the originals of removed near-duplicates stay in train and validation as ordinary invoices.

## Rendering (later phase)

- 6 invoice templates: 4 for training, 2 held out.
- Scan noise levels: clean, light, heavy.

## Hard variants

`validation_hard` and `test_hard` copy the validation and test splits and make the printed invoice fields noisier: 60% of PO references are dropped, 10% of the remaining ones get a one-character typo, 20% of invoices get a typo in the vendor name and 20% get a typo in one line description. Vendors, orders, receipts and all labels are unchanged, so the same truth table scores both versions. Noise is applied to each invoice independently, so a duplicate can differ from its original in the noisy fields. Develop on `validation_hard`, and report `test_hard` once.

## Storage

The dataset is written as JSON Lines, one folder per split (`train`, `validation`, `test`) with `vendors`, `orders`, `receipts` and `invoices` files, plus a top-level `items.jsonl`. Files are byte-identical for the same seed and config. Regenerate them with:

    uv run python -m tallyr_synth --config configs/synth_default.yaml

## Known limitations

- Rates, price distributions and vendor behavior are invented. Real AP data is messier and its problem rates vary by company.
- Templates are a small, hand-made sample of real invoice layouts.
- A detector can learn the generator's habits instead of real fraud patterns. The held-out types, unseen templates and per-type reporting reduce this risk but do not remove it.
- Single currency, single company, no taxes or freight lines.
- `missing_grn` invoice numbers start at 9001 per vendor, which a model could exploit. Features must avoid invoice number magnitude until the leakage audit.
- Vendor name variants and typos are simple, so vendor resolution is 100% for the rule baseline. Real vendor names are harder.