import threading
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tallyr_api import audit
from tallyr_api.models import InvoiceRow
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

    @app.get("/audit/verify")
    def verify() -> ChainStatus:
        with Session(engine) as session:
            broken = audit.verify_chain(session)
        return ChainStatus(valid=broken is None, first_broken_seq=broken)

    return app
