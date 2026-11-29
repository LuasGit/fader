"""Tickets y tareas, con la definición protegida de registro de cliente."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_registro"
down_revision = "0001_base"
branch_labels = None
depends_on = None

# Fotografía de la primera versión de F4.
STEPS = [
    ("p0", "I", "cliente", "Solicita registrarse para alquilar", None, "p1"),
    ("p1", "P", "cliente", "Presenta CI y completa el formulario", "solicitud_cliente", "p2"),
    ("p2", "P", "encargado", "Revisa los documentos", None, "p3"),
    ("p3", "D", "encargado", "¿Documentos completos?", "decision", None),
    ("p4", "P", "cliente", "Completa los documentos faltantes", "subsanar_documentos", "p2"),
    ("p5", "P", "encargado", "Consulta la lista de morosos", None, "p6"),
    ("p6", "D", "encargado", "¿Figura como moroso?", "decision", None),
    ("p7", "P", "administrador", "Evalúa el caso del cliente", None, "p8"),
    ("p8", "D", "administrador", "¿Autoriza con garantía extra?", "decision", None),
    ("p9", "P", "encargado", "Registra al cliente", None, "p10"),
    ("p10", "P", "encargado", "Genera el código de cliente", None, "p11"),
    ("p11", "P", "cliente", "Recibe su código", None, "p12"),
    ("p12", "F", "cliente", "Cliente registrado", None, None),
    ("p13", "F", "administrador", "Cliente rechazado", None, None),
]


def upgrade():
    op.create_table(
        "ticket",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("flujoversion.id"), nullable=False),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True)),
        sa.Column("resultado", sa.String(200)),
    )
    op.create_table(
        "tarea",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("ticket.id"), nullable=False),
        sa.Column("proceso", sa.String(20), nullable=False),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("asignado_id", sa.Integer(), sa.ForeignKey("usuario.id")),
        sa.Column("creada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atendida", sa.DateTime(timezone=True)),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("usuario.id")),
        sa.Column("destino", sa.String(20)),
        sa.Column("datos", JSONB()),
    )
    op.create_index("ix_tarea_ticket_id", "tarea", ["ticket_id"])
    op.create_index(
        "uq_tarea_ticket_pendiente", "tarea", ["ticket_id"], unique=True,
        postgresql_where=sa.text("atendida IS NULL"),
    )
    op.create_table(
        "cliente_registrado",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("ticket.id"), primary_key=True),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("ci", sa.String(30), nullable=False),
        sa.Column("garantia_extra", sa.Boolean(), nullable=False),
        sa.Column("codigo", sa.String(30), unique=True),
    )

    # INSERT en bloque para que los destinos, incluidos los ciclos, existan
    # al comprobar PostgreSQL las referencias de cada sentencia.
    op.execute(sa.text("""
        INSERT INTO flujoversion (flujo, version, nombre, protegido)
        VALUES ('registro_cliente', 1, 'Registro y verificación de cliente', true)
    """))
    ids = "(SELECT id FROM flujoversion WHERE flujo = 'registro_cliente' AND version = 1)"
    values = []
    for row in STEPS:
        literals = ", ".join(
            "NULL" if value is None else "'" + value.replace("'", "''") + "'" for value in row
        )
        values.append(f"({ids}, {literals})")
    op.execute(sa.text(
        "INSERT INTO flujoproceso "
        "(version_id, proceso, tipo, rol, descripcion, pantalla, procesosiguiente) VALUES "
        + ", ".join(values)
    ))
    op.execute(sa.text(f"""
        INSERT INTO flujoprocesocondicion (version_id, proceso, pregunta, si, no)
        VALUES
            ({ids}, 'p3', '¿Documentos completos?', 'p5', 'p4'),
            ({ids}, 'p6', '¿Figura como moroso?', 'p7', 'p9'),
            ({ids}, 'p8', '¿Autoriza con garantía extra?', 'p9', 'p13')
    """))


def downgrade():
    op.drop_table("cliente_registrado")
    op.drop_table("tarea")
    op.drop_table("ticket")
    version = "SELECT id FROM flujoversion WHERE flujo = 'registro_cliente' AND version = 1"
    op.execute(sa.text(f"DELETE FROM flujoprocesocondicion WHERE version_id IN ({version})"))
    op.execute(sa.text(f"DELETE FROM flujoproceso WHERE version_id IN ({version})"))
    op.execute(sa.text(f"DELETE FROM flujoversion WHERE id IN ({version})"))

