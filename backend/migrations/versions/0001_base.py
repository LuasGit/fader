"""Cuentas, sesiones y definiciones de workflow."""

from alembic import op
import sqlalchemy as sa

revision = "0001_base"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "usuario",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(80), nullable=False, unique=True),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.CheckConstraint(
            "rol IN ('cliente', 'encargado', 'tecnico', 'caja', 'administrador')",
            name="usuario_rol_valido",
        ),
    )
    op.create_table(
        "sesion",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "usuario_id", sa.Integer(), sa.ForeignKey("usuario.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("vence_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sesion_usuario_id", "sesion", ["usuario_id"])
    op.create_index("ix_sesion_vence_en", "sesion", ["vence_en"])
    op.create_table(
        "flujoversion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("flujo", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("protegido", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.UniqueConstraint("flujo", "version", name="flujo_version_unica"),
        sa.CheckConstraint("version > 0", name="flujo_version_positiva"),
    )
    op.create_table(
        "flujoproceso",
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("flujoversion.id"), primary_key=True),
        sa.Column("proceso", sa.String(20), primary_key=True),
        sa.Column("descripcion", sa.String(200), nullable=False),
        sa.Column("tipo", sa.String(1), nullable=False),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("pantalla", sa.String(80)),
        sa.Column("procesosiguiente", sa.String(20)),
        sa.ForeignKeyConstraint(
            ["version_id", "procesosiguiente"],
            ["flujoproceso.version_id", "flujoproceso.proceso"],
            name="proceso_siguiente_fk",
        ),
        sa.CheckConstraint(
            "(tipo IN ('I', 'P') AND procesosiguiente IS NOT NULL) OR "
            "(tipo IN ('D', 'F') AND procesosiguiente IS NULL)",
            name="proceso_tipo_y_destino",
        ),
    )
    op.create_table(
        "flujoprocesocondicion",
        sa.Column("version_id", sa.Integer(), primary_key=True),
        sa.Column("proceso", sa.String(20), primary_key=True),
        sa.Column("pregunta", sa.String(200), nullable=False),
        sa.Column("si", sa.String(20), nullable=False),
        sa.Column("no", sa.String(20), nullable=False),
        *[
            sa.ForeignKeyConstraint(
                ["version_id", column],
                ["flujoproceso.version_id", "flujoproceso.proceso"],
                name=f"condicion_{column}_fk",
            )
            for column in ("proceso", "si", "no")
        ],
    )


def downgrade():
    op.drop_table("flujoprocesocondicion")
    op.drop_table("flujoproceso")
    op.drop_table("flujoversion")
    op.drop_table("sesion")
    op.drop_table("usuario")
