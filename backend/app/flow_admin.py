from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import delete, func, select

from .auth import CurrentUser, Database, workflow_write_access
from .live import flow_changed
from .models import AuditChange, FlowCondition, FlowProcess, FlowVersion, Ticket, User
from .registration import Form

router = APIRouter(prefix="/admin/flujos", tags=["Administración de flujos"])
Role = Literal["cliente", "encargado", "tecnico", "caja", "administrador"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{2,79}$")]


class LinearNote(Form):
    nota: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class LinearStep(Form):
    descripcion: Label
    rol: Role
    pantalla: Literal["confirmacion", "nota"] = "confirmacion"


class LinearFlow(Form):
    nombre: Label
    rol_inicio: Role
    pasos: Annotated[list[LinearStep], Field(min_length=1, max_length=50)]
    resultado: Label = "Trámite completado"

    @model_validator(mode="after")
    def client_has_owner(self):
        if self.rol_inicio != "cliente" and any(step.rol == "cliente" for step in self.pasos):
            raise ValueError("Para asignar pasos al cliente, el cliente debe iniciar el flujo")
        return self


class NewLinearFlow(LinearFlow):
    flujo: Slug


def require_admin(user: CurrentUser) -> User:
    if user.rol != "administrador":
        raise HTTPException(403, "Requiere rol administrador")
    return user


Admin = Annotated[User, Depends(require_admin)]


def lock_definition(db, slug):
    # Serializa publicación, archivo y creación de tickets para el mismo código.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(slug, 0))))


def latest_versions():
    return select(FlowVersion).distinct(FlowVersion.flujo).order_by(
        FlowVersion.flujo, FlowVersion.version.desc(),
    )


def find_version(db, slug, version=None):
    query = select(FlowVersion).where(FlowVersion.flujo == slug)
    if version is not None:
        query = query.where(FlowVersion.version == version)
    return db.scalar(query.order_by(FlowVersion.version.desc()).limit(1))


def initial_step(db, version):
    return db.scalar(select(FlowProcess).where(
        FlowProcess.version_id == version.id, FlowProcess.tipo == "I",
    ))


def describe(version):
    return {
        "flujo": version.flujo, "version": version.version, "nombre": version.nombre,
        "protegido": version.protegido, "archivado": version.archivado,
    }


def require_existing(db, slug, version=None):
    definition = find_version(db, slug, version)
    if definition is None:
        raise HTTPException(404, "Flujo o versión no encontrada")
    return definition


def publish(db, slug, number, fields, admin):
    definition = FlowVersion(flujo=slug, version=number, nombre=fields.nombre)
    db.add(definition)
    db.flush()

    # Se insertan los destinos primero para satisfacer la referencia de cada fila.
    end = len(fields.pasos) + 1
    db.add(FlowProcess(
        version_id=definition.id, proceso=f"p{end}", descripcion=fields.resultado,
        tipo="F", rol=fields.pasos[-1].rol, pantalla="fin_flujo", modo_pantalla="fin",
    ))
    db.flush()
    for index in range(end - 1, 0, -1):
        step = fields.pasos[index - 1]
        db.add(FlowProcess(
            version_id=definition.id, proceso=f"p{index}", descripcion=step.descripcion,
            tipo="P", rol=step.rol, pantalla=step.pantalla,
            modo_pantalla="confirmacion" if step.pantalla == "confirmacion" else "formulario",
            procesosiguiente=f"p{index + 1}",
        ))
        db.flush()
    db.add(FlowProcess(
        version_id=definition.id, proceso="p0", descripcion="Inicio", tipo="I",
        rol=fields.rol_inicio, procesosiguiente="p1", pantalla="inicio_flujo", modo_pantalla="inicio",
    ))
    AuditChange.record(db, admin, "publicar" if number == 1 else "versionar", "flujo", slug, number)
    db.commit()
    return describe(definition)


@router.get("")
def list_definitions(db: Database, admin: Admin):
    return [describe(version) for version in db.scalars(latest_versions())]


@router.get("/{flujo}")
def definition_detail(flujo: Slug, db: Database, admin: Admin,
                      version: Annotated[int | None, Query(gt=0)] = None):
    definition = require_existing(db, flujo, version)
    steps = db.scalars(select(FlowProcess).where(FlowProcess.version_id == definition.id))
    conditions = {condition.proceso: condition for condition in db.scalars(
        select(FlowCondition).where(FlowCondition.version_id == definition.id)
    )}
    history = list(db.scalars(select(FlowVersion.version).where(FlowVersion.flujo == flujo)
                              .order_by(FlowVersion.version)))
    return {
        **describe(definition), "versiones": history,
        "pasos": [
            {
                "proceso": step.proceso, "descripcion": step.descripcion, "tipo": step.tipo,
                "rol": step.rol, "pantalla": step.pantalla, "siguiente": step.procesosiguiente,
                "pregunta": conditions[step.proceso].pregunta if step.proceso in conditions else None,
                "si": conditions[step.proceso].si if step.proceso in conditions else None,
                "no": conditions[step.proceso].no if step.proceso in conditions else None,
            }
            for step in sorted(steps, key=lambda row: int(row.proceso[1:]))
        ],
    }


@router.post("", status_code=201, dependencies=workflow_write_access)
def create_definition(fields: NewLinearFlow, db: Database, admin: Admin, background: BackgroundTasks):
    lock_definition(db, fields.flujo)
    if find_version(db, fields.flujo):
        raise HTTPException(409, "El código del flujo ya existe")
    result = publish(db, fields.flujo, 1, fields, admin)
    background.add_task(flow_changed, fields.rol_inicio)
    return result


@router.put("/{flujo}", dependencies=workflow_write_access)
def update_definition(flujo: Slug, fields: LinearFlow, db: Database, admin: Admin, background: BackgroundTasks):
    lock_definition(db, flujo)
    current = require_existing(db, flujo)
    if current.protegido:
        raise HTTPException(403, "El flujo predefinido está protegido")
    previous_role = initial_step(db, current).rol
    result = publish(db, flujo, current.version + 1, fields, admin)
    background.add_task(flow_changed, previous_role, fields.rol_inicio)
    return result


@router.delete("/{flujo}", dependencies=workflow_write_access)
def remove_definition(flujo: Slug, db: Database, admin: Admin, background: BackgroundTasks):
    lock_definition(db, flujo)
    current = require_existing(db, flujo)
    if current.protegido:
        raise HTTPException(403, "El flujo predefinido está protegido")
    role = initial_step(db, current).rol
    ids = select(FlowVersion.id).where(FlowVersion.flujo == flujo)
    used = db.scalar(select(Ticket.id).where(Ticket.version_id.in_(ids)).limit(1))
    if used is not None:
        if current.archivado:
            return {"flujo": flujo, "accion": "archivado"}
        current.archivado = True
        AuditChange.record(db, admin, "archivar", "flujo", flujo, current.version)
        db.commit()
        background.add_task(flow_changed, role)
        return {"flujo": flujo, "accion": "archivado"}
    db.execute(delete(FlowProcess).where(FlowProcess.version_id.in_(ids)))
    db.execute(delete(FlowVersion).where(FlowVersion.flujo == flujo))
    AuditChange.record(db, admin, "eliminar", "flujo", flujo, current.version)
    db.commit()
    background.add_task(flow_changed, role)
    return {"flujo": flujo, "accion": "eliminado"}

