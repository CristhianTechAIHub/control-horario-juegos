"""Pausa temporal de los cierres; nunca va más allá del fin de la noche."""

from datetime import datetime, timedelta
from enum import Enum

from control_horario.logica.horarios import Noche

DURACION_MINIMA_MIN = 30


class DuracionPausa(Enum):
    MEDIA_HORA = "30min"
    UNA_HORA = "1h"
    TODA_LA_NOCHE = "noche"


_DURACIONES = {
    DuracionPausa.MEDIA_HORA: timedelta(minutes=DURACION_MINIMA_MIN),
    DuracionPausa.UNA_HORA: timedelta(hours=1),
}


def vencimiento(noche: Noche, duracion: DuracionPausa, ahora: datetime) -> datetime:
    if duracion is DuracionPausa.TODA_LA_NOCHE:
        return noche.fin
    return min(ahora.astimezone(noche.fin.tzinfo) + _DURACIONES[duracion], noche.fin)


def limite_con_pausa(
    noche: Noche, limite: datetime, pausa_hasta: datetime | None, ahora: datetime
) -> datetime | None:
    """Hora desde la que se cierran juegos, o None si la pausa cubre el resto de la noche."""
    if pausa_hasta is None or ahora >= pausa_hasta:
        return limite
    if pausa_hasta >= noche.fin:
        return None
    return max(limite, pausa_hasta)
