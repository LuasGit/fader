"""Lectura de avisos de tareas por cuenta."""

from alembic import op
import sqlalchemy as sa

revision = "0007_avisos"
down_revision = "0006_archivo_flujos"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "aviso_leido",
        sa.Column("tarea_id", sa.Integer(), sa.ForeignKey("tarea.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("leido_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("aviso_leido")

