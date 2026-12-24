"""Detección y cierre de juegos por el nombre de su ejecutable.

Solo se consulta el nombre de cada proceso. No se usan `cmdline()` ni `environ()`
porque leen la memoria del proceso, algo que un anti-cheat puede considerar sospechoso.
"""

import os
import time
from collections.abc import Iterable
from dataclasses import dataclass

import psutil

ESPERA_CIERRE_SEG = 5.0


@dataclass(frozen=True)
class Juego:
    """Proceso abierto cuyo nombre está en la lista."""

    nombre: str
    proceso: psutil.Process


@dataclass(frozen=True)
class Cierre:
    """Resultado de intentar cerrar un juego; `error` es None si se cerró."""

    nombre: str
    pid: int
    error: str | None = None


def buscar_juegos(nombres: Iterable[str]) -> list[Juego]:
    """Juegos abiertos, comparando el nombre completo sin distinguir mayúsculas."""
    buscados = {nombre.casefold() for nombre in nombres}
    abiertos = []
    for proceso in psutil.process_iter(["name"]):
        nombre = proceso.info["name"]  # None si Windows no permite consultarlo
        # El propio control se llama python.exe: no debe cerrarse a sí mismo.
        if nombre and nombre.casefold() in buscados and proceso.pid != os.getpid():
            abiertos.append(Juego(nombre, proceso))
    return abiertos


def cerrar_juegos(
    juegos: Iterable[Juego], espera_seg: float = ESPERA_CIERRE_SEG
) -> list[Cierre]:
    """Cierra los juegos y espera, como máximo `espera_seg` en total, a que terminen.

    Se omiten los que ya habían terminado por su cuenta. Un fallo con un juego no
    impide cerrar los demás.
    """
    pedidos = [(juego, _pedir_cierre(juego)) for juego in juegos]
    limite = time.monotonic() + espera_seg
    return [
        Cierre(juego.nombre, juego.proceso.pid, _comprobar(juego, error, limite))
        for juego, error in pedidos
        if not isinstance(error, psutil.NoSuchProcess)
    ]


def _pedir_cierre(juego: Juego) -> psutil.Error | OSError | None:
    """Pide el cierre y devuelve el error, si lo hay. psutil evita los PID reutilizados."""
    try:
        juego.proceso.terminate()
    except (psutil.Error, OSError) as error:
        return error
    return None


def _comprobar(juego: Juego, error: Exception | None, limite: float) -> str | None:
    """Motivo por el que el juego sigue abierto, o None si terminó."""
    try:
        juego.proceso.wait(max(0.0, limite - time.monotonic()))
    except psutil.NoSuchProcess:
        return None
    except psutil.TimeoutExpired:
        return _describir(error) if error else "no terminó a tiempo"
    except (psutil.Error, OSError) as error_espera:
        return _describir(error or error_espera)
    return None


def _describir(error: Exception) -> str:
    if isinstance(error, psutil.AccessDenied):
        return "Windows denegó el acceso"
    return str(error)
