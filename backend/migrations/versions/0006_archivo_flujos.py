"""Permite archivar definiciones sin modificar sus tickets."""

from alembic import op
import sqlalchemy as sa

revision = "0006_archivo_flujos"
down_revision = "0005_alquiler"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("flujoversion", sa.Column(
        "archivado", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))


def downgrade():
    op.drop_column("flujoversion", "archivado")

