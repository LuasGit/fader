from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentUser, Database, workflow_write_access
from .flow_admin import LinearNote, Slug, find_version, initial_step, latest_versions, lock_definition
from .live import announce
from .maintenance import (
    INTERNAL_ROLES, MAINTENANCE, MAINTENANCE_FORMS, EquipmentForm, MaintenanceStart,
    apply_maintenance, equipment_summary, lock_available_equipment,
)
from .models import (
    AuditChange, Equipment, FlowCondition, FlowProcess, FlowVersion, MaintenanceCase,
    RegisteredCustomer, Task, Ticket, User,
)
from .registration import FORMS
from .rental import RENTAL, RENTAL_FORMS, RentalRequest, apply_rental, rental_decision, rental_detail, start_rental
from .reservation import (
    RESERVATION, RESERVATION_FORMS, EventRequest, apply_reservation,
    reservation_decision, reservation_detail, start_reservation,
)

REGISTRATION = "registro_cliente"
STEP_FORMS = {
    **FORMS, **MAINTENANCE_FORMS, **RESERVATION_FORMS, **RENTAL_FORMS, "nota": LinearNote,
}


def prevent_cache(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["Workflow"], dependencies=[Depends(prevent_cache)])


def assigned(user):
    return (
        Task.rol == user.rol,
        or_(Task.asignado_id.is_(None), Task.asignado_id == user.id),
    )


def new_task(ticket, step, now):
    return Task(
        ticket_id=ticket.id, proceso=step.proceso, rol=step.rol, creada=now,
        asignado_id=ticket.iniciador_id if step.rol == "cliente" else None,
    )


def task_summary(task, step, condition=None):
    return {
        "id": task.id, "ticket_id": task.ticket_id, "proceso": task.proceso,
        "descripcion": step.descripcion, "rol": task.rol, "pantalla": step.pantalla,
        "modo_pantalla": step.modo_pantalla,
        "pregunta": condition.pregunta if condition else None,
        "creada": task.creada, "atendida": task.atendida,
        "actor_id": task.actor_id, "destino": task.destino,
        "respuesta": (task.datos or {}).get("respuesta"),
    }


@router.get("/flujos")
def available_flows(db: Database, user: CurrentUser):
    latest = latest_versions().subquery()
    versions = db.scalars(
        select(FlowVersion)
        .join(latest, latest.c.id == FlowVersion.id)
        .join(FlowProcess, FlowProcess.version_id == FlowVersion.id)
        .where(FlowVersion.archivado.is_(False), FlowProcess.tipo == "I",
               FlowProcess.rol == user.rol)
        .order_by(FlowVersion.flujo)
    )
    return [{"flujo": v.flujo, "nombre": v.nombre, "protegido": v.protegido} for v in versions]


@router.post("/flujos/{flujo}/tickets", status_code=201, dependencies=workflow_write_access)
def start_ticket(
    flujo: Slug, db: Database, user: CurrentUser, background: BackgroundTasks,
    datos: Annotated[dict | None, Body()] = None,
):
    lock_definition(db, flujo)
    version = find_version(db, flujo)
    if version is None or version.archivado:
        raise HTTPException(404, "Flujo no disponible")
    start = initial_step(db, version)
    if start.rol != user.rol:
        raise HTTPException(403, "El rol actual no puede iniciar este trámite")
    step = db.get(FlowProcess, (version.id, start.procesosiguiente))
    now = datetime.now(timezone.utc)
    equipment = None
    if flujo == MAINTENANCE:
        fields = validate_fields(MaintenanceStart, datos or {})
        equipment = lock_available_equipment(db, fields["equipo_id"])
    elif flujo == RESERVATION:
        fields = validate_fields(EventRequest, datos or {})
    elif flujo == RENTAL:
        fields = validate_fields(RentalRequest, datos or {})
    elif datos:
        raise HTTPException(422, "Este flujo se inicia sin campos")
    ticket = Ticket(version_id=version.id, iniciador_id=user.id, inicio=now)
    db.add(ticket)
    db.flush()
    task = new_task(ticket, step, now)
    db.add(task)
    if equipment is not None:
        db.add(MaintenanceCase(ticket_id=ticket.id, equipo_id=equipment.id))
    if flujo == RESERVATION:
        start_reservation(db, ticket, fields)
    elif flujo == RENTAL:
        start_rental(db, ticket, fields)
    db.commit()
    background.add_task(announce, {user.id}, {step.rol})
    return {"ticket_id": ticket.id, "tarea": task_summary(task, step)}


