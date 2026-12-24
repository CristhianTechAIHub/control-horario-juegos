"""Cambios de horario y programas desde la página, sobre un YAML temporal."""

import logging
import os
from pathlib import Path

import pytest
from werkzeug.test import TestResponse

from control_horario.adaptadores import procesos
from control_horario.config import ConfigInvalida, cargar_config, guardar_config, interpretar_config, validar_datos
from test_bucle import CONFIG, hora
from test_config import con_cambio
from test_web import CORRECTA, Pagina

VALIDOS = {
    "semana_inicio": "21:00",
    "semana_fin": "06:30",
    "finde_inicio": "23:59",
    "finde_fin": "08:00",
    "juegos": "REPO.exe\r\n\r\n  LeagueClient.exe  \r\n",
}


@pytest.fixture
def pagina(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Pagina:
    caplog.set_level(logging.INFO)
    return Pagina(tmp_path)


def guardar(pagina: Pagina, contrasena: str = CORRECTA, **cambios: str) -> TestResponse:
    return pagina.enviar("/ajustes", contrasena=contrasena, **{**VALIDOS, **cambios})


def test_muestra_los_valores_actuales(pagina: Pagina) -> None:
    texto = pagina.ver("/ajustes")
    for valor in ("22:00", "06:00", "23:30", "07:00", *CONFIG.juegos):
        assert valor in texto


def test_guarda_y_aplica_sin_reiniciar(pagina: Pagina) -> None:
    assert guardar(pagina).status_code == 303
    assert "Ajustes guardados" in pagina.ver()

    config = cargar_config(pagina.ruta_config)
    assert f"{config.horario.domingo_a_jueves.inicio:%H:%M}" == "21:00"
    assert f"{config.horario.viernes_y_sabado.fin:%H:%M}" == "08:00"
    assert config.juegos == ("REPO.exe", "LeagueClient.exe")
    assert (config.avisos_min, config.puerto_web) == (CONFIG.avisos_min, CONFIG.puerto_web)
    # El control en marcha ya usa el límite nuevo.
    assert pagina.escena.control.limite(hora("20:00")) == hora("21:00")
    assert pagina.escena.control.config == config


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"semana_inicio": "00:00"}, "23:59"),
        ({"semana_inicio": ""}, "domingo_a_jueves.inicio"),
        ({"finde_fin": "25:00"}, "viernes_y_sabado.fin"),
        ({"juegos": "  \n"}, "juegos"),
        ({"juegos": "REPO"}, "juego.exe"),
        ({"juegos": "explorer.exe"}, "programa de Windows"),
    ],
)
def test_un_error_no_cambia_nada(
    pagina: Pagina, cambios: dict[str, str], mensaje: str
) -> None:
    antes = pagina.ruta_config.read_bytes()
    respuesta = guardar(pagina, **cambios)
    assert respuesta.status_code == 400
    assert mensaje in respuesta.text and cambios.get("finde_fin", "08:00") in respuesta.text
    assert CORRECTA not in respuesta.text
    assert pagina.ruta_config.read_bytes() == antes
    assert pagina.escena.control.config == CONFIG


def test_exige_contrasena_y_comparte_el_bloqueo(pagina: Pagina) -> None:
    antes = pagina.ruta_config.read_bytes()
    for _ in range(5):
        assert "Contraseña incorrecta." in guardar(pagina, contrasena="incorrecta").text
    assert "Demasiados intentos" in guardar(pagina).text
    assert "Demasiados intentos" in pagina.pausar(CORRECTA)
    assert pagina.ruta_config.read_bytes() == antes


def test_exige_csrf(pagina: Pagina) -> None:
    assert guardar(pagina, csrf="falso").status_code == 403
    assert pagina.escena.control.config == CONFIG


def test_escapa_lo_escrito(pagina: Pagina) -> None:
    texto = guardar(pagina, juegos="</textarea><script>x</script>").text
    assert "<script>" not in texto


def test_no_poder_guardar_no_cambia_nada(
    pagina: Pagina, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def falla(*_: object) -> None:
        raise OSError("disco lleno")

    monkeypatch.setattr("control_horario.ajustes.guardar_config", falla)
    assert "Avisa a un administrador" in guardar(pagina).text
    assert pagina.escena.control.config == CONFIG
    assert "Ajustes no guardados" in caplog.text


@pytest.mark.parametrize("juego", ["raro #1.exe", "'comillas'.exe", "ñandú & cía.exe", "- a.exe"])
def test_el_archivo_guardado_se_lee_igual(tmp_path: Path, juego: str) -> None:
    datos = {
        "zona_horaria": "America/Lima",
        "horarios": {
            "domingo_a_jueves": {"inicio": "22:00", "fin": "06:00"},
            "viernes_y_sabado": {"inicio": "23:30", "fin": "07:00"},
        },
        "avisos_min": [5],
        "prorroga_min": 10,
        "intervalo_seg": 15,
        "puerto_web": 9000,
        "juegos": [juego, "x" * 200 + ".exe"],
    }
    config = validar_datos(datos)
    guardar_config(tmp_path / "config.yaml", config)
    assert cargar_config(tmp_path / "config.yaml") == config
    assert [p.name for p in tmp_path.iterdir()] == ["config.yaml"]


@pytest.mark.parametrize("nombre", ["csrss.exe", "Explorer.EXE", "MsMpEng.exe"])
def test_rechaza_programas_de_windows(nombre: str) -> None:
    with pytest.raises(ConfigInvalida, match="programa de Windows"):
        interpretar_config(con_cambio("juegos", [nombre]))


def test_nunca_se_cierra_a_si_mismo() -> None:
    propio = procesos.psutil.Process(os.getpid()).name()
    assert os.getpid() not in {j.proceso.pid for j in procesos.buscar_juegos([propio])}
