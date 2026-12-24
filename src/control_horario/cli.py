"""Comando de administrador: python -m control_horario.cli definir-contrasena"""

import argparse
from getpass import getpass

from win32com.shell import shell

from control_horario import rutas
from control_horario.adaptadores.contrasena import ContrasenaError, guardar


def definir_contrasena() -> str | None:
    """Pide la contraseña sin mostrarla y devuelve el error, si lo hay."""
    if not shell.IsUserAnAdmin():
        return "Abre la terminal como administrador para definir la contraseña."
    if not rutas.DATOS.is_dir():
        return f"No existe {rutas.DATOS}. Instala primero el programa."
    contrasena = getpass("Contraseña nueva: ")
    if getpass("Repítela: ") != contrasena:
        return "Las contraseñas no coinciden."
    try:
        guardar(rutas.HASH, contrasena)
    except ContrasenaError as error:
        return f"Error: {error}"
    return None


def main(argumentos: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(prog="control_horario")
    analizador.add_argument("comando", choices=["definir-contrasena"])
    analizador.parse_args(argumentos)
    error = definir_contrasena()
    print(error or "Contraseña guardada.")
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main())
