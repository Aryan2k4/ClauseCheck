"""Add the campus tables alongside any original standalone catalogue."""

from alembic import op

from clausecheck.schema_v1 import meta

revision = "0001_campus"
down_revision = None


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for table in meta.sorted_tables:
        table.create(connection)


def downgrade() -> None:
    for table in reversed(meta.sorted_tables):
        table.drop(op.get_bind())
