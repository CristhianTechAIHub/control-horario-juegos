"""Ubicación de los datos en ProgramData."""

import os
from pathlib import Path

DATOS = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "ControlHorarioJuegos"
CONFIG = "config.yaml"
ESTADO = "estado.json"
LOG = "control.log"
# Carpeta que la cuenta estándar no puede abrir.
HASH = Path("privado") / "contrasena.hash"
