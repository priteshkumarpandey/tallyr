import threading
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tallyr_api import audit
from tallyr_api.models import InvoiceRow, ReviewRow
from tallyr_api.reference import Reference
from tallyr_core import Invoice
from tallyr_eval.baseline import BaselinePipeline


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    vendor_id: str | None
    po_ids: list[str]
    reasons: list[str]


class ReviewIn(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    decision: Literal["approve", "reject", "correct"]
    corrected_po_ids: list[str] | None = None

    @model_validator(mode="after")
    def _corrections_match_decision(self) -> Self:
        if (self.decision == "correct") != bool(self.corrected_po_ids):
            raise ValueError("corrected_po_ids is required for correct only")
        return self


class ChainStatus(BaseModel):
    valid: bool
    first_broken_seq: int | None


def create_app(engine: Engine, reference: Reference) -> FastAPI:
    pipeline = BaselinePipeline(
        reference.vendors,
        reference.orders,
        reference.receipts,
        reference.items,
        fuzzy_items=True,
    )
    order_ids = {order.id for order in reference.orders}
    lock = threading.Lock()
    with Session(engine) as session:
        for row in session.scalars(select(InvoiceRow).order_by(InvoiceRow.id)):
            pipeline.process(Invoice.model_validate(row.invoice))

    app = FastAPI(title="Tallyr")

    @app.post("/invoices", status_code=201)
    def ingest(
        invoice: Invoice,
        response: Response,
        idempotency_key: Annotated[str, Header(min_length=1, max_length=200)],
    ) -> InvoiceOut:
        with lock, Session(engine) as session:
            query = select(InvoiceRow).where(
                InvoiceRow.idempotency_key == idempotency_key
            )
            existing = session.scalars(query).first()
            if existing:
                response.status_code = 200
                return InvoiceOut.model_validate(existing)
            decision = pipeline.process(invoice)
            row = InvoiceRow(
                idempotency_key=idempotency_key,
                invoice=invoice.model_dump(mode="json"),
                status="auto_posted" if decision.route == "auto" else "in_review",
                vendor_id=decision.vendor_id,
                po_ids=list(decision.po_ids),
                reasons=list(decision.reasons),
            )
            session.add(row)
            session.flush()
            audit.append(
                session,
                "received",
                row.id,
                {"idempotency_key": idempotency_key, "invoice": row.invoice},
            )
            audit.append(
                session,
                "matched",
                row.id,
                {"vendor_id": row.vendor_id, "po_ids": row.po_ids},
            )
            audit.append(
                session,
                "routed",
                row.id,
                {"route": decision.route, "reasons": row.reasons, "status": row.status},
            )
            session.commit()
            return InvoiceOut.model_validate(row)

    @app.get("/invoices/{invoice_id}")
    def get_invoice(invoice_id: int) -> InvoiceOut:
        with Session(engine) as session:
            row = session.get(InvoiceRow, invoice_id)
            if row is None:
                raise HTTPException(status_code=404, detail="invoice not found")
            return InvoiceOut.model_validate(row)

    @app.get("/reviews/queue")
    def queue() -> list[InvoiceOut]:
        with Session(engine) as session:
            rows = session.scalars(
                select(InvoiceRow)
                .where(InvoiceRow.status == "in_review")
                .order_by(InvoiceRow.id)
            )
            return [InvoiceOut.model_validate(row) for row in rows]

    @app.post("/invoices/{invoice_id}/review")
    def review(invoice_id: int, body: ReviewIn) -> InvoiceOut:
        unknown = [po for po in body.corrected_po_ids or [] if po not in order_ids]
        if unknown:
            raise HTTPException(status_code=422, detail=f"unknown POs: {unknown}")
        with lock, Session(engine) as session:
            row = session.get(InvoiceRow, invoice_id, with_for_update=True)
            if row is None:
                raise HTTPException(status_code=404, detail="invoice not found")
            if row.status != "in_review":
                raise HTTPException(status_code=409, detail="invoice is not in review")
            row.status = "rejected" if body.decision == "reject" else "approved"
            session.add(
                ReviewRow(
                    invoice_id=row.id,
                    reviewer=body.reviewer,
                    decision=body.decision,
                    corrected_po_ids=body.corrected_po_ids,
                    created_at=datetime.now(UTC),
                )
            )
            audit.append(
                session,
                "reviewed",
                row.id,
                {
                    "reviewer": body.reviewer,
                    "decision": body.decision,
                    "corrected_po_ids": body.corrected_po_ids,
                    "status": row.status,
                },
            )
            session.commit()
            return InvoiceOut.model_validate(row)

    @app.get("/audit/verify")
    def verify() -> ChainStatus:
        with Session(engine) as session:
            broken = audit.verify_chain(session)
        return ChainStatus(valid=broken is None, first_broken_seq=broken)

    return app
