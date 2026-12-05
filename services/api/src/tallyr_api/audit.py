import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from tallyr_api.models import AuditEntry

GENESIS = "0" * 64
_LOCK_KEY = 7_311_001


def _digest(
    prev_hash: str,
    created_at: datetime,
    event_type: str,
    invoice_id: int | None,
    payload: dict[str, Any],
) -> str:
    body = json.dumps(
        [created_at.astimezone(UTC).isoformat(), event_type, invoice_id, payload],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256((prev_hash + body).encode()).hexdigest()


def append(
    session: Session,
    event_type: str,
    invoice_id: int | None,
    payload: dict[str, Any],
) -> AuditEntry:
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    last = session.scalars(
        select(AuditEntry).order_by(AuditEntry.seq.desc()).limit(1)
    ).first()
    prev_hash = last.hash if last else GENESIS
    now = datetime.now(UTC)
    entry = AuditEntry(
        created_at=now,
        event_type=event_type,
        invoice_id=invoice_id,
        payload=payload,
        prev_hash=prev_hash,
        hash=_digest(prev_hash, now, event_type, invoice_id, payload),
    )
    session.add(entry)
    session.flush()
    return entry


def verify_chain(session: Session) -> int | None:
    expected = GENESIS
    for entry in session.scalars(select(AuditEntry).order_by(AuditEntry.seq)):
        good = _digest(
            entry.prev_hash,
            entry.created_at,
            entry.event_type,
            entry.invoice_id,
            entry.payload,
        )
        if entry.prev_hash != expected or entry.hash != good:
            return entry.seq
        expected = entry.hash
    return None
