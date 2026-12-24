"""Noches simuladas con dobles: ni cierra procesos ni muestra ventanas."""

import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from control_horario.adaptadores.almacen import Almacen
from control_horario.adaptadores.procesos import Cierre, Juego
from control_horario.bucle import Adaptadores, Control, ejecutar
from control_horario.config import cargar_config

LIMA = ZoneInfo("America/Lima")
CONFIG = cargar_config(Path(__file__).parents[1] / "config" / "config.ejemplo.yaml")
CIERRE_22 = "Ya son más de las 22:00, ve a descansar"


def hora(texto: str, dia: int = 7) -> datetime:
    return datetime.fromisoformat(f"2026-01-{dia:02} {texto}").replace(tzinfo=LIMA)


class Escena:
    """PC simulada con, como mucho, un juego abierto."""

    def __init__(self, carpeta: Path) -> None:
        self.abierto = True
        self.error: str | None = None
        self.mensajes: list[str] = []
        self.ruta = carpeta / "estado.json"
        self.registro = logging.getLogger("prueba")
        self.control = self.reiniciar()

    def reiniciar(self) -> Control:
        self.control = Control(
            CONFIG,
            Adaptadores(
                self.buscar, self.cerrar, self.mensajes.append, Almacen(self.ruta), self.registro
            ),
        )
        return self.control

    def buscar(self, nombres: Iterable[str]) -> list[Juego]:
        assert tuple(nombres) == CONFIG.juegos
        proceso = cast(Any, SimpleNamespace(pid=10))
        return [Juego("REPO.exe", proceso)] if self.abierto else []

    def cerrar(self, juegos: Iterable[Juego]) -> list[Cierre]:
        cierres = [Cierre(j.nombre, j.proceso.pid, self.error) for j in juegos]
        self.abierto = self.abierto and self.error is not None
        return cierres

    def simular(self, desde: datetime, hasta: datetime) -> list[str]:
        """Revisa cada 20 s y devuelve los mensajes nuevos."""
        previos = len(self.mensajes)
        while desde <= hasta:
            self.control.revisar(desde)
            desde += timedelta(seconds=CONFIG.intervalo_seg)
        return self.mensajes[previos:]


@pytest.fixture
def escena(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Escena:
    caplog.set_level(logging.INFO)
    return Escena(tmp_path)


def inicios(mensajes: list[str]) -> list[str]:
    return [m.split(" para")[0] for m in mensajes]


def test_noche_completa(escena: Escena, caplog: pytest.LogCaptureFixture) -> None:
    mensajes = escena.simular(hora("21:00:07"), hora("23:00"))
    assert inicios(mensajes) == ["Quedan 30 minutos", "Quedan 10 minutos", "Quedan 2 minutos", CIERRE_22]
    assert caplog.messages == ["Cierre de REPO.exe (PID 10)"]  # los avisos no se registran


def test_sin_juego_no_hay_mensajes_ni_log(escena: Escena, caplog: pytest.LogCaptureFixture) -> None:
    escena.abierto = False
    assert escena.simular(hora("21:00"), hora("23:00")) == []
    assert caplog.messages == []


def test_juego_abierto_tarde_recibe_un_aviso_real(escena: Escena) -> None:
    escena.abierto = False
    escena.simular(hora("21:00"), hora("21:54:40"))
    escena.abierto = True
    assert inicios(escena.simular(hora("21:55"), hora("21:59:40"))) == [
        "Quedan 5 minutos",
        "Quedan 2 minutos",
    ]


def test_reabrir_dentro_del_rango_vuelve_a_cerrar(escena: Escena) -> None:
    assert escena.simular(hora("22:00"), hora("22:05")) == [CIERRE_22]
    escena.abierto = True
    assert escena.simular(hora("00:30", 8), hora("00:31", 8)) == [CIERRE_22]
    escena.abierto = True
    assert escena.simular(hora("06:00", 8), hora("06:05", 8)) == []
    assert escena.abierto


def test_prorroga_retrasa_limite_y_avisos(escena: Escena, caplog: pytest.LogCaptureFixture) -> None:
    escena.simular(hora("21:29"), hora("21:55"))
    respuesta = escena.control.pedir_prorroga(hora("21:55"))
    assert respuesta.concedida and "22:15" in respuesta.mensaje
    assert inicios(escena.simular(hora("21:55:20"), hora("22:20"))) == [
        "Quedan 20 minutos",
        "Quedan 10 minutos",
        "Quedan 2 minutos",
        "Ya son más de las 22:15, ve a descansar",
    ]
    assert caplog.messages[0] == "Prórroga de 15 min: nuevo límite 22:15"


def test_reiniciar_conserva_la_prorroga_y_no_concede_otra(escena: Escena) -> None:
    assert escena.control.pedir_prorroga(hora("22:05")).concedida
    control = escena.reiniciar()
    assert control.limite(hora("22:06")) == hora("22:15")
    assert not control.pedir_prorroga(hora("22:06")).concedida
    # La noche siguiente vuelve a tener el límite normal y su propia prórroga.
    assert control.limite(hora("21:40", 8)) == hora("22:00", 8)
    assert control.pedir_prorroga(hora("21:40", 8)).concedida


def test_sin_guardar_no_hay_prorroga(escena: Escena, caplog: pytest.LogCaptureFixture) -> None:
    escena.ruta.mkdir()  # impide escribir el archivo
    control = escena.reiniciar()
    assert not control.pedir_prorroga(hora("21:40")).concedida
    assert control.limite(hora("21:41")) == hora("22:00")
    assert any("Prórroga no concedida" in m for m in caplog.messages)


def test_juego_que_no_se_cierra_se_anuncia_una_vez(
    escena: Escena, caplog: pytest.LogCaptureFixture
) -> None:
    escena.error = "Windows denegó el acceso"
    assert escena.simular(hora("22:00"), hora("22:10")) == [CIERRE_22]
    assert caplog.messages == ["No se pudo cerrar REPO.exe (PID 10): Windows denegó el acceso"]


def test_fallo_al_mostrar_no_impide_cerrar(
    escena: Escena, caplog: pytest.LogCaptureFixture
) -> None:
    def falla(_: str) -> None:
        raise OSError("sin sesión")

    adaptadores = Adaptadores(
        escena.buscar, escena.cerrar, falla, Almacen(escena.ruta), escena.registro
    )
    Control(CONFIG, adaptadores).revisar(hora("22:00"))
    assert not escena.abierto
    assert "No se pudo mostrar el mensaje" in caplog.messages


def test_el_bucle_sobrevive_a_errores_y_se_detiene(caplog: pytest.LogCaptureFixture) -> None:
    parada = Event()
    vueltas = 0

    def revisar(_: datetime) -> None:
        nonlocal vueltas
        vueltas += 1
        if vueltas == 4:
            parada.set()
        raise OSError("fallo pasajero")

    control = cast(Control, SimpleNamespace(revisar=revisar))
    ejecutar(control, 0, parada, logging.getLogger("prueba"))
    assert vueltas == 4
    assert caplog.messages == ["Error al revisar"]
