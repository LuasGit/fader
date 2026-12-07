import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import LoginSession, User

router = APIRouter(prefix="/auth", tags=["Autenticación"])
password_hasher = PasswordHasher()
dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))
cookie_name = "workflow_session"
session_seconds = 8 * 60 * 60
cookie_secure = os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"
Database = Annotated[Session, Depends(get_db)]
Token = Annotated[str | None, Cookie(alias=cookie_name)]


class Credentials(BaseModel):
    usuario: str = Field(min_length=1, max_length=80)
    clave: str = Field(min_length=1, max_length=256)


class Identity(BaseModel):
    usuario: str
    rol: str


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def identity(user: User) -> Identity:
    return Identity(usuario=user.nombre, rol=user.rol)


@router.post("/login")
def login(credentials: Credentials, response: Response, db: Database) -> Identity:
    user = db.scalar(select(User).where(User.nombre == credentials.usuario, User.activo.is_(True)))
    stored_hash = user.password_hash if user else dummy_hash
    try:
        password_hasher.verify(stored_hash, credentials.clave)
    except VerifyMismatchError:
        raise HTTPException(401, "Credenciales inválidas") from None
    if user is None:
        raise HTTPException(401, "Credenciales inválidas")
    # Recheck under the account lock before issuing a session.
    user = db.get(User, user.id, with_for_update=True, populate_existing=True)
    if user is None or not user.activo or user.password_hash != stored_hash or user.nombre != credentials.usuario:
        raise HTTPException(401, "Credenciales inválidas")

    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.execute(delete(LoginSession).where(LoginSession.vence_en <= now))
    db.add(LoginSession(
        token_hash=token_digest(token),
        usuario_id=user.id,
        vence_en=now + timedelta(seconds=session_seconds),
    ))
    db.commit()
    response.set_cookie(
        cookie_name, token, max_age=session_seconds, httponly=True,
        secure=cookie_secure, samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return identity(user)


def require_user(db: Database, token: Token = None) -> User:
    if token:
        user = db.scalar(
            select(User)
            .join(LoginSession, LoginSession.usuario_id == User.id)
            .where(
                LoginSession.token_hash == token_digest(token),
                LoginSession.vence_en > datetime.now(timezone.utc),
                User.activo.is_(True),
            )
        )
        if user:
            return user
    raise HTTPException(401, "Sesión inválida o vencida")


CurrentUser = Annotated[User, Depends(require_user)]


def require_workflow_header(intent: Annotated[str, Header(alias="X-Workflow-Request")]):
    if intent != "workflow":
        raise HTTPException(400, "X-Workflow-Request debe valer workflow")


workflow_write_access = [Depends(require_workflow_header)]


@router.get("/me")
def me(response: Response, user: CurrentUser) -> Identity:
    response.headers["Cache-Control"] = "no-store"
    return identity(user)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: Database,
    workflow_request: Annotated[str, Header(alias="X-Workflow-Request")],
    token: Token = None,
) -> None:
    if workflow_request != "logout":
        raise HTTPException(400, "Solicitud inválida")
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_digest(token)))
        db.commit()
    response.delete_cookie(cookie_name, httponly=True, secure=cookie_secure, samesite="strict")

