import logging
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from control_horario.adaptadores import mensajes
from control_horario.adaptadores.almacen import Almacen, AlmacenError
from control_horario.adaptadores.registro import crear_registro

DIA = date(2026, 1, 7)


def test_almacen_conserva_la_prorroga(tmp_path: Path) -> None:
    ruta = tmp_path / "estado.json"
    assert Almacen(ruta).leer_prorroga() is None
    Almacen(ruta).guardar_prorroga(DIA)
    assert Almacen(ruta).leer_prorroga() == DIA
    assert [p.name for p in tmp_path.iterdir()] == ["estado.json"]


@pytest.mark.parametrize("texto", ["", "{", "[]", "{}", '{"prorroga": 5}', '{"prorroga": "ayer"}'])
def test_almacen_danado(tmp_path: Path, texto: str) -> None:
    ruta = tmp_path / "estado.json"
    ruta.write_text(texto, encoding="utf-8")
    with pytest.raises(AlmacenError):
        Almacen(ruta).leer_prorroga()


def test_almacen_que_no_puede_guardar(tmp_path: Path) -> None:
    with pytest.raises(AlmacenError):
        Almacen(tmp_path / "no_existe" / "estado.json").guardar_prorroga(DIA)


def test_registro_usa_la_zona_configurada(tmp_path: Path) -> None:
    ruta = tmp_path / "control.log"
    registro = crear_registro(ruta, ZoneInfo("America/Lima"))
    registro.info("Prórroga")
    crear_registro(ruta, ZoneInfo("America/Lima")).info("Cierre")  # no duplica líneas
    for manejador in registro.handlers[:]:
        manejador.close()
        registro.removeHandler(manejador)
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert [linea.split(" ", 2)[2] for linea in lineas] == ["INFO Prórroga", "INFO Cierre"]
    assert all("-05:00" in linea for linea in lineas)
    assert not logging.getLogger("control_horario").propagate


def test_mensaje_solo_en_la_sesion_activa_y_sin_esperar(monkeypatch: pytest.MonkeyPatch) -> None:
    enviados: list[tuple[Any, ...]] = []
    sesiones = [
        {"SessionId": 0, "State": mensajes.win32ts.WTSDisconnected},
        {"SessionId": 3, "State": mensajes.win32ts.WTSActive},
    ]
    monkeypatch.setattr(mensajes.win32ts, "WTSEnumerateSessions", lambda _: sesiones)
    monkeypatch.setattr(mensajes.win32ts, "WTSSendMessage", lambda *a: enviados.append(a))
    mensajes.mostrar_mensaje("Hola")
    assert [(a[1], a[2], a[3], a[6]) for a in enviados] == [(3, mensajes.TITULO, "Hola", False)]
