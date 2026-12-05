import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

TEST_DB = "tallyr_test"
BASE_URL = os.environ.get(
    "TEST_DB_BASE_URL", "postgresql+psycopg://tallyr:tallyr@localhost:5433"
)
ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    admin = create_engine(f"{BASE_URL}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        query = text("SELECT 1 FROM pg_database WHERE datname = :name")
        if not conn.execute(query, {"name": TEST_DB}).scalar():
            conn.execute(text(f"CREATE DATABASE {TEST_DB}"))
    admin.dispose()
    url = f"{BASE_URL}/{TEST_DB}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE audit_log, reviews, invoices RESTART IDENTITY CASCADE")
        )
    with Session(engine) as session:
        yield session
