import os

from sqlalchemy import Engine, create_engine

DEFAULT_URL = "postgresql+psycopg://tallyr:tallyr@localhost:5433/tallyr"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or database_url())
