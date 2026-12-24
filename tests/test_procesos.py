"""Solo se cierran procesos ficticios lanzados aquí, con un nombre único por prueba."""

import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import psutil
import pytest

from control_horario.adaptadores.procesos import Cierre, buscar_juegos, cerrar_juegos

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="requiere Windows")

Lanzar = Callable[[str], subprocess.Popen[bytes]]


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


def pids(nombres: list[str]) -> set[int]:
    return {juego.proceso.pid for juego in buscar_juegos(nombres)}


def test_no_encuentra_juegos_cerrados(nombre: str) -> None:
    assert buscar_juegos([nombre]) == []
    assert buscar_juegos([]) == []


def test_detecta_sin_distinguir_mayusculas(lanzar: Lanzar, nombre: str) -> None:
    ficticio = lanzar(nombre)
    assert pids([nombre.upper()]) == {ficticio.pid}


def test_no_confunde_nombres_parecidos(lanzar: Lanzar, nombre: str) -> None:
    lanzar(nombre)
    raiz = nombre.removesuffix(".exe")
    assert pids([raiz, f"{raiz}2.exe", raiz[:-1] + ".exe"]) == set()


def test_cierra_todas_las_instancias_y_nada_mas(lanzar: Lanzar, nombre: str) -> None:
    primero, segundo = lanzar(nombre), lanzar(nombre)
    ajeno = lanzar(f"Otro-{nombre}")

    cierres = cerrar_juegos(buscar_juegos([nombre]))

    assert {(c.nombre, c.pid, c.error) for c in cierres} == {
        (nombre, primero.pid, None),
        (nombre, segundo.pid, None),
    }
    assert primero.wait(5) is not None and segundo.wait(5) is not None
    assert buscar_juegos([nombre]) == []
    assert ajeno.poll() is None


def test_omite_el_juego_que_termino_solo(lanzar: Lanzar, nombre: str) -> None:
    ficticio = lanzar(nombre)
    juegos = buscar_juegos([nombre])
    ficticio.kill()
    ficticio.wait(5)
    assert cerrar_juegos(juegos) == []


def test_informa_si_windows_deniega_y_cierra_los_demas(
    lanzar: Lanzar, nombre: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    protegido, normal = lanzar(nombre), lanzar(nombre)
    terminar = psutil.Process.terminate

    def terminar_o_denegar(proceso: psutil.Process) -> None:
        if proceso.pid == protegido.pid:
            raise psutil.AccessDenied(proceso.pid)
        terminar(proceso)

    monkeypatch.setattr(psutil.Process, "terminate", terminar_o_denegar)
    cierres = {c.pid: c for c in cerrar_juegos(buscar_juegos([nombre]), espera_seg=0.5)}

    assert cierres[protegido.pid].error == "Windows denegó el acceso"
    assert cierres[normal.pid].error is None
    assert protegido.poll() is None


def test_informa_si_no_termina_a_tiempo(
    lanzar: Lanzar, nombre: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ficticio = lanzar(nombre)
    monkeypatch.setattr(psutil.Process, "terminate", lambda _: None)
    cierres = cerrar_juegos(buscar_juegos([nombre]), espera_seg=0.1)
    assert cierres == [Cierre(nombre, ficticio.pid, "no terminó a tiempo")]
