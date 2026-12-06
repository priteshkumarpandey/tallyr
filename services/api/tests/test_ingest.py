import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from tallyr_api.app import create_app
from tallyr_api.models import AuditEntry, InvoiceRow
from tallyr_api.reference import Reference
from tallyr_core import Invoice
from tallyr_synth import SynthConfig, build_dataset

CONFIG = SynthConfig(n_vendors=20, n_items=100, n_purchase_orders=500)
ITEMS, SPLITS = build_dataset(CONFIG)
TEST = SPLITS["test"]
REFERENCE = Reference(
    vendors=list(TEST.vendors),
    orders=list(TEST.orders),
    receipts=list(TEST.receipts),
    items=ITEMS,
)
CLEAN = next(
    x.invoice
    for x in TEST.invoices
    if x.problem is None and x.invoice.po_number is not None
)


@pytest.fixture
def client(engine: Engine, session: Session) -> TestClient:
    return TestClient(create_app(engine, REFERENCE))


def _post(client: TestClient, invoice: Invoice, key: str) -> Response:
    response: Response = client.post(
        "/invoices",
        json=invoice.model_dump(mode="json"),
        headers={"Idempotency-Key": key},
    )
    return response


def test_clean_invoice_is_auto_posted(client: TestClient) -> None:
    response = _post(client, CLEAN, "k1")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "auto_posted"
    assert body["reasons"] == []
    assert body["po_ids"]


def test_same_key_returns_the_first_result(
    client: TestClient, session: Session
) -> None:
    first = _post(client, CLEAN, "k1")
    second = _post(client, CLEAN, "k1")
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json()
    assert session.scalar(select(func.count()).select_from(InvoiceRow)) == 1
    assert session.scalar(select(func.count()).select_from(AuditEntry)) == 3


def test_same_content_with_a_new_key_is_a_duplicate(client: TestClient) -> None:
    _post(client, CLEAN, "k1")
    body = _post(client, CLEAN, "k2").json()
    assert body["status"] == "in_review"
    assert "exact_duplicate" in body["reasons"]


def test_changed_bank_account_goes_to_review(client: TestClient) -> None:
    changed = CLEAN.model_copy(update={"bank_account": "0000000000"})
    body = _post(client, changed, "k1").json()
    assert body["status"] == "in_review"
    assert "bank_change" in body["reasons"]


def test_missing_key_is_rejected(client: TestClient) -> None:
    response = client.post("/invoices", json=CLEAN.model_dump(mode="json"))
    assert response.status_code == 422


def test_audit_records_each_step_and_the_chain_verifies(
    client: TestClient, session: Session
) -> None:
    _post(client, CLEAN, "k1")
    events = session.scalars(select(AuditEntry.event_type).order_by(AuditEntry.seq))
    assert list(events) == ["received", "matched", "routed"]
    assert client.get("/audit/verify").json() == {
        "valid": True,
        "first_broken_seq": None,
    }


def test_a_restart_rebuilds_duplicate_state(engine: Engine, session: Session) -> None:
    _post(TestClient(create_app(engine, REFERENCE)), CLEAN, "k1")
    restarted = TestClient(create_app(engine, REFERENCE))
    body = _post(restarted, CLEAN, "k2").json()
    assert "exact_duplicate" in body["reasons"]


def test_an_invoice_can_be_read_back(client: TestClient) -> None:
    created = _post(client, CLEAN, "k1").json()
    assert client.get(f"/invoices/{created['id']}").json() == created


def test_unknown_invoice_is_not_found(client: TestClient) -> None:
    assert client.get("/invoices/999").status_code == 404
