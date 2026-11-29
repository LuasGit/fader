"""Carga inicial de cuentas, inventario y expedientes para el entorno local."""

import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
import os
from pathlib import Path
import secrets

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import password_hasher
from .db import engine
from .flow_admin import lock_definition
from .live import announce
from .models import Equipment, InitialLoad, Rental, Task, Ticket, User
from .workflow import complete_task, start_ticket

DATASET = "fader_operaciones_v1"
BOLIVIA = timezone(timedelta(hours=-4))

ACCOUNTS = {
    "valeria.quispe": "encargado",
    "diego.mamani": "tecnico",
    "paola.flores": "caja",
    "andres.rojas": "administrador",
    "mateo.mercado": "cliente",
    "camila.rojas": "cliente",
    "lucia.vargas": "cliente",
    "sofia.aguilar": "cliente",
}

INVENTORY = {
    "ALT-101": "Altavoz activo Yamaha DBR12",
    "ALT-102": "Altavoz activo Yamaha DBR12",
    "SUB-201": "Subwoofer activo JBL PRX818XLF",
    "MIX-301": "Mezcladora digital Behringer XR18",
    "MIX-302": "Mezcladora Yamaha MG12XU",
    "MIC-401": "Micrófono dinámico Shure SM58",
    "MIC-402": "Micrófono inalámbrico Sennheiser XSW 1",
    "AMP-501": "Amplificador Crown XLS 1502",
    "MON-601": "Monitor activo Alto TS412",
    "DI-701": "Caja directa Radial ProDI",
}


class Operations:
    def __init__(self, db, users, inventory):
        self.db = db
        self.users = users
        self.actors = {user.rol: user for user in users.values() if user.rol != "cliente"}
        self.inventory = inventory
        self.today = datetime.now(BOLIVIA).date()
        self.background = BackgroundTasks()

    def dates(self, start, end):
        return {"desde": (self.today + timedelta(days=start)).isoformat(),
                "hasta": (self.today + timedelta(days=end)).isoformat()}

    def start(self, slug, owner, fields=None):
        return start_ticket(slug, self.db, self.users[owner], self.background, fields)["ticket_id"]

    def attend(self, ticket_id, steps):
        ticket = self.db.get(Ticket, ticket_id)
        for entry in steps:
            step, fields = (entry, {}) if isinstance(entry, str) else entry
            task = self.db.scalar(select(Task).where(
                Task.ticket_id == ticket_id, Task.atendida.is_(None),
            ))
            if task is None or task.proceso != step:
                raise RuntimeError(f"El ticket {ticket_id} no se encuentra en {step}")
            actor = self.db.get(User, ticket.iniciador_id) if task.rol == "cliente" else self.actors[task.rol]
            complete_task(task.id, self.db, actor, fields, self.background)

    def register(self, username, name, ci, reference, complete=True):
        ticket_id = self.start("registro_cliente", username)
        self.attend(ticket_id, [
            ("p1", {"nombre": name, "ci": ci, "referencia_documental": reference}),
            "p2", ("p3", {"respuesta": complete}),
        ])
        if complete:
            self.attend(ticket_id, ["p5", ("p6", {"respuesta": False}), "p9", "p10", "p11"])
            opened = datetime.now(BOLIVIA).replace(hour=9, minute=0, second=0, microsecond=0)
            self.age_closed_ticket(ticket_id, opened - timedelta(days=25))

    def rental(self, owner, code, start, end, contract, amount, guarantee, payment):
        ticket_id = self.start("alquiler_equipos", owner, {
            "equipo_id": self.inventory[code].id, **self.dates(start, end),
        })
        self.attend(ticket_id, [
            "p1", "p2", "p4", "p5",
            ("p7", {"alquiler_centavos": amount, "garantia_centavos": guarantee,
                     "referencia_contrato": contract}),
            ("p8", {"referencia_firma": contract + "-F"}),
            ("p9", {"monto_centavos": amount + guarantee, "referencia": payment}),
            ("p10", {"respuesta": True}), "p11",
        ])
        return ticket_id

    def age_closed_ticket(self, ticket_id, opened):
        ticket = self.db.get(Ticket, ticket_id)
        tasks = list(self.db.scalars(select(Task).where(Task.ticket_id == ticket_id).order_by(Task.id)))
        ticket.inicio = opened
        cursor = opened
        for task in tasks:
            task.creada = cursor
            if task.proceso == "p16":
                cursor += timedelta(days=1, hours=8)
            else:
                cursor += timedelta(minutes=12)
            task.atendida = cursor
        ticket.fin = cursor
        self.db.flush()

    def populate(self):
        self.register("mateo.mercado", "Mateo Mercado", "LP-8427163", "Expediente de alta RC-124")
        self.register("camila.rojas", "Camila Rojas", "LP-9375208", "Cédula y formulario RC-126")
        self.register("sofia.aguilar", "Sofía Aguilar", "LP-7856419", "Cédula y formulario RC-119")
        self.register("lucia.vargas", "Lucía Vargas", "LP-9614275", "Formulario RC-131", complete=False)

        reservation = self.start("reserva_evento", "camila.rojas", {
            "evento": "Presentación de fin de gestión · Centro Cultural Sopocachi",
            "equipos": [self.inventory[code].id for code in ("ALT-102", "MIX-301", "MIC-402")],
            **self.dates(12, 14),
        })
        self.attend(reservation, [
            "p1", "p2",
            ("p4", {"total_centavos": 185000,
                     "detalle": "Sonorización de sala: altavoz activo, mezcladora digital y micrófono inalámbrico."}),
            ("p5", {"respuesta": True}), "p6",
        ])

        self.rental("mateo.mercado", "SUB-201", 5, 7, "AL-0184", 75000, 35000, "TRF-76482")
        maintenance = self.start("mantenimiento_equipo", "valeria.quispe", {
            "equipo_id": self.inventory["AMP-501"].id,
        })
        self.attend(maintenance, [
            ("p1", {"falla": "El canal derecho pierde señal después de unos minutos de uso."}),
            ("p2", {"diagnostico": "Conector de salida intermitente; requiere cambio y prueba bajo carga."}),
            ("p3", {"respuesta": True}),
            ("p4", {"repuestos_centavos": 18500, "mano_obra_centavos": 12000}),
        ])
        closed = self.rental("sofia.aguilar", "MIX-302", 0, 2, "AL-0178", 45000, 20000, "TRF-75143")
        self.attend(closed, [
            "p12", ("p13", {"respuesta": True}), "p15", "p16", "p17", "p18",
            ("p19", {"respuesta": True}), ("p21", {"penalidad_centavos": 0}),
            ("p22", {"monto_centavos": 0}), "p24", "p25",
        ])
        # La lógica de alta valida fechas vigentes. Solo el expediente cerrado
        # se traslada al pasado para mostrar una devolución histórica.
        rental = self.db.get(Rental, closed)
        rental.desde -= timedelta(days=9)
        rental.hasta -= timedelta(days=9)
        opened = datetime.combine(rental.desde, datetime.min.time(), BOLIVIA) + timedelta(hours=8)
        self.age_closed_ticket(closed, opened)


