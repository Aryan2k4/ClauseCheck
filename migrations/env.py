from alembic import context
from sqlalchemy import create_engine

from clausecheck.config import Settings
from clausecheck.schema_v1 import meta


def migrate(conn):
    context.configure(
        connection=conn,
        target_metadata=meta,
        compare_type=True,
        version_table_schema=conn.dialect.default_schema_name
        if conn.dialect.name == "postgresql"
        else None,
    )
    with context.begin_transaction():
        context.run_migrations()


conn = context.config.attributes.get("connection")
if conn is not None:
    migrate(conn)
else:
    with create_engine(Settings.read().db_url).begin() as db:
        migrate(db)
