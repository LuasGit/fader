import argparse
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from .auth import password_hasher
from .db import SessionLocal
from .models import ROLES, User


def main():
    parser = argparse.ArgumentParser(description="Crea una cuenta del workflow.")
    parser.add_argument("usuario")
    parser.add_argument("rol", choices=ROLES)
    args = parser.parse_args()
    if not 1 <= len(args.usuario) <= 80 or args.usuario != args.usuario.strip():
        parser.error("El usuario debe tener entre 1 y 80 caracteres sin espacios en los extremos.")
    password = getpass("Clave: ")
    if not 12 <= len(password) <= 256:
        parser.error("La clave debe tener entre 12 y 256 caracteres.")
    if password != getpass("Repite la clave: "):
        parser.error("Las claves no coinciden.")

    with SessionLocal() as db:
        db.add(User(nombre=args.usuario, rol=args.rol, password_hash=password_hasher.hash(password)))
        try:
            db.commit()
        except IntegrityError:
            parser.exit(1, "Ya existe una cuenta con ese usuario.\n")
    print(f"Cuenta creada: {args.usuario} ({args.rol}).")


if __name__ == "__main__":
    main()