def load(passwords, access_file=None):
    created_file = False
    try:
        with engine.begin() as connection:
            # Los commits de las operaciones liberan sus savepoints. La carga
            # completa queda confirmada únicamente al salir de engine.begin.
            with Session(bind=connection, expire_on_commit=False,
                         join_transaction_mode="create_savepoint") as db:
                lock_definition(db, "carga_inicial_fader")
                if db.get(InitialLoad, DATASET):
                    return False
                usernames = list(db.scalars(select(User.nombre).where(User.nombre.in_(ACCOUNTS))))
                codes = list(db.scalars(select(Equipment.codigo).where(Equipment.codigo.in_(INVENTORY))))
                if usernames or codes:
                    raise RuntimeError("Ya existen registros con estos códigos o usuarios: " +
                                       ", ".join([*usernames, *codes]))
                users = {
                    name: User(nombre=name, rol=role, password_hash=password_hasher.hash(passwords[name]))
                    for name, role in ACCOUNTS.items()
                }
                inventory = {code: Equipment(codigo=code, nombre=name) for code, name in INVENTORY.items()}
                db.add_all([*users.values(), *inventory.values()])
                db.flush()
                Operations(db, users, inventory).populate()
                db.add(InitialLoad(codigo=DATASET))
                db.commit()
                if access_file:
                    fd = os.open(access_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    created_file = True
                    with os.fdopen(fd, "w", encoding="utf-8") as file:
                        file.write("Fader | Acceso local\nhttp://localhost:3000\n\n")
                        for name, role in ACCOUNTS.items():
                            file.write(f"{role}: {name}\nContraseña: {passwords[name]}\n\n")
    except Exception:
        if created_file:
            access_file.unlink(missing_ok=True)
        raise
    announce(set(), set(ACCOUNTS.values()))
    return True


def main():
    parser = argparse.ArgumentParser(description="Carga cuentas, equipos y trámites iniciales de Fader.")
    parser.add_argument("--archivo-acceso", type=Path, help="Genera claves individuales y las guarda aquí.")
    args = parser.parse_args()
    if args.archivo_acceso:
        passwords = {name: secrets.token_urlsafe(18) for name in ACCOUNTS}
    else:
        password = getpass("Clave inicial para las cuentas locales (mínimo 12 caracteres): ")
        if not 12 <= len(password) <= 256 or password != getpass("Repite la clave: "):
            parser.error("Usa una clave válida y confirma que coincida.")
        passwords = dict.fromkeys(ACCOUNTS, password)
    try:
        created = load(passwords, args.archivo_acceso)
    except (HTTPException, OSError, RuntimeError) as error:
        parser.exit(1, "Carga cancelada. " + str(error) + "\n")
    except IntegrityError:
        parser.exit(1, "Carga cancelada. Se encontró un registro en conflicto.\n")
    if created:
        print(f"Carga inicial aplicada: {len(ACCOUNTS)} cuentas y {len(INVENTORY)} equipos.")
        if args.archivo_acceso:
            print(f"Credenciales guardadas en {args.archivo_acceso}.")
    else:
        print("La carga inicial ya está aplicada.")


if __name__ == "__main__":
    main()

