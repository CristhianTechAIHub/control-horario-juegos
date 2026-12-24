"""Contraseña guardada únicamente como hash Argon2."""

from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

LARGO_MINIMO = 8
LARGO_MAXIMO = 128


class ContrasenaError(Exception):
    """No se pudo guardar o comprobar; el mensaje nunca incluye la contraseña."""


def guardar(ruta: Path, contrasena: str) -> None:
    if not LARGO_MINIMO <= len(contrasena) <= LARGO_MAXIMO:
        raise ContrasenaError(
            f"la contraseña debe tener entre {LARGO_MINIMO} y {LARGO_MAXIMO} caracteres"
        )
    temporal = ruta.with_suffix(".tmp")
    try:
        temporal.write_text(PasswordHasher().hash(contrasena), encoding="ascii")
        temporal.replace(ruta)
    except OSError as error:
        raise ContrasenaError(f"no se pudo guardar {ruta}: {error!r}") from error


def verificar(ruta: Path, contrasena: str) -> bool:
    """Lee el hash cada vez, para que un cambio valga sin reiniciar el servicio."""
    try:
        return PasswordHasher().verify(ruta.read_text(encoding="ascii"), contrasena)
    except VerifyMismatchError:
        return False
    except FileNotFoundError as error:
        raise ContrasenaError("todavía no se ha definido la contraseña") from error
    except (OSError, UnicodeDecodeError, InvalidHashError, VerificationError) as error:
        raise ContrasenaError(f"no se pudo leer {ruta}: {type(error).__name__}") from error
