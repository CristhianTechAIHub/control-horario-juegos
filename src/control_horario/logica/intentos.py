"""Límite de contraseñas incorrectas seguidas."""

from datetime import datetime, timedelta

MAXIMO = 5
BLOQUEO = timedelta(minutes=5)


class LimiteIntentos:
    def __init__(self) -> None:
        self._fallos = 0
        self._bloqueado_hasta: datetime | None = None

    def bloqueado(self, ahora: datetime) -> bool:
        return self._bloqueado_hasta is not None and ahora < self._bloqueado_hasta

    def anotar(self, correcta: bool, ahora: datetime) -> None:
        self._bloqueado_hasta = None
        self._fallos = 0 if correcta else self._fallos + 1
        if self._fallos >= MAXIMO:
            self._fallos = 0
            self._bloqueado_hasta = ahora + BLOQUEO
