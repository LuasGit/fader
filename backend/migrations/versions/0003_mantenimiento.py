"""Inventario, incidencias y flujo protegido de mantenimiento."""

from alembic import op
import sqlalchemy as sa

revision = "0003_mantenimiento"
down_revision = "0002_registro"
branch_labels = None
depends_on = None

STEPS = [
    ("p0", "I", "encargado", "Detecta equipo con falla", None, "p1"),
    ("p1", "P", "encargado", "Registra la falla y retira el equipo", "registrar_falla", "p2"),
    ("p2", "P", "tecnico", "Diagnostica la falla", "diagnosticar_falla", "p3"),
    ("p3", "D", "tecnico", "¿La falla tiene reparación?", "decision", None),
    ("p4", "P", "tecnico", "Cotiza repuestos y mano de obra", "cotizar_reparacion", "p5"),
    ("p5", "D", "administrador", "¿Aprueba el gasto?", "decision", None),
    ("p6", "P", "tecnico", "Repara el equipo", "registrar_reparacion", "p7"),
    ("p7", "P", "tecnico", "Prueba el equipo reparado", "registrar_prueba", "p8"),
    ("p8", "D", "tecnico", "¿Prueba superada?", "decision", None),
    ("p9", "P", "encargado", "Reingresa el equipo al inventario", None, "p10"),
    ("p10", "F", "encargado", "Equipo disponible", None, None),
    ("p11", "P", "administrador", "Autoriza la baja del equipo", "autorizar_baja", "p12"),
    ("p12", "P", "administrador", "Registra la baja y actualiza inventario", None, "p13"),
    ("p13", "F", "administrador", "Equipo dado de baja", None, None),
]
CONDITIONS = [
    ("p3", STEPS[3][3], "p4", "p11"),
    ("p5", STEPS[5][3], "p6", "p11"),
    ("p8", STEPS[8][3], "p9", "p6"),
]


def upgrade():
    op.alter_column("ticket", "cliente_id", new_column_name="iniciador_id")
    op.create_table(
        "equipo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(40), nullable=False, unique=True),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="disponible"),
        sa.CheckConstraint(
            "estado IN ('disponible', 'mantenimiento', 'baja')", name="equipo_estado_valido",
        ),
    )
    op.create_table(
        "mantenimiento",
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("ticket.id"), primary_key=True),
        sa.Column("equipo_id", sa.Integer(), sa.ForeignKey("equipo.id"), nullable=False),
    )

    version = sa.table("flujoversion", sa.column("id", sa.Integer), sa.column("flujo", sa.String),
                       sa.column("version", sa.Integer), sa.column("nombre", sa.String),
                       sa.column("protegido", sa.Boolean))
    # El identificador se resuelve también cuando Alembic genera SQL sin conexión.
    op.execute(version.insert().values(
        flujo="mantenimiento_equipo", version=1, nombre="Mantenimiento y reparación de equipos",
        protegido=True,
    ).compile(compile_kwargs={"literal_binds": True}).string)
    key = sa.select(version.c.id).where(
        version.c.flujo == "mantenimiento_equipo", version.c.version == 1,
    ).scalar_subquery()
    bulk_seed("flujoproceso",
              ("proceso", "tipo", "rol", "descripcion", "pantalla", "procesosiguiente"), STEPS, key)
    bulk_seed("flujoprocesocondicion", ("proceso", "pregunta", "si", "no"), CONDITIONS, key)


def bulk_seed(name, columns, rows, version_id):
    table = sa.table(name, sa.column("version_id", sa.Integer),
                     *(sa.column(name, sa.String) for name in columns))
    # Los destinos del mismo flujo, incluidos los retornos, se insertan juntos.
    statement = table.insert().values([(version_id, *row) for row in rows])
    op.execute(statement.compile(compile_kwargs={"literal_binds": True}).string)


def downgrade():
    op.drop_table("mantenimiento")
    op.drop_table("equipo")
    op.alter_column("ticket", "iniciador_id", new_column_name="cliente_id")
    key = "SELECT id FROM flujoversion WHERE flujo = 'mantenimiento_equipo' AND version = 1"
    op.execute(f"DELETE FROM flujoprocesocondicion WHERE version_id IN ({key})")
    op.execute(f"DELETE FROM flujoproceso WHERE version_id IN ({key})")
    op.execute(f"DELETE FROM flujoversion WHERE id IN ({key})")

