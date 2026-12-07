from datetime import date, datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, String, UniqueConstraint, false, func, text, true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

ROLES = ("cliente", "encargado", "tecnico", "caja", "administrador")


class User(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        CheckConstraint(
            "rol IN ('cliente', 'encargado', 'tecnico', 'caja', 'administrador')",
            name="usuario_rol_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), unique=True)
    rol: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(Boolean, server_default=true())


class LoginSession(Base):
    __tablename__ = "sesion"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), index=True,
    )
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class FlowVersion(Base):
    __tablename__ = "flujoversion"
    __table_args__ = (
        UniqueConstraint("flujo", "version", name="flujo_version_unica"),
        CheckConstraint("version > 0", name="flujo_version_positiva"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    flujo: Mapped[str] = mapped_column(String(80))
    version: Mapped[int]
    nombre: Mapped[str] = mapped_column(String(120))
    protegido: Mapped[bool] = mapped_column(Boolean, server_default=false())
    archivado: Mapped[bool] = mapped_column(Boolean, server_default=false())


class FlowProcess(Base):
    __tablename__ = "flujoproceso"
    __table_args__ = (
        CheckConstraint("btrim(pantalla) <> ''", name="proceso_pantalla_no_vacia"),
        CheckConstraint(
            "(tipo = 'I' AND modo_pantalla = 'inicio') OR "
            "(tipo = 'F' AND modo_pantalla = 'fin') OR "
            "(tipo IN ('P', 'D') AND modo_pantalla IN ('confirmacion', 'formulario'))",
            name="proceso_modo_pantalla_valido",
        ),
        ForeignKeyConstraint(
            ("version_id", "procesosiguiente"),
            ("flujoproceso.version_id", "flujoproceso.proceso"),
            name="proceso_siguiente_fk",
        ),
        CheckConstraint(
            "(tipo IN ('I', 'P') AND procesosiguiente IS NOT NULL) OR "
            "(tipo IN ('D', 'F') AND procesosiguiente IS NULL)",
            name="proceso_tipo_y_destino",
        ),
    )

    version_id: Mapped[int] = mapped_column(ForeignKey("flujoversion.id"), primary_key=True)
    proceso: Mapped[str] = mapped_column(String(20), primary_key=True)
    descripcion: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(1))
    rol: Mapped[str] = mapped_column(String(20))
    pantalla: Mapped[str] = mapped_column(String(80))
    modo_pantalla: Mapped[str] = mapped_column(String(16))
    procesosiguiente: Mapped[str | None] = mapped_column(String(20))


class FlowCondition(Base):
    __tablename__ = "flujoprocesocondicion"
    __table_args__ = tuple(
        ForeignKeyConstraint(
            ("version_id", column),
            ("flujoproceso.version_id", "flujoproceso.proceso"),
            name=f"condicion_{column}_fk",
        )
        for column in ("proceso", "si", "no")
    )

    version_id: Mapped[int] = mapped_column(primary_key=True)
    proceso: Mapped[str] = mapped_column(String(20), primary_key=True)
    pregunta: Mapped[str] = mapped_column(String(200))
    si: Mapped[str] = mapped_column(String(20))
    no: Mapped[str] = mapped_column(String(20))


class Ticket(Base):
    __tablename__ = "ticket"

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("flujoversion.id"))
    iniciador_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resultado: Mapped[str | None] = mapped_column(String(200))


class Task(Base):
    __tablename__ = "tarea"
    __table_args__ = (
        Index("uq_tarea_ticket_pendiente", "ticket_id", unique=True,
              postgresql_where=text("atendida IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id"), index=True)
    proceso: Mapped[str] = mapped_column(String(20))
    rol: Mapped[str] = mapped_column(String(20))
    asignado_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    atendida: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    destino: Mapped[str | None] = mapped_column(String(20))
    datos: Mapped[dict | None] = mapped_column(JSONB)


class RegisteredCustomer(Base):
    __tablename__ = "cliente_registrado"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id"), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    ci: Mapped[str] = mapped_column(String(30))
    garantia_extra: Mapped[bool]
    codigo: Mapped[str | None] = mapped_column(String(30), unique=True)


class Equipment(Base):
    __tablename__ = "equipo"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('disponible', 'mantenimiento', 'revision', 'baja')", name="equipo_estado_valido",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    estado: Mapped[str] = mapped_column(String(20), server_default="disponible")


class MaintenanceCase(Base):
    __tablename__ = "mantenimiento"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id"), primary_key=True)
    equipo_id: Mapped[int] = mapped_column(ForeignKey("equipo.id"))


class Reservation(Base):
    __tablename__ = "reserva"
    __table_args__ = (CheckConstraint("desde < hasta", name="reserva_fechas_validas"),)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id"), primary_key=True)
    evento: Mapped[str] = mapped_column(String(500))
    desde: Mapped[date]
    hasta: Mapped[date]
    estado: Mapped[str] = mapped_column(String(20), server_default="solicitada")
    retenida_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_centavos: Mapped[int | None]
    detalle: Mapped[str | None] = mapped_column(String(500))
    monto_centavos: Mapped[int | None]
    referencia: Mapped[str | None] = mapped_column(String(120))
    recibo: Mapped[str | None] = mapped_column(String(30), unique=True)


class ReservationEquipment(Base):
    __tablename__ = "reserva_equipo"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("reserva.ticket_id"), primary_key=True)
    equipo_id: Mapped[int] = mapped_column(ForeignKey("equipo.id"), primary_key=True, index=True)


class Rental(Base):
    __tablename__ = "alquiler"
    __table_args__ = (CheckConstraint("desde < hasta", name="alquiler_fechas_validas"),)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id"), primary_key=True)
    equipo_id: Mapped[int] = mapped_column(ForeignKey("equipo.id"), index=True)
    desde: Mapped[date]
    hasta: Mapped[date]
    estado: Mapped[str] = mapped_column(String(20), server_default="solicitado")
    alquiler_centavos: Mapped[int | None]
    garantia_centavos: Mapped[int | None]
    recibo: Mapped[str | None] = mapped_column(String(30), unique=True)
    con_danos: Mapped[bool] = mapped_column(Boolean, server_default=false())
    dano_centavos: Mapped[int] = mapped_column(server_default="0")
    penalidad_centavos: Mapped[int] = mapped_column(server_default="0")
    deuda_centavos: Mapped[int] = mapped_column(server_default="0")
    reembolso_centavos: Mapped[int] = mapped_column(server_default="0")


class NoticeRead(Base):
    __tablename__ = "aviso_leido"

    tarea_id: Mapped[int] = mapped_column(ForeignKey("tarea.id", ondelete="CASCADE"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    leido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InitialLoad(Base):
    __tablename__ = "carga_inicial"

    codigo: Mapped[str] = mapped_column(String(80), primary_key=True)
    aplicada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditChange(Base):
    __tablename__ = "auditoria_cambio"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actor: Mapped[str] = mapped_column(String(80))
    rol: Mapped[str] = mapped_column(String(20))
    accion: Mapped[str] = mapped_column(String(30))
    recurso: Mapped[str] = mapped_column(String(20))
    referencia: Mapped[str] = mapped_column(String(80))
    version: Mapped[int | None]

    @classmethod
    def record(cls, db, user, action, resource, reference, version=None):
        db.add(cls(actor=user.nombre, rol=user.rol, accion=action, recurso=resource,
                   referencia=reference, version=version))

