"""Juego ficticio: el único proceso que las pruebas pueden cerrar."""

import os
import shutil
import socket
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

Lanzar = Callable[[str], subprocess.Popen[bytes]]


def puerto_libre() -> int:
    with socket.socket() as enlace:
        enlace.bind(("127.0.0.1", 0))
        return int(enlace.getsockname()[1])


@pytest.fixture
def nombre() -> str:
    return f"JuegoFicticio-{uuid.uuid4().hex}.exe"


@pytest.fixture
def lanzar(tmp_path: Path) -> Iterator[Lanzar]:
    """Lanza una copia de Python con otro nombre, que solo duerme."""
    base = sys.base_prefix
    entorno = {**os.environ, "PYTHONHOME": base, "PATH": f"{base};{os.environ['PATH']}"}
    lanzados: list[subprocess.Popen[bytes]] = []

    def _lanzar(nombre_exe: str) -> subprocess.Popen[bytes]:
        ejecutable = tmp_path / nombre_exe
        if not ejecutable.exists():
            shutil.copy(Path(base) / "python.exe", ejecutable)
        proceso = subprocess.Popen(
            [ejecutable, "-c", "import time; print('listo', flush=True); time.sleep(60)"],
            env=entorno,
            stdout=subprocess.PIPE,
        )
        lanzados.append(proceso)
        assert proceso.stdout is not None
        assert proceso.stdout.readline().strip() == b"listo"
        return proceso

    yield _lanzar
    for proceso in lanzados:
        proceso.kill()
        proceso.communicate()
