from tallyr_eval import build_truth, join
from tallyr_eval.baseline import run_baseline
from tallyr_synth import Problem, SynthConfig, build_dataset

CONFIG = SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
ITEMS, SPLITS = build_dataset(CONFIG)
TEST = SPLITS["test"]
PREDICTIONS = run_baseline(TEST, ITEMS)
JOINED = join(build_truth(TEST), PREDICTIONS)


def test_predictions_cover_every_invoice_once() -> None:
    assert PREDICTIONS["invoice_key"].tolist() == list(range(len(TEST.invoices)))
    assert len(JOINED) == len(TEST.invoices)


def test_vendors_are_resolved_without_the_answer_key() -> None:
    assert (JOINED["pred_vendor_id"] == JOINED["vendor_id"]).all()


def test_route_follows_the_reasons() -> None:
    auto = JOINED["route"] == "auto"
    assert (auto == (JOINED["reasons"].map(len) == 0)).all()
    assert (JOINED["flagged"] == ~auto).all()


def test_bank_changes_and_exact_duplicates_are_always_flagged() -> None:
    certain = [
        (Problem.BANK_CHANGE, "bank_change"),
        (Problem.EXACT_DUPLICATE, "exact_duplicate"),
    ]
    for problem, reason in certain:
        rows = JOINED[JOINED["problem"] == problem.value]
        assert len(rows) > 0
        assert all(reason in reasons for reasons in rows["reasons"])
