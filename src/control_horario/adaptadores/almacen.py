"""Estado que debe sobrevivir a un reinicio: la última noche con prórroga."""

import json
import os
from datetime import date
from pathlib import Path


class AlmacenError(Exception):
    """No se pudo leer o guardar el estado."""


class Almacen:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def leer_prorroga(self) -> date | None:
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
            return date.fromisoformat(datos["prorroga"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise AlmacenError(f"no se pudo leer {self._ruta}: {error!r}") from error

    def guardar_prorroga(self, dia: date) -> None:
        """Escribe en un archivo temporal y lo renombra, para no dejarlo a medias."""
        temporal = self._ruta.with_suffix(".tmp")
        try:
            with temporal.open("w", encoding="utf-8") as archivo:
                json.dump({"prorroga": dia.isoformat()}, archivo)
                archivo.flush()
                os.fsync(archivo.fileno())
            temporal.replace(self._ruta)
        except OSError as error:
            raise AlmacenError(f"no se pudo guardar {self._ruta}: {error!r}") from error
