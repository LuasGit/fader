from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import SecretStr, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .auth import Database, password_hasher, workflow_write_access
from .flow_admin import Admin, Role, lock_definition
from .models import AuditChange, LoginSession, User
from .registration import Form
from .workflow import prevent_cache

router = APIRouter(prefix="/admin/usuarios", tags=["Usuarios"], dependencies=[Depends(prevent_cache)])
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class AccountFields(Form):
    usuario: Username
    rol: Role


class NewAccount(AccountFields):
    clave: SecretStr


class EditAccount(AccountFields):
    clave: SecretStr | None = None
    activo: bool


def summary(user, admin):
    return {"id": user.id, "usuario": user.nombre, "rol": user.rol,
            "activo": user.activo, "cuenta_actual": user.id == admin.id}


def hash_key(secret):
    value = secret.get_secret_value()
    if not 12 <= len(value) <= 256:
        raise HTTPException(422, "La contraseña debe tener entre 12 y 256 caracteres")
    return password_hasher.hash(value)


def begin_change(db, admin):
    lock_definition(db, "administracion_usuarios")
    actor = db.get(User, admin.id, populate_existing=True)
    if actor is None or not actor.activo or actor.rol != "administrador":
        raise HTTPException(403, "Requiere rol administrador")


def target(db, user_id):
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise HTTPException(404, "Usuario no encontrado")
    return user


def save(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig.diag.constraint_name == "usuario_nombre_key":
            raise HTTPException(409, "El nombre de usuario ya está en uso") from None
        raise


def revoke(db, user):
    db.execute(delete(LoginSession).where(LoginSession.usuario_id == user.id))


@router.get("")
def list_accounts(db: Database, admin: Admin):
    return [summary(user, admin) for user in db.scalars(select(User).order_by(User.nombre))]


@router.post("", status_code=201, dependencies=workflow_write_access)
def create_account(fields: NewAccount, db: Database, admin: Admin):
    hashed = hash_key(fields.clave)
    begin_change(db, admin)
    user = User(nombre=fields.usuario, rol=fields.rol, password_hash=hashed, activo=True)
    db.add(user)
    AuditChange.record(db, admin, "crear_usuario", "usuario", user.nombre)
    save(db)
    return summary(user, admin)


@router.put("/{usuario_id}", dependencies=workflow_write_access)
def edit_account(usuario_id: int, fields: EditAccount, db: Database, admin: Admin):
    hashed = hash_key(fields.clave) if fields.clave is not None else None
    begin_change(db, admin)
    user = target(db, usuario_id)
    if user.id == admin.id and (fields.rol != user.rol or not fields.activo):
        raise HTTPException(409, "Conserva el rol y el acceso de tu propia cuenta")
    changed = (user.nombre, user.rol, user.activo) != (fields.usuario, fields.rol, fields.activo)
    if not changed and hashed is None:
        return summary(user, admin)
    user.nombre, user.rol, user.activo = fields.usuario, fields.rol, fields.activo
    if hashed is not None:
        user.password_hash = hashed
    revoke(db, user)
    AuditChange.record(db, admin, "editar_usuario", "usuario", user.nombre)
    save(db)
    return summary(user, admin)


@router.delete("/{usuario_id}", dependencies=workflow_write_access)
def deactivate_account(usuario_id: int, db: Database, admin: Admin):
    begin_change(db, admin)
    user = target(db, usuario_id)
    if user.id == admin.id:
        raise HTTPException(409, "No puedes desactivar tu cuenta")
    if user.activo:
        user.activo = False
        revoke(db, user)
        AuditChange.record(db, admin, "desactivar_usuario", "usuario", user.nombre)
        save(db)
    return summary(user, admin)