@router.get("/equipos")
def equipment_list(db: Database, user: CurrentUser):
    if user.rol not in INTERNAL_ROLES:
        raise HTTPException(403, "El inventario es de uso interno")
    return [equipment_summary(equipment) for equipment in db.scalars(
        select(Equipment).order_by(Equipment.id)
    )]


@router.post("/equipos", status_code=201, dependencies=workflow_write_access)
def add_equipment(fields: EquipmentForm, db: Database, user: CurrentUser):
    if user.rol != "administrador":
        raise HTTPException(403, "Solo el administrador registra equipos")
    equipment = db.scalar(
        insert(Equipment).values(**fields.model_dump())
        .on_conflict_do_nothing(index_elements=[Equipment.codigo]).returning(Equipment)
    )
    if equipment is None:
        raise HTTPException(409, "Ya existe un equipo con ese código")
    AuditChange.record(db, user, "registrar", "equipo", equipment.codigo)
    db.commit()
    return equipment_summary(equipment)


@router.get("/equipos/catalogo")
def equipment_catalog(db: Database, user: CurrentUser):
    return [{"id": eq.id, "codigo": eq.codigo, "nombre": eq.nombre} for eq in db.scalars(
        select(Equipment).where(Equipment.estado != "baja").order_by(Equipment.id)
    )]


def task_query():
    return (
        select(Task, FlowProcess, FlowCondition)
        .join(Ticket, Ticket.id == Task.ticket_id)
        .join(FlowProcess, (FlowProcess.version_id == Ticket.version_id)
              & (FlowProcess.proceso == Task.proceso))
        .outerjoin(FlowCondition, (FlowCondition.version_id == Ticket.version_id)
                   & (FlowCondition.proceso == Task.proceso))
    )


@router.get("/bandejas/entrada")
def incoming(db: Database, user: CurrentUser):
    rows = db.execute(task_query().where(Task.atendida.is_(None), *assigned(user)).order_by(Task.id))
    return [task_summary(*row) for row in rows]


@router.get("/bandejas/salida")
def outgoing(db: Database, user: CurrentUser):
    rows = db.execute(task_query().where(Task.actor_id == user.id))
    entries = [task_summary(*row) for row in rows]
    starts = db.execute(
        select(Ticket, FlowProcess)
        .join(FlowProcess, (FlowProcess.version_id == Ticket.version_id) & (FlowProcess.tipo == "I"))
        .where(Ticket.iniciador_id == user.id)
    )
    for ticket, step in starts:
        # The ticket itself records the start, including for existing tickets.
        # Negative row IDs distinguish starts from actionable task IDs.
        entries.append({
            "id": -ticket.id, "ticket_id": ticket.id, "proceso": step.proceso,
            "descripcion": step.descripcion, "rol": step.rol, "pantalla": step.pantalla,
            "modo_pantalla": step.modo_pantalla, "pregunta": None, "creada": ticket.inicio,
            "atendida": ticket.inicio, "actor_id": user.id, "destino": step.procesosiguiente,
            "respuesta": None, "tipo_registro": "inicio",
        })
    return sorted(entries, key=lambda row: (row["atendida"], row["id"]), reverse=True)


def step_reference(step):
    return {"proceso": step.proceso, "descripcion": step.descripcion, "rol": step.rol,
            "tipo": step.tipo, "pantalla": step.pantalla}


def step_options(step, condition):
    if condition is not None:
        return [(condition.si, True), (condition.no, False)]
    return [(step.procesosiguiente, None)] if step.procesosiguiente else []


