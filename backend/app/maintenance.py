from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StringConstraints
from sqlalchemy import select

from .models import Equipment, MaintenanceCase, Rental
from .registration import Form

MAINTENANCE = "mantenimiento_equipo"
INTERNAL_ROLES = {"encargado", "tecnico", "caja", "administrador"}
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
Amount = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]


class EquipmentForm(Form):
    codigo: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=40)]
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class MaintenanceStart(Form):
    equipo_id: Annotated[int, Field(strict=True, gt=0)]


class FailureForm(Form):
    falla: Note


class DiagnosisForm(Form):
    diagnostico: Note


class QuoteForm(Form):
    repuestos_centavos: Amount
    mano_obra_centavos: Amount


class RepairForm(Form):
    reparacion: Note


class TestForm(Form):
    prueba: Note


class RetirementForm(Form):
    motivo_baja: Note


MAINTENANCE_FORMS = {
    "registrar_falla": FailureForm,
    "diagnosticar_falla": DiagnosisForm,
    "cotizar_reparacion": QuoteForm,
    "registrar_reparacion": RepairForm,
    "registrar_prueba": TestForm,
    "autorizar_baja": RetirementForm,
}


def equipment_summary(equipment):
    return {"id": equipment.id, "codigo": equipment.codigo,
            "nombre": equipment.nombre, "estado": equipment.estado}


def lock_available_equipment(db, equipment_id):
    equipment = db.scalar(
        select(Equipment).where(Equipment.id == equipment_id).with_for_update()
    )
    if equipment is None:
        raise HTTPException(404, "Equipo no encontrado")
    if equipment.estado not in ("disponible", "revision"):
        raise HTTPException(409, "El equipo no está disponible para abrir otro mantenimiento")
    outstanding_rental = db.scalar(select(Rental.ticket_id).where(
        Rental.equipo_id == equipment_id, Rental.estado.in_(("entregado", "devuelto")),
    ).limit(1))
    if outstanding_rental is not None:
        raise HTTPException(409, "El equipo tiene un alquiler pendiente de cierre")
    equipment.estado = "mantenimiento"
    return equipment


def apply_maintenance(db, ticket, destination):
    state = {"p10": "disponible", "p13": "baja"}.get(destination)
    if state:
        case = db.get(MaintenanceCase, ticket.id)
        equipment = db.get(Equipment, case.equipo_id, with_for_update=True)
        equipment.estado = state

