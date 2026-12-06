"""Nombra todas las pantallas y registra su modo de presentación."""

from alembic import op
import sqlalchemy as sa

revision = "0010_pantallas"
down_revision = "0009_auditoria"
branch_labels = None
depends_on = None

MODE_CHECK = """
(tipo = 'I' AND modo_pantalla = 'inicio') OR
(tipo = 'F' AND modo_pantalla = 'fin') OR
(tipo IN ('P', 'D') AND modo_pantalla IN ('confirmacion', 'formulario'))
"""


def upgrade():
    op.add_column("flujoproceso", sa.Column("modo_pantalla", sa.String(16)))
    op.execute("""
        UPDATE flujoproceso
        SET modo_pantalla = CASE
            WHEN tipo = 'I' THEN 'inicio'
            WHEN tipo = 'F' THEN 'fin'
            WHEN pantalla IS NULL OR btrim(pantalla) = '' OR pantalla = 'confirmacion'
                THEN 'confirmacion'
            ELSE 'formulario'
        END
    """)
    op.execute("""
        UPDATE flujoproceso
        SET pantalla = CASE tipo WHEN 'I' THEN 'inicio' WHEN 'F' THEN 'fin' ELSE 'confirmar' END
            || '_' || proceso || '_' ||
            left(btrim(regexp_replace(translate(lower(descripcion), 'áéíóúüñ', 'aeiouun'),
                 '[^a-z0-9]+', '_', 'g'), '_'), 42)
        WHERE pantalla IS NULL OR btrim(pantalla) = ''
    """)
    op.alter_column("flujoproceso", "pantalla", nullable=False)
    op.alter_column("flujoproceso", "modo_pantalla", nullable=False)
    op.create_check_constraint("proceso_pantalla_no_vacia", "flujoproceso", "btrim(pantalla) <> ''")
    op.create_check_constraint("proceso_modo_pantalla_valido", "flujoproceso", MODE_CHECK)


def downgrade():
    op.drop_constraint("proceso_modo_pantalla_valido", "flujoproceso", type_="check")
    op.drop_constraint("proceso_pantalla_no_vacia", "flujoproceso", type_="check")
    op.alter_column("flujoproceso", "pantalla", nullable=True)
    op.execute("""
        UPDATE flujoproceso SET pantalla = NULL
        WHERE modo_pantalla IN ('inicio', 'fin', 'confirmacion')
          AND pantalla ~ '^(inicio|fin|confirmar)_'
    """)
    op.drop_column("flujoproceso", "modo_pantalla")
