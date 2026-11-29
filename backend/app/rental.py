from datetime import date
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StringConstraints
from sqlalchemy import select

from .models import Equipment, RegisteredCustomer, Rental, Task, Ticket
from .registration import Form
from .reservation import Deposit, EventDates, Money, equipment_available

RENTAL = "alquiler_equipos"
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]


class RentalRequest(EventDates):
    equipo_id: Annotated[int, Field(strict=True, gt=0)]


class Contract(Form):
    alquiler_centavos: Annotated[Money, Field(gt=0)]
    garantia_centavos: Money
    referencia_contrato: Reference


class Signature(Form):
    referencia_firma: Reference


class Repair(Form):
    trabajo_realizado: Reference


class Damage(Form):
    dano_centavos: Money
    detalle: Reference


class Charges(Form):
    penalidad_centavos: Money


class RentalPayment(Deposit):
    monto_centavos: Annotated[int, Field(strict=True, ge=0, le=200_000_000)]


RENTAL_FORMS = {
    "alternativa_alquiler": RentalRequest,
    "contrato_alquiler": Contract,
    "firma_alquiler": Signature,
    "cobro_alquiler": RentalPayment,
    "mantenimiento_alquiler": Repair,
    "cotizar_danos": Damage,
    "liquidar_alquiler": Charges,
    "cobrar_cargos": RentalPayment,
}


def set_request(db, rental, fields):
    equipment = db.get(Equipment, fields["equipo_id"])
    if equipment is None or equipment.estado == "baja":
        raise HTTPException(404, "Equipo no encontrado en el catálogo")
    rental.equipo_id = equipment.id
    rental.desde = date.fromisoformat(fields["desde"])
    rental.hasta = date.fromisoformat(fields["hasta"])


def start_rental(db, ticket, fields):
    rental = Rental(ticket_id=ticket.id)
    set_request(db, rental, fields)
    db.add(rental)


def eligible(db, ticket):
    registered = db.scalar(
        select(RegisteredCustomer.ticket_id).join(Ticket)
        .where(Ticket.iniciador_id == ticket.iniciador_id, Ticket.fin.is_not(None),
               RegisteredCustomer.codigo.is_not(None)).limit(1)
    )
    debt = db.scalar(
        select(Rental.ticket_id).join(Ticket)
        .where(Ticket.iniciador_id == ticket.iniciador_id, Rental.deuda_centavos > 0).limit(1)
    )
    return registered is not None and debt is None


def prior_fields(db, ticket_id, step):
    return db.scalar(
        select(Task.datos).where(Task.ticket_id == ticket_id, Task.proceso == step)
        .order_by(Task.id.desc()).limit(1)
    )


def rental_decision(db, ticket, step, fields):
    rental = db.get(Rental, ticket.id)
    code = step.proceso
    if code == "p2":
        return eligible(db, ticket)
    if code == "p5":
        equipment = db.get(Equipment, rental.equipo_id, with_for_update=True)
        ok = equipment.estado == "disponible" and equipment_available(
            db, select(Equipment.id).where(Equipment.id == equipment.id),
            rental.desde, rental.hasta, rental.ticket_id,
        )
        if ok:
            rental.estado = "apartado"
        return ok
    if code == "p10":
        if fields["respuesta"]:
            payment = prior_fields(db, ticket.id, "p9")
            total = rental.alquiler_centavos + rental.garantia_centavos
            if payment["monto_centavos"] != total or not payment["referencia"]:
                raise HTTPException(422, "El abono debe cubrir el alquiler y la garantía y tener referencia")
            equipment = db.get(Equipment, rental.equipo_id, with_for_update=True)
            if equipment.estado != "disponible":
                raise HTTPException(409, "El equipo debe estar disponible antes de validar el pago")
            rental.estado = "pagado"
        return fields["respuesta"]
    if code == "p22":
        due = balance(rental)
        if fields["monto_centavos"] not in (0, due):
            raise HTTPException(422, "Registra cero o el saldo completo después de aplicar la garantía")
        if fields["monto_centavos"] and not fields["referencia"]:
            raise HTTPException(422, "El cobro requiere referencia")
        return fields["monto_centavos"] == due
    return fields["respuesta"]


def balance(rental):
    return max(0, rental.dano_centavos + rental.penalidad_centavos - (rental.garantia_centavos or 0))


def apply_rental(db, ticket, step, fields):
    rental = db.get(Rental, ticket.id)
    code = step.proceso
    if code == "p2" and not fields["respuesta"]:
        rental.estado = "rechazado"
    elif code == "p6":
        set_request(db, rental, fields)
    elif code == "p7":
        rental.alquiler_centavos = fields["alquiler_centavos"]
        rental.garantia_centavos = fields["garantia_centavos"]
    elif code == "p11":
        rental.recibo = f"ALQ-{ticket.id:06d}"
    elif code == "p15":
        equipment = db.get(Equipment, rental.equipo_id, with_for_update=True)
        if equipment.estado != "disponible":
            raise HTTPException(409, "El equipo está fuera de servicio")
        other = db.scalar(select(Rental.ticket_id).where(
            Rental.equipo_id == rental.equipo_id, Rental.ticket_id != ticket.id,
            Rental.estado.in_(("entregado", "devuelto")),
        ).limit(1))
        if other is not None:
            raise HTTPException(409, "Otro alquiler todavía tiene el equipo pendiente de cierre")
        rental.estado = "entregado"
    elif code == "p17":
        rental.estado = "devuelto"
    elif code == "p19":
        rental.con_danos = not fields["respuesta"]
    elif code == "p20":
        rental.dano_centavos = fields["dano_centavos"]
    elif code == "p21":
        rental.penalidad_centavos = fields["penalidad_centavos"]
    elif code == "p23":
        rental.deuda_centavos = balance(rental)
    elif code == "p24":
        rental.reembolso_centavos = max(
            0, rental.garantia_centavos - rental.dano_centavos - rental.penalidad_centavos,
        )
    elif code == "p25":
        equipment = db.get(Equipment, rental.equipo_id, with_for_update=True)
        if rental.con_danos:
            equipment.estado = "revision"
        rental.estado = "cerrado"


def rental_detail(db, ticket_id):
    rental = db.get(Rental, ticket_id)
    if rental is None:
        return None
    settlement = prior_fields(db, ticket_id, "p22") or {}
    return {
        "equipo_id": rental.equipo_id, "desde": rental.desde, "hasta": rental.hasta,
        "estado": rental.estado, "alquiler_centavos": rental.alquiler_centavos,
        "garantia_centavos": rental.garantia_centavos, "recibo": rental.recibo,
        "dano_centavos": rental.dano_centavos, "penalidad_centavos": rental.penalidad_centavos,
        "saldo_centavos": balance(rental) - settlement.get("monto_centavos", 0),
        "deuda_centavos": rental.deuda_centavos,
        "reembolso_centavos": rental.reembolso_centavos,
        "referencia_contrato": (prior_fields(db, rental.ticket_id, "p7") or {}).get("referencia_contrato"),
    }

