"""Prórroga: una por noche, contada desde el límite original."""

from datetime import date, datetime, timedelta

from control_horario.logica.horarios import Noche

ANTICIPACION = timedelta(minutes=30)


def limite_de(noche: Noche, usada_en: date | None, prorroga_min: int) -> datetime:
    """Hora desde la que se cierran juegos esa noche."""
    if usada_en == noche.dia:
        return noche.inicio + timedelta(minutes=prorroga_min)
    return noche.inicio


def motivo_rechazo(
    noche: Noche, usada_en: date | None, prorroga_min: int, ahora: datetime
) -> str | None:
    """Por qué no se puede pedir la prórroga ahora, o None si se puede."""
    if usada_en == noche.dia:
        return "Ya usaste la prórroga de esta noche."
    apertura = noche.inicio - ANTICIPACION
    if ahora < apertura:
        return f"Podrás pedir la prórroga desde las {apertura:%H:%M}."
    if ahora >= noche.inicio + timedelta(minutes=prorroga_min):
        return "Ya pasó la hora para pedir la prórroga."
    return None
