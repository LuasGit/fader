from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from .auth import Database
from .flow_admin import Admin, Role
from .models import AuditChange, FlowProcess, FlowVersion, Task, Ticket, User
from .workflow import prevent_cache

router = APIRouter(prefix="/admin/auditoria", tags=["Auditoría"], dependencies=[Depends(prevent_cache)])
Page = Annotated[int, Query(ge=1, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str | None, Query(max_length=80)]
LOCAL_TIME = timezone(timedelta(hours=-4))


def midnight(day):
    return datetime.combine(day, time.min, LOCAL_TIME)


def date_filters(column, start, end):
    if start and end and start > end:
        raise HTTPException(422, "La fecha desde debe ser anterior o igual a hasta")
    filters = []
    if start:
        filters.append(column >= midnight(start))
    if end:
        # Use a half-open interval so the whole selected day is included.
        if end == date.max:
            raise HTTPException(422, "La fecha hasta está fuera del rango permitido")
        filters.append(column < midnight(end + timedelta(days=1)))
    return filters


def paginate(db, query, ordering, page, limit):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(*ordering).offset((page - 1) * limit).limit(limit))
    return rows, {"total": total, "pagina": page, "limite": limit}


@router.get("/tareas")
def tasks(
    db: Database, admin: Admin, ticket: Annotated[int | None, Query(gt=0)] = None,
    flujo: Search = None, actor: Search = None, rol: Role | None = None,
    estado: Literal["pendiente", "atendida"] | None = None, desde: date | None = None,
    hasta: date | None = None, pagina: Page = 1, limite: Limit = 25,
):
    performer = aliased(User)
    initiator = aliased(User)
    query = (
        select(Task, FlowVersion, FlowProcess.descripcion, performer.nombre.label("actor"),
               initiator.nombre.label("iniciador"))
        .join(Ticket, Ticket.id == Task.ticket_id)
        .join(FlowVersion, FlowVersion.id == Ticket.version_id)
        .join(FlowProcess, (FlowProcess.version_id == Ticket.version_id)
              & (FlowProcess.proceso == Task.proceso))
        .outerjoin(performer, performer.id == Task.actor_id)
        .join(initiator, initiator.id == Ticket.iniciador_id)
        .where(*date_filters(Task.creada, desde, hasta))
    )
    if ticket is not None:
        query = query.where(Task.ticket_id == ticket)
    if flujo:
        query = query.where(FlowVersion.flujo == flujo)
    if actor:
        query = query.where(performer.nombre.icontains(actor.strip(), autoescape=True))
    if rol:
        query = query.where(Task.rol == rol)
    if estado:
        query = query.where(Task.atendida.is_(None) if estado == "pendiente" else Task.atendida.is_not(None))
    rows, page = paginate(db, query, (Task.creada.desc(), Task.id.desc()), pagina, limite)
    return {**page, "registros": [{
        "id": task.id, "ticket": task.ticket_id, "flujo": version.flujo, "nombre_flujo": version.nombre,
        "version": version.version, "proceso": task.proceso, "descripcion": description,
        "rol": task.rol, "actor": actor_name, "iniciador": started_by, "creada": task.creada,
        "atendida": task.atendida, "destino": task.destino,
        "respuesta": (task.datos or {}).get("respuesta"),
    } for task, version, description, actor_name, started_by in rows]}


@router.get("/cambios")
def changes(
    db: Database, admin: Admin, recurso: Literal["flujo", "equipo", "usuario"] | None = None,
    actor: Search = None, desde: date | None = None, hasta: date | None = None,
    pagina: Page = 1, limite: Limit = 25,
):
    query = select(AuditChange).where(*date_filters(AuditChange.fecha, desde, hasta))
    if recurso:
        query = query.where(AuditChange.recurso == recurso)
    if actor:
        query = query.where(AuditChange.actor.icontains(actor.strip(), autoescape=True))
    rows, page = paginate(db, query, (AuditChange.fecha.desc(), AuditChange.id.desc()), pagina, limite)
    return {**page, "registros": [{
        "id": row.id, "fecha": row.fecha, "actor": row.actor, "rol": row.rol, "accion": row.accion,
        "recurso": row.recurso, "referencia": row.referencia, "version": row.version,
    } for (row,) in rows]}

