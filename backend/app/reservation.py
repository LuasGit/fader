from datetime import datetime, timedelta, timezone, date
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import or_, select

from .models import Equipment, Rental, Reservation, ReservationEquipment, Task
from .registration import DecisionForm, Form

RESERVATION = "reserva_evento"
Money = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class EventDates(Form):
    desde: date
    hasta: date

    @model_validator(mode="after")
    def check_dates(self):
        today = datetime.now(timezone(timedelta(hours=-4))).date()
        if self.desde < today or self.hasta <= self.desde:
            raise ValueError("Usa fechas vigentes y una fecha de fin posterior al inicio")
        return self


class EventRequest(EventDates):
    evento: Description
    equipos: Annotated[list[Annotated[int, Field(strict=True, gt=0)]], Field(min_length=1, max_length=20)]

    @model_validator(mode="after")
    def unique_equipment(self):
        if len(set(self.equipos)) != len(self.equipos):
            raise ValueError("Cada equipo debe aparecer una sola vez")
        return self


class Quote(Form):
    total_centavos: Annotated[Money, Field(gt=0)]
    detalle: Description


class Deposit(Form):
    monto_centavos: Money
    referencia: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


RESERVATION_FORMS = {
    "nueva_fecha_evento": EventDates,
    "cotizar_evento": Quote,
    "responder_cotizacion": DecisionForm,
    "registrar_anticipo": Deposit,
}


def start_reservation(db, ticket, fields):
    ids = fields["equipos"]
    if len(list(db.scalars(select(Equipment.id).where(Equipment.id.in_(ids))))) != len(ids):
        raise HTTPException(404, "Alguno de los equipos solicitados no existe")
    db.add(Reservation(ticket_id=ticket.id, evento=fields["evento"],
                       desde=date.fromisoformat(fields["desde"]), hasta=date.fromisoformat(fields["hasta"])))
    db.flush()
    db.add_all([ReservationEquipment(ticket_id=ticket.id, equipo_id=key) for key in ids])


def available(db, booking, *, lock=False):
    ids = select(ReservationEquipment.equipo_id).where(
        ReservationEquipment.ticket_id == booking.ticket_id
    )
    query = select(Equipment).where(Equipment.id.in_(ids)).order_by(Equipment.id)
    equipment = list(db.scalars(query.with_for_update() if lock else query))
    if any(item.estado != "disponible" for item in equipment):
        return False
    return equipment_available(db, ids, booking.desde, booking.hasta, booking.ticket_id)


def equipment_available(db, ids, start, end, ticket_id):
    now = datetime.now(timezone.utc)
    today = now.astimezone(timezone(timedelta(hours=-4))).date()
    if start < today:
        return False
    conflict = db.scalar(
        select(ReservationEquipment.equipo_id).join(Reservation)
        .where(
            ReservationEquipment.equipo_id.in_(ids),
            Reservation.ticket_id != ticket_id,
            Reservation.desde < end,
            Reservation.hasta > start,
            or_(
                Reservation.estado.in_(("anticipo_pagado", "confirmada")),
                (Reservation.estado == "retenida") & (Reservation.retenida_hasta > now),
            ),
        ).limit(1)
    )
    if conflict is not None:
        return False
    rental = db.scalar(
        select(Rental.ticket_id).where(
            Rental.equipo_id.in_(ids), Rental.ticket_id != ticket_id,
            or_(
                Rental.estado.in_(("apartado", "pagado", "entregado", "devuelto"))
                & (Rental.desde < end) & (Rental.hasta > start),
                Rental.estado.in_(("entregado", "devuelto")) & (Rental.hasta <= today),
            ),
        ).limit(1)
    )
    return rental is None


def reservation_decision(db, ticket, step):
    booking = db.get(Reservation, ticket.id)
    if step.proceso == "p2":
        return available(db, booking)
    if step.proceso == "p6":
        previous = db.scalar(select(Task).where(
            Task.ticket_id == ticket.id, Task.proceso == "p5",
        ))
        return previous.datos["respuesta"]
    return None


def apply_reservation(db, ticket, step, fields):
    reservation = db.get(Reservation, ticket.id)
    code = step.proceso
    if code == "p3":
        reservation.desde = date.fromisoformat(fields["desde"])
        reservation.hasta = date.fromisoformat(fields["hasta"])
    elif code == "p4":
        reservation.total_centavos = fields["total_centavos"]
        reservation.detalle = fields["detalle"]
    elif code == "p5" and fields["respuesta"]:
        if not available(db, reservation, lock=True):
            raise HTTPException(409, "Los equipos ya no están disponibles. Puedes rechazar esta cotización.")
        reservation.estado = "retenida"
        reservation.retenida_hasta = datetime.now(timezone.utc) + timedelta(hours=24)
    elif code == "p6" and not fields["respuesta"]:
        reservation.estado = "rechazada"
    elif code == "p8":
        reservation.monto_centavos = fields["monto_centavos"]
        reservation.referencia = fields["referencia"]
    elif code == "p9" and fields["respuesta"]:
        if not available(db, reservation, lock=True) or reservation.retenida_hasta <= datetime.now(timezone.utc):
            raise HTTPException(409, "La retención expiró o el equipo dejó de estar disponible. "
                                "Caja puede continuar por la ruta de anulación.")
        if reservation.monto_centavos != deposit_due(reservation) or not reservation.referencia:
            raise HTTPException(422, "El anticipo debe coincidir con el 50 % y tener referencia")
        reservation.estado = "anticipo_pagado"
        reservation.retenida_hasta = None
    elif code == "p10":
        reservation.estado = "anulada"
        reservation.retenida_hasta = None
    elif code == "p12":
        reservation.recibo = f"ANT-{ticket.id:06d}"
    elif code == "p13":
        reservation.estado = "confirmada"


def deposit_due(reservation):
    # Redondeo del medio centavo hacia arriba.
    return (reservation.total_centavos + 1) // 2 if reservation.total_centavos is not None else None


def reservation_detail(db, ticket_id):
    item = db.get(Reservation, ticket_id)
    if item is None:
        return None
    equipment = db.scalars(
        select(Equipment).join(ReservationEquipment)
        .where(ReservationEquipment.ticket_id == ticket_id).order_by(Equipment.id)
    )
    return {
        "evento": item.evento, "desde": item.desde, "hasta": item.hasta,
        "equipos": [{"id": eq.id, "codigo": eq.codigo, "nombre": eq.nombre} for eq in equipment],
        "estado": item.estado, "total_centavos": item.total_centavos, "detalle": item.detalle,
        "anticipo_requerido_centavos": deposit_due(item), "anticipo_registrado_centavos": item.monto_centavos,
        "retenida_hasta": item.retenida_hasta, "recibo": item.recibo,
    }

