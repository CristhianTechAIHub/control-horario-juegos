"""Log en archivo: solo cierres, prórrogas, pausas y errores."""

import logging
from datetime import datetime, tzinfo
from logging.handlers import RotatingFileHandler
from pathlib import Path

NOMBRE = "control_horario"
TAMANO_MAXIMO = 1_000_000
COPIAS = 3


class _FormatoConZona(logging.Formatter):
    """Usa la zona configurada, porque la de Windows se puede cambiar."""

    def __init__(self, zona: tzinfo) -> None:
        super().__init__("%(asctime)s %(levelname)s %(message)s")
        self._zona = zona

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        return datetime.fromtimestamp(record.created, self._zona).isoformat(" ", "seconds")


def crear_registro(ruta: Path, zona: tzinfo) -> logging.Logger:
    manejador = RotatingFileHandler(
        ruta, maxBytes=TAMANO_MAXIMO, backupCount=COPIAS, encoding="utf-8"
    )
    manejador.setFormatter(_FormatoConZona(zona))
    registro = logging.getLogger(NOMBRE)
    for anterior in registro.handlers[:]:
        registro.removeHandler(anterior)
        anterior.close()
    registro.addHandler(manejador)
    registro.setLevel(logging.INFO)
    registro.propagate = False
    return registro
