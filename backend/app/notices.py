from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import func, literal, select
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentUser, Database, workflow_write_access
from .live import announce
from .models import NoticeRead, Task
from .workflow import assigned, prevent_cache, task_query

router = APIRouter(prefix="/avisos", tags=["Avisos"])


def pending(user):
    return (Task.atendida.is_(None), *assigned(user))


@router.get("", dependencies=[Depends(prevent_cache)])
def list_notices(db: Database, user: CurrentUser):
    read = (NoticeRead.tarea_id == Task.id) & (NoticeRead.usuario_id == user.id)
    unread = func.count().filter(NoticeRead.tarea_id.is_(None)).over()
    rows = db.execute(
        task_query().add_columns(NoticeRead.leido_en, unread).outerjoin(NoticeRead, read)
        .where(*pending(user))
        .order_by(NoticeRead.leido_en.is_not(None), Task.id.desc()).limit(30)
    ).all()
    return {
        "sin_leer": rows[0][4] if rows else 0,
        "avisos": [
            {"tarea_id": task.id, "ticket_id": task.ticket_id, "descripcion": step.descripcion,
             "creada": task.creada, "leido_en": read_at}
            for task, step, _, read_at, _ in rows
        ],
    }


def record_reads(db, user, task_ids):
    db.execute(
        insert(NoticeRead)
        .from_select(["tarea_id", "usuario_id"], task_ids.add_columns(literal(user.id)))
        .on_conflict_do_nothing(index_elements=[NoticeRead.tarea_id, NoticeRead.usuario_id])
    )
    db.commit()


@router.post("/leer-todos", status_code=204, dependencies=workflow_write_access)
def mark_all(db: Database, user: CurrentUser, background: BackgroundTasks):
    record_reads(db, user, select(Task.id).where(*pending(user)))
    background.add_task(announce, {user.id}, set())
    return Response(status_code=204)


@router.post("/{tarea_id}/leer", status_code=204, dependencies=workflow_write_access)
def mark_one(tarea_id: int, db: Database, user: CurrentUser, background: BackgroundTasks):
    ids = select(Task.id).where(Task.id == tarea_id, *pending(user))
    if db.scalar(ids) is None:
        raise HTTPException(404, "El aviso ya no está disponible")
    record_reads(db, user, ids)
    background.add_task(announce, {user.id}, set())
    return Response(status_code=204)

