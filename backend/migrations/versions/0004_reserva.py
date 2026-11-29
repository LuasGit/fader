"""Reservas de equipos por fechas y flujo protegido de eventos."""

from alembic import op
import sqlalchemy as sa

revision = "0004_reserva"
down_revision = "0003_mantenimiento"
branch_labels = None
depends_on = None

STEPS = [
    ("p0", "I", "cliente", "Pide cotización para un evento", None, "p1"),
    ("p1", "P", "encargado", "Revisa el evento y los equipos pedidos", None, "p2"),
    ("p2", "D", "encargado", "¿Equipos disponibles?", None, None),
    ("p3", "P", "cliente", "Propone otra fecha", "nueva_fecha_evento", "p1"),
    ("p4", "P", "encargado", "Envía cotización detallada", "cotizar_evento", "p5"),
    ("p5", "P", "cliente", "Revisa y responde a la cotización", "responder_cotizacion", "p6"),
    ("p6", "D", "encargado", "¿Cliente aceptó?", None, None),
    ("p7", "F", "cliente", "Cotización rechazada", None, None),
    ("p8", "P", "caja", "Cobra anticipo del 50 %", "registrar_anticipo", "p9"),
    ("p9", "D", "caja", "¿Anticipo pagado?", "decision", None),
    ("p10", "P", "encargado", "Libera equipos y anula la reserva", None, "p11"),
    ("p11", "F", "cliente", "Reserva anulada", None, None),
    ("p12", "P", "caja", "Emite recibo del anticipo", None, "p13"),
    ("p13", "P", "encargado", "Confirma la reserva y bloquea los equipos", None, "p14"),
    ("p14", "P", "cliente", "Recibe confirmación", None, "p15"),
    ("p15", "F", "cliente", "Reserva confirmada", None, None),
]
CONDITIONS = [
    ("p2", STEPS[2][3], "p4", "p3"),
    ("p6", STEPS[6][3], "p8", "p7"),
    ("p9", STEPS[9][3], "p12", "p10"),
]
VERSION_ID = "(SELECT id FROM flujoversion WHERE flujo = 'reserva_evento' AND version = 1)"


def seed(table, columns, rows):
    def literal(value):
        return "NULL" if value is None else "'" + value.replace("'", "''") + "'"

    values = ", ".join("(" + ", ".join([VERSION_ID, *map(literal, row)]) + ")" for row in rows)
    op.execute(sa.text(f"INSERT INTO {table} (version_id, {columns}) VALUES {values}"))


def upgrade():
    op.create_table(
        "reserva",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("ticket.id"), primary_key=True),
        sa.Column("evento", sa.String(500), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="solicitada"),
        sa.Column("retenida_hasta", sa.DateTime(timezone=True)),
        sa.Column("total_centavos", sa.Integer()),
        sa.Column("detalle", sa.String(500)),
        sa.Column("monto_centavos", sa.Integer()),
        sa.Column("referencia", sa.String(120)),
        sa.Column("recibo", sa.String(30), unique=True),
        sa.CheckConstraint("desde < hasta", name="reserva_fechas_validas"),
    )
    op.create_table(
        "reserva_equipo",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("reserva.ticket_id"), primary_key=True),
        sa.Column("equipo_id", sa.Integer(), sa.ForeignKey("equipo.id"), primary_key=True),
    )
    op.create_index("ix_reserva_equipo_equipo_id", "reserva_equipo", ["equipo_id"])
    op.execute("""
        INSERT INTO flujoversion (flujo, version, nombre, protegido)
        VALUES ('reserva_evento', 1, 'Reserva de equipos para un evento', true)
    """)
    seed("flujoproceso", "proceso, tipo, rol, descripcion, pantalla, procesosiguiente", STEPS)
    seed("flujoprocesocondicion", "proceso, pregunta, si, no", CONDITIONS)


def downgrade():
    op.drop_table("reserva_equipo")
    op.drop_table("reserva")
    op.execute(f"DELETE FROM flujoprocesocondicion WHERE version_id = {VERSION_ID}")
    op.execute(f"DELETE FROM flujoproceso WHERE version_id = {VERSION_ID}")
    op.execute(f"DELETE FROM flujoversion WHERE id = {VERSION_ID}")

