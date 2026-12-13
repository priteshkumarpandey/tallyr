import pytest

from tallyr_eval import build_truth, join, routing_metrics
from tallyr_eval.baseline import run_baseline
from tallyr_extract import render_invoice
from tallyr_extract.end_to_end import UNREADABLE, run_extracted
from tallyr_extract.ocr import OcrPage, OcrWord
from tallyr_synth import SynthConfig, build_dataset

ITEMS, SPLITS = build_dataset(
    SynthConfig(n_vendors=120, n_items=200, n_purchase_orders=3000)
)
TEST = SPLITS["test"]
TEMPLATE = {vendor.id: vendor.template_id for vendor in TEST.vendors}
SCALE = 150 / 72
SAMPLE = list(range(0, len(TEST.invoices), 7))


def _page(key: int) -> OcrPage:
    invoice = TEST.invoices[key].invoice
    rendered = render_invoice(invoice, TEMPLATE[invoice.vendor_id])
    words = []
    for word in rendered.words:
        x0, y0, x1, y1 = (v * SCALE for v in word.box)
        words.append(OcrWord(text=word.text, box=(x0, y0, x1, y1), confidence=1.0))
    return OcrPage(key=key, words=tuple(words))


PAGES = {key: _page(key) for key in SAMPLE}
BASELINE = run_baseline(TEST, ITEMS, fuzzy_items=True)
RESULT = run_extracted(TEST, ITEMS, PAGES)


def test_there_is_one_row_per_invoice_and_the_sample_is_marked() -> None:
    assert RESULT["invoice_key"].tolist() == list(range(len(TEST.invoices)))
    extracted = RESULT.loc[RESULT["source"] == "extracted", "invoice_key"]
    assert extracted.tolist() == SAMPLE


def test_documents_outside_the_sample_match_the_printed_baseline() -> None:
    printed = RESULT["source"] == "printed"
    columns = ["pred_po_ids", "route", "reasons"]
    assert RESULT.loc[printed, columns].equals(BASELINE.loc[printed, columns])


def test_a_document_with_an_unread_date_goes_to_review_as_unreadable() -> None:
    unseen = [k for k in SAMPLE if TEMPLATE[TEST.invoices[k].invoice.vendor_id] == 5]
    assert unseen
    rows = RESULT.set_index("invoice_key").loc[unseen]
    assert (rows["route"] == "review").all()
    assert all(reasons == (UNREADABLE,) for reasons in rows["reasons"])


def test_readable_documents_get_the_same_decision_as_with_printed_fields() -> None:
    readable = [k for k in SAMPLE if TEMPLATE[TEST.invoices[k].invoice.vendor_id] == 4]
    assert readable
    for key in readable:
        assert RESULT.loc[key, "pred_po_ids"] == BASELINE.loc[key, "pred_po_ids"]
        assert RESULT.loc[key, "reasons"] == BASELINE.loc[key, "reasons"]


def test_an_empty_page_is_unreadable() -> None:
    empty = {SAMPLE[0]: OcrPage(key=SAMPLE[0], words=())}
    result = run_extracted(TEST, ITEMS, empty)
    row = result.set_index("invoice_key").loc[SAMPLE[0]]
    assert row["reasons"] == (UNREADABLE,)
    assert row["route"] == "review"


def test_the_result_joins_with_the_truth_table() -> None:
    joined = join(build_truth(TEST), RESULT)
    metrics = routing_metrics(joined)
    assert 0 < metrics["automation_rate"] < 1
    assert isinstance(metrics["error_rate"], float)
    with pytest.raises(ValueError):
        join(build_truth(TEST), RESULT.iloc[:-1])
