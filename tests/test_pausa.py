import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from control_horario.logica.horarios import Noche
from control_horario.logica.intentos import LimiteIntentos
from control_horario.logica.pausa import DuracionPausa, limite_con_pausa, vencimiento
from test_bucle import Escena, hora, inicios

LIMA = ZoneInfo("America/Lima")
INICIO = datetime(2026, 1, 7, 22, 0, tzinfo=LIMA)
NOCHE = Noche(date(2026, 1, 7), INICIO, INICIO + timedelta(hours=8))


@pytest.fixture
def escena(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Escena:
    caplog.set_level(logging.INFO)
    return Escena(tmp_path)


@pytest.mark.parametrize(
    ("duracion", "ahora", "esperado"),
    [
        (DuracionPausa.MEDIA_HORA, hora("22:10"), hora("22:40")),
        (DuracionPausa.UNA_HORA, hora("23:30"), hora("00:30", 8)),
        (DuracionPausa.TODA_LA_NOCHE, hora("21:00"), hora("06:00", 8)),
        (DuracionPausa.UNA_HORA, hora("05:50", 8), hora("06:00", 8)),  # no pasa del fin
    ],
)
def test_vencimiento(duracion: DuracionPausa, ahora: datetime, esperado: datetime) -> None:
    assert vencimiento(NOCHE, duracion, ahora.astimezone(UTC)) == esperado


def test_vencimiento_se_muestra_en_hora_local() -> None:
    hasta = vencimiento(NOCHE, DuracionPausa.MEDIA_HORA, hora("22:10").astimezone(UTC))
    assert f"{hasta:%H:%M}" == "22:40"


def test_limite_con_pausa() -> None:
    ahora = hora("21:50")
    assert limite_con_pausa(NOCHE, INICIO, None, ahora) == INICIO
    assert limite_con_pausa(NOCHE, INICIO, hora("21:55"), ahora) == INICIO
    assert limite_con_pausa(NOCHE, INICIO, hora("22:20"), ahora) == hora("22:20")
    assert limite_con_pausa(NOCHE, INICIO, hora("22:20"), hora("22:20")) == INICIO
    assert limite_con_pausa(NOCHE, INICIO, NOCHE.fin, ahora) is None


def test_pausa_que_vence_dentro_del_rango(
    escena: Escena, caplog: pytest.LogCaptureFixture
) -> None:
    escena.control.pausar(DuracionPausa.UNA_HORA, hora("21:40"))
    mensajes = escena.simular(hora("21:40"), hora("22:45"))
    assert inicios(mensajes) == [
        "Quedan 10 minutos",
        "Quedan 2 minutos",
        "Ya son más de las 22:00, ve a descansar",
    ]
    assert "22:40" in mensajes[0]
    assert caplog.messages[0] == "Pausa hasta 2026-01-07 22:40"


def test_pausa_toda_la_noche_vence_al_terminar(escena: Escena) -> None:
    escena.control.pausar(DuracionPausa.TODA_LA_NOCHE, hora("21:00"))
    assert escena.simular(hora("21:00"), hora("21:20", 8)) == []
    assert escena.control.estado(hora("06:00", 8)).pausa_hasta is None
    assert len(escena.simular(hora("21:29", 8), hora("22:01", 8))) == 4


def test_pausa_no_sobrevive_al_reinicio(escena: Escena) -> None:
    escena.control.pausar(DuracionPausa.TODA_LA_NOCHE, hora("22:10"))
    escena.reiniciar()
    assert escena.simular(hora("22:11"), hora("22:11")) == [
        "Ya son más de las 22:00, ve a descansar"
    ]


def test_limite_de_intentos() -> None:
    intentos, ahora = LimiteIntentos(), INICIO
    for _ in range(4):
        intentos.anotar(False, ahora)
    assert not intentos.bloqueado(ahora)
    intentos.anotar(True, ahora)  # acertar reinicia la cuenta
    for _ in range(5):
        assert not intentos.bloqueado(ahora)
        intentos.anotar(False, ahora)
    assert intentos.bloqueado(ahora + timedelta(minutes=4, seconds=59))
    assert not intentos.bloqueado(ahora + timedelta(minutes=5))
