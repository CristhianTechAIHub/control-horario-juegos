import ast
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from control_horario.logica import horarios
from control_horario.logica.horarios import Horario, Rango

LIMA = ZoneInfo("America/Lima")
HORARIO = Horario(
    domingo_a_jueves=Rango(time(22), time(6)),
    viernes_y_sabado=Rango(time(23, 30), time(7)),
    zona=LIMA,
)

# Semana de referencia: el miércoles es 7 de enero de 2026.
MIE, JUE, VIE, SAB, DOM, LUN = (date(2026, 1, d) for d in range(7, 13))


def noche_en(dia: date, hora: str) -> date | None:
    """Fecha de la noche restringida vigente, o None si se puede jugar."""
    ahora = datetime.combine(dia, time.fromisoformat(hora), LIMA)
    noche = HORARIO.noche_vigente(ahora)
    return noche.dia if noche else None


def test_dias_de_referencia() -> None:
    assert [d.weekday() for d in (MIE, JUE, VIE, SAB, DOM, LUN)] == [2, 3, 4, 5, 6, 0]


@pytest.mark.parametrize(
    ("dia", "hora", "esperada"),
    [
        (MIE, "21:59", None),
        (MIE, "21:59:59", None),
        (MIE, "22:00", MIE),
        (JUE, "00:30", MIE),
        (JUE, "05:59", MIE),
        (JUE, "05:59:59", MIE),
        (JUE, "06:00", None),
        (JUE, "12:00", None),
    ],
)
def test_limites_entre_semana(dia: date, hora: str, esperada: date | None) -> None:
    assert noche_en(dia, hora) == esperada


@pytest.mark.parametrize(
    ("dia", "hora", "esperada"),
    [
        # Jueves a viernes: rige el horario del jueves hasta las 06:00.
        (JUE, "22:00", JUE),
        (VIE, "00:30", JUE),
        (VIE, "05:59", JUE),
        (VIE, "06:00", None),
        (VIE, "22:00", None),
        (VIE, "23:29", None),
        (VIE, "23:30", VIE),
        # Viernes a sábado: rige el horario del viernes hasta las 07:00.
        (SAB, "00:30", VIE),
        (SAB, "06:00", VIE),
        (SAB, "06:59", VIE),
        (SAB, "07:00", None),
        (SAB, "22:00", None),
        (SAB, "23:30", SAB),
        # Sábado a domingo: rige el sábado hasta las 07:00 y luego el domingo.
        (DOM, "00:30", SAB),
        (DOM, "06:59", SAB),
        (DOM, "07:00", None),
        (DOM, "21:59", None),
        (DOM, "22:00", DOM),
        (LUN, "05:59", DOM),
        (LUN, "06:00", None),
    ],
)
def test_cambios_de_dia(dia: date, hora: str, esperada: date | None) -> None:
    assert noche_en(dia, hora) == esperada


def test_noche_incluye_inicio_y_fin_concretos() -> None:
    noche = HORARIO.noche_de(VIE)
    assert noche.inicio == datetime(2026, 1, 9, 23, 30, tzinfo=LIMA)
    assert noche.fin == datetime(2026, 1, 10, 7, 0, tzinfo=LIMA)


@pytest.mark.parametrize(
    ("dia", "hora", "esperada"),
    [(VIE, "05:59", JUE), (VIE, "06:00", VIE), (VIE, "23:30", VIE), (SAB, "07:00", SAB)],
)
def test_noche_actual_o_proxima(dia: date, hora: str, esperada: date) -> None:
    ahora = datetime.combine(dia, time.fromisoformat(hora), LIMA)
    assert HORARIO.noche_actual_o_proxima(ahora).dia == esperada


def test_convierte_desde_utc() -> None:
    # 03:00 UTC del jueves son las 22:00 del miércoles en Lima.
    assert HORARIO.noche_vigente(datetime(2026, 1, 8, 2, 59, tzinfo=UTC)) is None
    noche = HORARIO.noche_vigente(datetime(2026, 1, 8, 3, 0, tzinfo=UTC))
    assert noche is not None and noche.dia == MIE


def test_rechaza_hora_sin_zona() -> None:
    with pytest.raises(ValueError, match="zona horaria"):
        HORARIO.noche_vigente(datetime(2026, 1, 7, 22, 0))


def test_logica_solo_importa_modulos_puros() -> None:
    permitidos = {"collections.abc", "dataclasses", "datetime", "enum", "control_horario.logica"}
    carpeta = Path(horarios.__file__).parent
    for archivo in carpeta.glob("*.py"):
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Import):
                modulos = [alias.name for alias in nodo.names]
            elif isinstance(nodo, ast.ImportFrom):
                modulos = [nodo.module or ""]
            else:
                continue
            for modulo in modulos:
                assert modulo in permitidos or modulo.startswith("control_horario.logica."), (
                    f"{archivo.name} importa {modulo}"
                )
