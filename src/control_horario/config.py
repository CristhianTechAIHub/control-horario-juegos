"""Lectura y validación estricta de la configuración YAML."""

import os
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from control_horario.logica.horarios import Horario, Rango

CLAVES = {
    "zona_horaria",
    "horarios",
    "avisos_min",
    "prorroga_min",
    "intervalo_seg",
    "puerto_web",
    "juegos",
}
AVISO_MAXIMO_MIN = 720
INTERVALO_MAXIMO_SEG = 60  # más lento podría saltarse el aviso de 2 min
HORA = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
PUERTO_MINIMO, PUERTO_MAXIMO = 1024, 65535
NOMBRE_EXE = re.compile(r'[^\\/:*?"<>|\x00-\x1f]+\.exe', re.IGNORECASE)


CABECERA = """\
# Las horas van entre comillas y en formato de 24 horas. El rango debe cruzar la medianoche
# y pertenece al día en que empieza. La página local reescribe este archivo al guardar.
"""
# Cerrarlos dejaría Windows inutilizable o sin antivirus.
PROGRAMAS_DE_WINDOWS = frozenset(
    f"{nombre}.exe"
    for nombre in (
        "conhost csrss dwm explorer fontdrvhost logonui lsaiso lsass msmpeng runtimebroker "
        "securityhealthservice services sihost smss spoolsv svchost taskmgr userinit wininit "
        "winlogon"
    ).split()
)


class ConfigInvalida(Exception):
    """La configuración no se puede usar; el mensaje indica qué corregir."""


@dataclass(frozen=True)
class Config:
    horario: Horario
    avisos_min: tuple[int, ...]  # de mayor a menor
    prorroga_min: int
    intervalo_seg: int
    puerto_web: int
    juegos: tuple[str, ...]


def cargar_config(ruta: Path) -> Config:
    return validar_datos(leer_datos(ruta))


def interpretar_config(texto: str) -> Config:
    return validar_datos(_datos_de(texto))


def leer_datos(ruta: Path) -> Any:
    """Contenido del YAML, sin validar."""
    try:
        texto = ruta.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigInvalida(f"no se pudo leer {ruta}: {error}") from error
    return _datos_de(texto)


def _datos_de(texto: str) -> Any:
    try:
        return yaml.safe_load(texto)
    except (yaml.YAMLError, ValueError) as error:
        raise ConfigInvalida(f"YAML mal formado: {error}") from error


def guardar_config(ruta: Path, config: Config) -> None:
    """Escribe en un archivo temporal y lo renombra, para no dejarlo a medias."""
    temporal = ruta.with_suffix(".tmp")
    with temporal.open("w", encoding="utf-8") as archivo:
        archivo.write(_a_yaml(config))
        archivo.flush()
        os.fsync(archivo.fileno())
    temporal.replace(ruta)


def _a_yaml(config: Config) -> str:
    semana, finde = config.horario.domingo_a_jueves, config.horario.viernes_y_sabado
    datos = {
        "zona_horaria": str(config.horario.zona),
        "horarios": {
            "domingo_a_jueves": _horas(semana),
            "viernes_y_sabado": _horas(finde),
        },
        "avisos_min": list(config.avisos_min),
        "prorroga_min": config.prorroga_min,
        "intervalo_seg": config.intervalo_seg,
        "puerto_web": config.puerto_web,
        "juegos": list(config.juegos),
    }
    return CABECERA + yaml.safe_dump(datos, allow_unicode=True, sort_keys=False)


def _horas(rango: Rango) -> dict[str, str]:
    return {"inicio": f"{rango.inicio:%H:%M}", "fin": f"{rango.fin:%H:%M}"}


def validar_datos(datos: Any) -> Config:
    raiz = _mapa(datos, "configuración", CLAVES)
    horario = _horario(raiz["horarios"], _zona(raiz["zona_horaria"]))
    prorroga = _entero(raiz["prorroga_min"], "prorroga_min", _duracion_minima_min(horario) - 1)
    return Config(
        horario=horario,
        avisos_min=_avisos(raiz["avisos_min"]),
        prorroga_min=prorroga,
        intervalo_seg=_entero(raiz["intervalo_seg"], "intervalo_seg", INTERVALO_MAXIMO_SEG),
        puerto_web=_entero(raiz["puerto_web"], "puerto_web", PUERTO_MAXIMO, PUERTO_MINIMO),
        juegos=_juegos(raiz["juegos"]),
    )


