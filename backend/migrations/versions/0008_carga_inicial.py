"""Registro de cargas iniciales para evitar duplicados."""

from alembic import op
import sqlalchemy as sa

revision = "0008_carga_inicial"
down_revision = "0007_avisos"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "carga_inicial",
        sa.Column("codigo", sa.String(80), primary_key=True),
        sa.Column("aplicada_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("carga_inicial")

