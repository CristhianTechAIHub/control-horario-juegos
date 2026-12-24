from datetime import time
from pathlib import Path
from typing import Any

import pytest
import yaml

from control_horario.config import ConfigInvalida, cargar_config, interpretar_config

EJEMPLO = Path(__file__).parents[1] / "config" / "config.ejemplo.yaml"


def con_cambio(ruta: str, valor: Any) -> str:
    """Configuración de ejemplo con un único valor cambiado."""
    datos = yaml.safe_load(EJEMPLO.read_text(encoding="utf-8"))
    *grupos, clave = ruta.split(".")
    destino = datos
    for grupo in grupos:
        destino = destino[grupo]
    destino[clave] = valor
    return yaml.safe_dump(datos)


def test_carga_el_ejemplo() -> None:
    config = cargar_config(EJEMPLO)
    assert config.horario.domingo_a_jueves.inicio == time(22, 0)
    assert config.horario.domingo_a_jueves.fin == time(6, 0)
    assert config.horario.viernes_y_sabado.inicio == time(23, 30)
    assert config.horario.viernes_y_sabado.fin == time(7, 0)
    assert str(config.horario.zona) == "America/Lima"
    assert config.avisos_min == (30, 10, 2)
    assert config.prorroga_min == 15
    assert config.intervalo_seg == 20
    assert config.puerto_web == 8765
    assert config.juegos == (
        "League of Legends.exe",
        "VALORANT-Win64-Shipping.exe",
        "left4dead2.exe",
        "REPO.exe",
    )


def test_ordena_los_avisos() -> None:
    assert interpretar_config(con_cambio("avisos_min", [2, 30, 10])).avisos_min == (30, 10, 2)


def test_acepta_bom_del_bloc_de_notas(tmp_path: Path) -> None:
    ruta = tmp_path / "config.yaml"
    ruta.write_text(EJEMPLO.read_text(encoding="utf-8"), encoding="utf-8-sig")
    assert cargar_config(ruta) == cargar_config(EJEMPLO)


@pytest.mark.parametrize(
    ("ruta", "valor", "mensaje"),
    [
        ("zona_horaria", "America/Inexistente", "zona_horaria"),
        ("zona_horaria", "../Lima", "zona_horaria"),
        ("zona_horaria", "America", "zona_horaria"),
        ("zona_horaria", None, "zona_horaria"),
        ("horarios", None, "horarios"),
        ("horarios.domingo_a_jueves", {"inicio": "22:00"}, "faltan fin"),
        ("horarios.domingo_a_jueves.inicio", "24:00", "domingo_a_jueves.inicio"),
        ("horarios.domingo_a_jueves.inicio", "22:60", "domingo_a_jueves.inicio"),
        ("horarios.domingo_a_jueves.inicio", "10pm", "domingo_a_jueves.inicio"),
        ("horarios.domingo_a_jueves.inicio", "22:00\n", "domingo_a_jueves.inicio"),
        ("horarios.viernes_y_sabado.fin", "7:00", "viernes_y_sabado.fin"),
        ("horarios.domingo_a_jueves.fin", "23:00", "cruzar la medianoche"),
        ("horarios.domingo_a_jueves.fin", "22:00", "cruzar la medianoche"),
        ("horarios.viernes_y_sabado", {"inicio": "23:30", "fin": "22:30"}, "superponen"),
        ("avisos_min", [], "avisos_min"),
        ("avisos_min", 30, "avisos_min"),
        ("avisos_min", [30, 0], "avisos_min"),
        ("avisos_min", [30, -2], "avisos_min"),
        ("avisos_min", [30, "10"], "avisos_min"),
        ("avisos_min", [30, True], "avisos_min"),
        ("avisos_min", [10, 10], "repetidos"),
        ("prorroga_min", 0, "prorroga_min"),
        ("prorroga_min", 15.5, "prorroga_min"),
        ("prorroga_min", 450, "prorroga_min"),  # tan larga como la noche más corta
        ("intervalo_seg", 0, "intervalo_seg"),
        ("intervalo_seg", 61, "intervalo_seg"),
        ("puerto_web", 80, "puerto_web"),
        ("puerto_web", 65536, "puerto_web"),
        ("juegos", [], "juegos"),
        ("juegos", "REPO.exe", "juegos"),
        ("juegos", ["REPO"], "juegos"),
        ("juegos", [".exe"], "juegos"),
        ("juegos", ["C:\\Juegos\\REPO.exe"], "juegos"),
        ("juegos", [" REPO.exe"], "juegos"),
        ("juegos", [123], "juegos"),
        ("juegos", ["REPO.exe", "repo.EXE"], "repetidos"),
        ("clave_rara", 1, "clave_rara"),
    ],
)
def test_rechaza_valores_invalidos(ruta: str, valor: Any, mensaje: str) -> None:
    with pytest.raises(ConfigInvalida, match=mensaje):
        interpretar_config(con_cambio(ruta, valor))


@pytest.mark.parametrize(
    "clave",
    ["zona_horaria", "horarios", "avisos_min", "prorroga_min", "intervalo_seg", "puerto_web", "juegos"],
)
def test_rechaza_claves_faltantes(clave: str) -> None:
    datos = yaml.safe_load(EJEMPLO.read_text(encoding="utf-8"))
    del datos[clave]
    with pytest.raises(ConfigInvalida, match=f"faltan {clave}"):
        interpretar_config(yaml.safe_dump(datos))


@pytest.mark.parametrize("texto", ["", "solo texto", "- lista", "juegos: [sin cerrar"])
def test_rechaza_documentos_invalidos(texto: str) -> None:
    with pytest.raises(ConfigInvalida):
        interpretar_config(texto)


def test_explica_la_hora_sin_comillas() -> None:
    texto = EJEMPLO.read_text(encoding="utf-8").replace('"22:00"', "22:00")
    with pytest.raises(ConfigInvalida, match="entre comillas"):
        interpretar_config(texto)


def test_archivo_inexistente(tmp_path: Path) -> None:
    with pytest.raises(ConfigInvalida, match="no se pudo leer"):
        cargar_config(tmp_path / "no_existe.yaml")


def test_archivo_que_no_es_utf8(tmp_path: Path) -> None:
    ruta = tmp_path / "config.yaml"
    ruta.write_bytes(b"\xff\xfe\x00\xd8")
    with pytest.raises(ConfigInvalida, match="no se pudo leer"):
        cargar_config(ruta)
