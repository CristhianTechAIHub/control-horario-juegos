"""Avisos previos al límite, una sola vez cada uno."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

UN_MINUTO = timedelta(minutes=1)


@dataclass(frozen=True)
class AvisosDados:
    """Avisos ya mostrados para un límite; si el límite cambia, dejan de contar."""

    limite: datetime
    umbrales: frozenset[int] = frozenset()


def minutos_restantes(limite: datetime, ahora: datetime) -> int:
    """Minutos hasta el límite, redondeados hacia arriba."""
    return -((ahora - limite) // UN_MINUTO)


def avisar(
    umbrales: Iterable[int], limite: datetime, ahora: datetime, previos: AvisosDados | None
) -> AvisosDados | None:
    """Avisos que quedan dados si toca mostrar uno ahora, o None si no toca.

    Al abrir un juego tarde se alcanzan varios umbrales a la vez: cuentan como un aviso.
    """
    dados = previos.umbrales if previos and previos.limite == limite else frozenset()
    restantes = minutos_restantes(limite, ahora)
    alcanzados = frozenset(u for u in umbrales if restantes <= u)
    if restantes <= 0 or alcanzados <= dados:
        return None
    return AvisosDados(limite, dados | alcanzados)
