from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tallyr_api.app import create_app
from tallyr_api.models import AuditEntry, ReviewRow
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
FLAGGED = CLEAN.model_copy(update={"bank_account": "0000000000"})


@pytest.fixture
def client(engine: Engine, session: Session) -> TestClient:
    return TestClient(create_app(engine, REFERENCE))


def _submit(client: TestClient, invoice: Invoice, key: str = "k1") -> dict[str, Any]:
    response: Response = client.post(
        "/invoices",
        json=invoice.model_dump(mode="json"),
        headers={"Idempotency-Key": key},
    )
    body: dict[str, Any] = response.json()
    return body


def _review(client: TestClient, invoice_id: int, **body: Any) -> Response:
    response: Response = client.post(f"/invoices/{invoice_id}/review", json=body)
    return response


def test_flagged_invoice_goes_from_upload_to_approval(
    client: TestClient, session: Session
) -> None:
    created = _submit(client, FLAGGED)
    assert created["status"] == "in_review"
    queue = client.get("/reviews/queue").json()
    assert [item["id"] for item in queue] == [created["id"]]

    response = _review(client, created["id"], reviewer="ana", decision="approve")
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert client.get("/reviews/queue").json() == []

    events = session.scalars(select(AuditEntry.event_type).order_by(AuditEntry.seq))
    assert list(events) == ["received", "matched", "routed", "reviewed"]
    assert client.get("/audit/verify").json()["valid"] is True
    stored = session.scalars(select(ReviewRow)).one()
    assert (stored.reviewer, stored.decision) == ("ana", "approve")


def test_reject_sets_the_rejected_status(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    response = _review(client, created["id"], reviewer="ana", decision="reject")
    assert response.json()["status"] == "rejected"


def test_correction_is_stored_for_retraining(
    client: TestClient, session: Session
) -> None:
    created = _submit(client, FLAGGED)
    po = REFERENCE.orders[0].id
    response = _review(
        client,
        created["id"],
        reviewer="ana",
        decision="correct",
        corrected_po_ids=[po],
    )
    assert response.json()["status"] == "approved"
    assert response.json()["po_ids"] == created["po_ids"]
    assert session.scalars(select(ReviewRow)).one().corrected_po_ids == [po]


def test_correct_needs_po_ids(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    response = _review(client, created["id"], reviewer="ana", decision="correct")
    assert response.status_code == 422


def test_approve_must_not_carry_po_ids(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    response = _review(
        client,
        created["id"],
        reviewer="ana",
        decision="approve",
        corrected_po_ids=["PO-1"],
    )
    assert response.status_code == 422


def test_correction_with_an_unknown_po_is_rejected(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    response = _review(
        client,
        created["id"],
        reviewer="ana",
        decision="correct",
        corrected_po_ids=["PO-NOPE"],
    )
    assert response.status_code == 422


def test_an_auto_posted_invoice_cannot_be_reviewed(client: TestClient) -> None:
    created = _submit(client, CLEAN)
    assert created["status"] == "auto_posted"
    response = _review(client, created["id"], reviewer="ana", decision="approve")
    assert response.status_code == 409


def test_a_second_review_is_refused(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    _review(client, created["id"], reviewer="ana", decision="reject")
    response = _review(client, created["id"], reviewer="bo", decision="approve")
    assert response.status_code == 409


def test_reviewing_an_unknown_invoice_is_not_found(client: TestClient) -> None:
    response = _review(client, 999, reviewer="ana", decision="approve")
    assert response.status_code == 404


def test_reviewer_name_is_required(client: TestClient) -> None:
    created = _submit(client, FLAGGED)
    response = _review(client, created["id"], decision="approve")
    assert response.status_code == 422