def route_context(db, ticket, current, history, role):
    steps = {step.proceso: step for step in db.scalars(select(FlowProcess).where(
        FlowProcess.version_id == ticket.version_id,
    ))}
    conditions = {row.proceso: row for row in db.scalars(select(FlowCondition).where(
        FlowCondition.version_id == ticket.version_id,
    ))}
    previous = history[-1] if history else next(
        (step_reference(step) for step in steps.values() if step.tipo == "I"), None,
    )
    if current is None:
        return {"anterior": previous, "siguientes": [], "siguientes_de_tu_rol": []}

    _, step, condition = current
    options = step_options(step, condition)
    immediate = [{**step_reference(steps[dest]), "respuesta": answer} for dest, answer in options]
    # Stop at the first match on each route; a visited set bounds loops and joins.
    visited = set()
    role_steps = []
    queue = [dest for dest, _ in options] if step.rol == role else [step.proceso]
    while queue:
        code = queue.pop(0)
        if code in visited:
            continue
        visited.add(code)
        candidate = steps[code]
        if candidate.tipo == "F":
            continue
        if candidate.rol == role:
            role_steps.append(step_reference(candidate))
        else:
            queue.extend(dest for dest, _ in step_options(candidate, conditions.get(code)))
    return {"anterior": previous, "siguientes": immediate, "siguientes_de_tu_rol": role_steps}


@router.get("/tickets/{ticket_id}")
def ticket_detail(ticket_id: int, db: Database, user: CurrentUser):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Ticket no encontrado")
    rows = db.execute(task_query().where(Task.ticket_id == ticket.id).order_by(Task.id)).all()
    current = next((row for row in reversed(rows) if row[0].atendida is None), None)
    actor = current[0] if current else None
    can_act = bool(actor and actor.rol == user.rol and actor.asignado_id in (None, user.id))
    owner = ticket.iniciador_id == user.id
    participated = any(row[0].actor_id == user.id for row in rows)
    if not (owner or can_act or participated):
        raise HTTPException(404, "Ticket no encontrado")

    # Les mostramos el expediente únicamente al cliente titular y al rol que lo atiende.
    dossier = {}
    if owner or can_act:
        for task, step, _ in rows:
            if step.pantalla in ("solicitud_cliente", "subsanar_documentos") and task.datos:
                dossier.update(task.datos)
    customer = db.get(RegisteredCustomer, ticket.id) if owner or can_act else None
    actor_ids = {row[0].actor_id for row in rows if row[0].actor_id is not None}
    actors = dict(db.execute(select(User.id, User.nombre).where(User.id.in_(actor_ids))).all())
    history = [{**task_summary(*row), "actor": actors.get(row[0].actor_id)}
               for row in rows if row[0].atendida]
    detail = {
        "ticket_id": ticket.id, "inicio": ticket.inicio, "fin": ticket.fin,
        "resultado": ticket.resultado, "pendiente": task_summary(*current) if current else None,
        "historial": history,
        "recorrido": route_context(db, ticket, current, history, user.rol),
        "expediente": dossier, "codigo_cliente": customer.codigo if customer else None,
        "garantia_extra": customer.garantia_extra if customer else None,
    }
    case = db.get(MaintenanceCase, ticket.id)
    if case is not None:
        detail["equipo"] = equipment_summary(db.get(Equipment, case.equipo_id))
        detail["datos_mantenimiento"] = [
            {"proceso": task.proceso, "datos": task.datos}
            for task, step, _ in rows if step.pantalla in MAINTENANCE_FORMS and task.atendida
        ]
    reservation = reservation_detail(db, ticket.id)
    if reservation is not None:
        detail["reserva"] = reservation
    rental = rental_detail(db, ticket.id)
    if rental is not None:
        detail["alquiler"] = rental
    version = db.get(FlowVersion, ticket.version_id)
    if not version.protegido:
        detail["flujo"] = version.flujo
        detail["version"] = version.version
        detail["notas"] = [
            {"tarea_id": task.id, "proceso": task.proceso, "nota": task.datos["nota"]}
            for task, step, _ in rows if step.pantalla == "nota" and task.atendida
        ]
    return detail


