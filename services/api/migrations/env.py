from alembic import context
from sqlalchemy import create_engine

from tallyr_api.db import database_url
from tallyr_api.models import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or database_url()
engine = create_engine(url)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
