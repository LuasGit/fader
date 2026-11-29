"""Flujo protegido de alquiler y liquidación de equipos."""

from alembic import op
import sqlalchemy as sa

revision = "0005_alquiler"
down_revision = "0004_reserva"
branch_labels = None
depends_on = None

STEPS = [
    ("p0", "I", "cliente", "Solicita el alquiler", None, "p1"),
    ("p1", "P", "encargado", "Registra la solicitud y verifica los datos", None, "p2"),
    ("p2", "D", "encargado", "¿Cliente habilitado?", None, None),
    ("p3", "F", "cliente", "Solicitud rechazada", None, None),
    ("p4", "P", "encargado", "Verifica disponibilidad del equipo", None, "p5"),
    ("p5", "D", "encargado", "¿Equipo disponible?", None, None),
    ("p6", "P", "cliente", "Elige otro equipo o fecha", "alternativa_alquiler", "p4"),
    ("p7", "P", "encargado", "Genera contrato y cotización", "contrato_alquiler", "p8"),
    ("p8", "P", "cliente", "Revisa y firma el contrato", "firma_alquiler", "p9"),
    ("p9", "P", "caja", "Cobra la garantía y el alquiler", "cobro_alquiler", "p10"),
    ("p10", "D", "caja", "¿Pago válido?", "decision", None),
    ("p11", "P", "caja", "Emite recibo de pago", None, "p12"),
    ("p12", "P", "tecnico", "Prepara y revisa el equipo", None, "p13"),
    ("p13", "D", "tecnico", "¿Equipo en buen estado?", "decision", None),
    ("p14", "P", "tecnico", "Realiza mantenimiento", "mantenimiento_alquiler", "p12"),
    ("p15", "P", "encargado", "Entrega el equipo y registra la salida", None, "p16"),
    ("p16", "P", "cliente", "Usa el equipo y lo devuelve", None, "p17"),
    ("p17", "P", "encargado", "Recibe el equipo devuelto", None, "p18"),
    ("p18", "P", "tecnico", "Inspecciona el equipo", None, "p19"),
    ("p19", "D", "tecnico", "¿Equipo sin daños?", "decision", None),
    ("p20", "P", "tecnico", "Evalúa y cotiza el daño", "cotizar_danos", "p21"),
    ("p21", "P", "caja", "Liquida la cuenta y determina los cargos aplicables", "liquidar_alquiler", "p22"),
    ("p22", "D", "caja", "¿Cliente paga los cargos?", "cobrar_cargos", None),
    ("p23", "P", "administrador", "Registra la deuda y bloquea al cliente", None, "p25"),
    ("p24", "P", "caja", "Devuelve la garantía", None, "p25"),
    ("p25", "P", "administrador", "Actualiza inventario y archiva el alquiler", None, "p26"),
    ("p26", "F", "administrador", "Alquiler cerrado", None, None),
]
CONDITIONS = [
    ("p2", "¿Cliente habilitado?", "p4", "p3"),
    ("p5", "¿Equipo disponible?", "p7", "p6"),
    ("p10", "¿Pago válido?", "p11", "p9"),
    ("p13", "¿Equipo en buen estado?", "p15", "p14"),
    ("p19", "¿Equipo sin daños?", "p21", "p20"),
    ("p22", "¿Cliente paga los cargos?", "p24", "p23"),
]
VERSION_ID = "(SELECT id FROM flujoversion WHERE flujo = 'alquiler_equipos' AND version = 1)"


def seed(table, columns, rows):
    def literal(value):
        return "NULL" if value is None else "'" + value.replace("'", "''") + "'"

    values = ", ".join("(" + ", ".join([VERSION_ID, *map(literal, row)]) + ")" for row in rows)
    op.execute(sa.text(f"INSERT INTO {table} (version_id, {columns}) VALUES {values}"))


def equipment_check(states):
    op.drop_constraint("equipo_estado_valido", "equipo", type_="check")
    op.create_check_constraint("equipo_estado_valido", "equipo", f"estado IN ({states})")


def upgrade():
    equipment_check("'disponible', 'mantenimiento', 'revision', 'baja'")
    op.create_table(
        "alquiler",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("ticket.id"), primary_key=True),
        sa.Column("equipo_id", sa.Integer(), sa.ForeignKey("equipo.id"), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="solicitado"),
        sa.Column("alquiler_centavos", sa.Integer()),
        sa.Column("garantia_centavos", sa.Integer()),
        sa.Column("recibo", sa.String(30), unique=True),
        sa.Column("con_danos", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dano_centavos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("penalidad_centavos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deuda_centavos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reembolso_centavos", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("desde < hasta", name="alquiler_fechas_validas"),
    )
    op.create_index("ix_alquiler_equipo_id", "alquiler", ["equipo_id"])
    op.execute("""
        INSERT INTO flujoversion (flujo, version, nombre, protegido)
        VALUES ('alquiler_equipos', 1, 'Alquiler de equipos de sonido', true)
    """)
    seed("flujoproceso", "proceso, tipo, rol, descripcion, pantalla, procesosiguiente", STEPS)
    seed("flujoprocesocondicion", "proceso, pregunta, si, no", CONDITIONS)


def downgrade():
    op.drop_table("alquiler")
    op.execute(f"DELETE FROM flujoprocesocondicion WHERE version_id = {VERSION_ID}")
    op.execute(f"DELETE FROM flujoproceso WHERE version_id = {VERSION_ID}")
    op.execute(f"DELETE FROM flujoversion WHERE id = {VERSION_ID}")
    equipment_check("'disponible', 'mantenimiento', 'baja'")

