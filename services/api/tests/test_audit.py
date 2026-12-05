from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from tallyr_api.audit import GENESIS, append, verify_chain
from tallyr_api.models import AuditEntry


def _fill(session: Session, n: int) -> None:
    for i in range(n):
        append(session, "received", None, {"n": i})
    session.commit()


def test_first_entry_links_to_the_genesis_hash(session: Session) -> None:
    assert append(session, "received", None, {"a": 1}).prev_hash == GENESIS


def test_each_entry_links_to_the_previous_hash(session: Session) -> None:
    _fill(session, 4)
    entries = session.scalars(select(AuditEntry).order_by(AuditEntry.seq)).all()
    assert [e.prev_hash for e in entries[1:]] == [e.hash for e in entries[:-1]]


def test_an_untouched_chain_verifies(session: Session) -> None:
    assert verify_chain(session) is None
    _fill(session, 5)
    assert verify_chain(session) is None


def test_editing_a_payload_is_detected(session: Session) -> None:
    _fill(session, 5)
    session.execute(
        text("UPDATE audit_log SET payload = CAST(:p AS jsonb) WHERE seq = 2"),
        {"p": '{"n": 99}'},
    )
    session.commit()
    assert verify_chain(session) == 2


def test_deleting_an_entry_is_detected(session: Session) -> None:
    _fill(session, 5)
    session.execute(text("DELETE FROM audit_log WHERE seq = 2"))
    session.commit()
    assert verify_chain(session) == 3


def test_concurrent_appends_keep_one_chain(engine: Engine, session: Session) -> None:
    def work(_: int) -> None:
        with Session(engine) as own:
            for i in range(10):
                append(own, "received", None, {"i": i})
                own.commit()

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(work, range(4)))
    assert session.scalar(select(func.count()).select_from(AuditEntry)) == 40
    assert verify_chain(session) is None
