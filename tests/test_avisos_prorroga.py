from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from control_horario.logica.avisos import AvisosDados, avisar, minutos_restantes
from control_horario.logica.horarios import Noche
from control_horario.logica.prorroga import limite_de, motivo_rechazo

LIMA = ZoneInfo("America/Lima")
DIA = date(2026, 1, 7)
LIMITE = datetime(2026, 1, 7, 22, 0, tzinfo=LIMA)
NOCHE = Noche(DIA, LIMITE, LIMITE + timedelta(hours=8))


def hora(texto: str) -> datetime:
    return datetime.combine(DIA, time.fromisoformat(texto), LIMA)


@pytest.mark.parametrize(
    ("texto", "minutos"),
    [("21:30", 30), ("21:30:19", 30), ("21:31", 29), ("21:59:59", 1), ("22:00", 0)],
)
def test_minutos_restantes(texto: str, minutos: int) -> None:
    assert minutos_restantes(LIMITE, hora(texto)) == minutos


@pytest.mark.parametrize(
    ("texto", "dados", "esperados"),
    [
        ("21:29:59", set(), None),
        ("21:30", set(), {30}),
        ("21:30:20", {30}, None),
        ("21:50", {30}, {30, 10}),
        ("21:58", {30, 10}, {30, 10, 2}),
        ("21:59", {30, 10, 2}, None),
        ("21:55", set(), {30, 10}),  # juego abierto tarde: un solo aviso
        ("22:00", set(), None),
    ],
)
def test_avisar(texto: str, dados: set[int], esperados: set[int] | None) -> None:
    resultado = avisar((30, 10, 2), LIMITE, hora(texto), AvisosDados(LIMITE, frozenset(dados)))
    assert (resultado and set(resultado.umbrales)) == esperados


def test_un_limite_nuevo_reinicia_los_avisos() -> None:
    previos = AvisosDados(LIMITE, frozenset({30, 10, 2}))
    nuevo = LIMITE + timedelta(minutes=15)
    assert avisar((30, 10, 2), nuevo, hora("22:05"), previos) == AvisosDados(
        nuevo, frozenset({30, 10})
    )


def test_la_prorroga_solo_mueve_el_limite_de_su_noche() -> None:
    assert limite_de(NOCHE, None, 15) == LIMITE
    assert limite_de(NOCHE, DIA - timedelta(days=1), 15) == LIMITE
    assert limite_de(NOCHE, DIA, 15) == hora("22:15")


@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        ("21:29:59", "desde las 21:30"),
        ("21:30", None),
        ("22:05", None),
        ("22:14:59", None),
        ("22:15", "Ya pasó"),
    ],
)
def test_cuando_se_puede_pedir(texto: str, motivo: str | None) -> None:
    resultado = motivo_rechazo(NOCHE, None, 15, hora(texto))
    assert resultado is None if motivo is None else motivo in (resultado or "")


def test_no_hay_segunda_prorroga() -> None:
    assert "Ya usaste" in (motivo_rechazo(NOCHE, DIA, 15, hora("22:05")) or "")