def validate_form(step, data):
    if step.modo_pantalla == "confirmacion":
        if data:
            raise HTTPException(422, "Este paso no recibe campos. Envía {}.")
        return {}
    schema = STEP_FORMS.get(step.pantalla)
    if schema is None:
        raise HTTPException(409, "La pantalla del paso no está configurada")
    return validate_fields(schema, data)


def validate_fields(schema, data):
    try:
        return schema.model_validate(data).model_dump(mode="json")
    except ValidationError as error:
        detail = [{"campo": ".".join(map(str, e["loc"])), "error": e["msg"]}
                  for e in error.errors(include_input=False)]
        raise HTTPException(422, detail) from None


def apply_registration(db, ticket, step):
    if step.proceso == "p9":
        applicant = db.scalar(select(Task).where(
            Task.ticket_id == ticket.id, Task.proceso == "p1", Task.atendida.is_not(None),
        ))
        guarantee = db.scalar(select(Task).where(
            Task.ticket_id == ticket.id, Task.proceso == "p8", Task.destino == "p9",
        ))
        db.add(RegisteredCustomer(
            ticket_id=ticket.id, nombre=applicant.datos["nombre"], ci=applicant.datos["ci"],
            garantia_extra=guarantee is not None,
        ))
    elif step.proceso == "p10":
        customer = db.get(RegisteredCustomer, ticket.id)
        customer.codigo = f"CLI-{ticket.id:06d}"


@router.post("/tareas/{tarea_id}/atender", dependencies=workflow_write_access)
def complete_task(
    tarea_id: int, db: Database, user: CurrentUser, datos: Annotated[dict, Body()],
    background: BackgroundTasks,
):
    ticket = db.scalar(
        select(Ticket).join(Task, Task.ticket_id == Ticket.id)
        .where(Task.id == tarea_id, *assigned(user)).with_for_update(of=Ticket)
    )
    if ticket is None:
        raise HTTPException(404, "Tarea no encontrada")
    task = db.get(Task, tarea_id)
    if task.atendida is not None:
        raise HTTPException(409, "La tarea ya fue atendida")
    step = db.get(FlowProcess, (ticket.version_id, task.proceso))
    fields = validate_form(step, datos)
    flow = db.get(FlowVersion, ticket.version_id).flujo
    destination = step.procesosiguiente
    if step.tipo == "D":
        if flow == RESERVATION:
            automatic = reservation_decision(db, ticket, step)
            if automatic is not None:
                fields["respuesta"] = automatic
        elif flow == RENTAL:
            fields["respuesta"] = rental_decision(db, ticket, step, fields)
        condition = db.get(FlowCondition, (ticket.version_id, step.proceso))
        destination = condition.si if fields["respuesta"] else condition.no
    next_step = db.get(FlowProcess, (ticket.version_id, destination))

    if flow == REGISTRATION:
        apply_registration(db, ticket, step)
    elif flow == MAINTENANCE:
        apply_maintenance(db, ticket, destination)
    elif flow == RESERVATION:
        apply_reservation(db, ticket, step, fields)
    elif flow == RENTAL:
        apply_rental(db, ticket, step, fields)
    now = datetime.now(timezone.utc)
    task.atendida, task.actor_id, task.destino, task.datos = now, user.id, destination, fields
    db.flush()
    if next_step.tipo == "F":
        ticket.fin, ticket.resultado = now, next_step.descripcion
    else:
        db.add(new_task(ticket, next_step, now))
    db.commit()
    roles = {task.rol}
    if not ticket.fin:
        roles.add(next_step.rol)
    background.add_task(announce, {user.id, ticket.iniciador_id}, roles)
    return {
        "ticket_id": ticket.id, "destino": destination,
        "rol_siguiente": None if ticket.fin else next_step.rol, "resultado": ticket.resultado,
        "siguiente": step_reference(next_step),
    }