def _mapa(valor: Any, nombre: str, claves: set[str]) -> dict[str, Any]:
    if not isinstance(valor, dict):
        raise ConfigInvalida(f"{nombre}: se esperaba un grupo de claves")
    faltan = claves - valor.keys()
    sobran = valor.keys() - claves
    if faltan:
        raise ConfigInvalida(f"{nombre}: faltan {', '.join(sorted(faltan))}")
    if sobran:
        raise ConfigInvalida(f"{nombre}: claves desconocidas {', '.join(sorted(map(str, sobran)))}")
    return valor


def _lista(valor: Any, nombre: str) -> list[Any]:
    if not isinstance(valor, list) or not valor:
        raise ConfigInvalida(f"{nombre}: se esperaba una lista con al menos un elemento")
    return valor


def _entero(valor: Any, nombre: str, maximo: int, minimo: int = 1) -> int:
    # bool es subclase de int, así que "true" pasaría por 1.
    if not isinstance(valor, int) or isinstance(valor, bool) or not minimo <= valor <= maximo:
        raise ConfigInvalida(f"{nombre}: se esperaba un entero entre {minimo} y {maximo}, no {valor!r}")
    return valor


def _zona(valor: Any) -> ZoneInfo:
    if not isinstance(valor, str) or not valor:
        raise ConfigInvalida("zona_horaria: se esperaba un nombre como America/Lima")
    try:
        return ZoneInfo(valor)
    except (KeyError, ValueError, OSError) as error:
        raise ConfigInvalida(f"zona_horaria: no existe {valor!r}") from error


def _hora(valor: Any, nombre: str) -> time:
    # Sin comillas, YAML convierte 22:00 en el número 1320.
    if not isinstance(valor, str) or not (partes := HORA.fullmatch(valor)):
        raise ConfigInvalida(f'{nombre}: se esperaba una hora entre comillas como "22:00", no {valor!r}')
    return time(int(partes[1]), int(partes[2]))


def _rango(valor: Any, nombre: str) -> Rango:
    datos = _mapa(valor, nombre, {"inicio", "fin"})
    inicio = _hora(datos["inicio"], f"{nombre}.inicio")
    fin = _hora(datos["fin"], f"{nombre}.fin")
    try:
        return Rango(inicio, fin)
    except ValueError as error:
        raise ConfigInvalida(f"{nombre}: {error}") from error


def _horario(valor: Any, zona: ZoneInfo) -> Horario:
    datos = _mapa(valor, "horarios", {"domingo_a_jueves", "viernes_y_sabado"})
    entre_semana = _rango(datos["domingo_a_jueves"], "horarios.domingo_a_jueves")
    fin_de_semana = _rango(datos["viernes_y_sabado"], "horarios.viernes_y_sabado")
    try:
        return Horario(entre_semana, fin_de_semana, zona)
    except ValueError as error:
        raise ConfigInvalida(f"horarios: {error}") from error


def _duracion_minima_min(horario: Horario) -> int:
    return min(_duracion_min(horario.domingo_a_jueves), _duracion_min(horario.viernes_y_sabado))


def _duracion_min(rango: Rango) -> int:
    base = datetime.min
    fin = datetime.combine(base, rango.fin) + timedelta(days=1)
    return int((fin - datetime.combine(base, rango.inicio)).total_seconds() // 60)


def _avisos(valor: Any) -> tuple[int, ...]:
    avisos = [_entero(v, "avisos_min", AVISO_MAXIMO_MIN) for v in _lista(valor, "avisos_min")]
    if len(set(avisos)) != len(avisos):
        raise ConfigInvalida("avisos_min: hay valores repetidos")
    return tuple(sorted(avisos, reverse=True))


def _juegos(valor: Any) -> tuple[str, ...]:
    juegos = [_nombre_exe(v) for v in _lista(valor, "juegos")]
    if len({j.casefold() for j in juegos}) != len(juegos):
        raise ConfigInvalida("juegos: hay nombres repetidos")
    return tuple(juegos)


def _nombre_exe(valor: Any) -> str:
    if not isinstance(valor, str) or valor != valor.strip() or not NOMBRE_EXE.fullmatch(valor):
        raise ConfigInvalida(f"juegos: se esperaba un nombre como juego.exe, sin ruta, no {valor!r}")
    if valor.casefold() in PROGRAMAS_DE_WINDOWS:
        raise ConfigInvalida(f"juegos: {valor} es un programa de Windows y no se puede cerrar")
    return valor
