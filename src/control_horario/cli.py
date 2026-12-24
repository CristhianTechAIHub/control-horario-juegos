"""Comandos de administrador: python -I -m control_horario.cli <comando>"""

import argparse
from getpass import getpass
from pathlib import Path

from win32com.shell import shell

from control_horario import rutas
from control_horario.adaptadores.contrasena import ContrasenaError, guardar
from control_horario.config import ConfigInvalida, cargar_config


def definir_contrasena(ruta: Path) -> str | None:
    """Pide la contraseña sin mostrarla y devuelve el error, si lo hay."""
    if not shell.IsUserAnAdmin():
        return "Abre la terminal como administrador para definir la contraseña."
    if not ruta.parent.is_dir():
        return f"No existe {ruta.parent}. Instala primero el programa."
    contrasena = getpass("Contraseña nueva: ")
    if getpass("Repítela: ") != contrasena:
        return "Las contraseñas no coinciden."
    try:
        guardar(ruta, contrasena)
    except ContrasenaError as error:
        return f"Error: {error}"
    return None


def validar_config(ruta: Path) -> str | None:
    try:
        cargar_config(ruta)
    except ConfigInvalida as error:
        return f"Configuración inválida: {error}"
    return None


def main(argumentos: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(prog="control_horario")
    comandos = analizador.add_subparsers(dest="comando", required=True)
    comandos.add_parser("definir-contrasena", help="define o cambia la contraseña de la pausa")
    validar = comandos.add_parser("validar-config", help="comprueba el archivo YAML")
    validar.add_argument("ruta", nargs="?", type=Path, default=rutas.DATOS / rutas.CONFIG)
    opciones = analizador.parse_args(argumentos)

    if opciones.comando == "validar-config":
        error, exito = validar_config(opciones.ruta), "Configuración correcta."
    else:
        error, exito = definir_contrasena(rutas.DATOS / rutas.HASH), "Contraseña guardada."
    print(error or exito)
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main())
