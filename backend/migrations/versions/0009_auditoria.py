"""Bitácora de cambios administrativos."""

from alembic import op
import sqlalchemy as sa

revision = "0009_auditoria"
down_revision = "0008_carga_inicial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auditoria_cambio",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("accion", sa.String(30), nullable=False),
        sa.Column("recurso", sa.String(20), nullable=False),
        sa.Column("referencia", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer()),
    )


def downgrade():
    op.drop_table("auditoria_cambio")

