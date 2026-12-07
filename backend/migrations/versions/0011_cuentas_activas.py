"""Permite desactivar cuentas conservando sus referencias."""

from alembic import op
import sqlalchemy as sa

revision = "0011_cuentas_activas"
down_revision = "0010_pantallas"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("usuario", sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade():
    op.drop_column("usuario", "activo")
