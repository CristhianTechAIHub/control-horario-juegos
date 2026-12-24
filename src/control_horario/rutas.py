"""Ubicación de los datos en ProgramData."""

import os
from pathlib import Path

DATOS = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "ControlHorarioJuegos"
HASH = DATOS / "contrasena.hash"
