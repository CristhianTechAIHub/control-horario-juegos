"""El programa completo, con un juego ficticio y sin mostrar ventanas."""

import re
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Thread

import pytest
import yaml
from conftest import Lanzar, puerto_libre

from control_horario import cli, principal, rutas
from control_horario.adaptadores import servicio
from control_horario.config import ConfigInvalida

RAIZ = Path(__file__).parents[1]
EJEMPLO = RAIZ / "config" / "config.ejemplo.yaml"


def zona_donde_es_la_una() -> str:
    """Zona fija en la que ahora es la 01:xx, para estar siempre dentro del rango."""
    desfase = (1 - datetime.now(UTC).hour + 11) % 24 - 11
    return f"Etc/GMT{-desfase:+d}"  # en Etc/ el signo va al revés


def escribir_config(datos: Path, juego: str) -> int:
    config = yaml.safe_load(EJEMPLO.read_text(encoding="utf-8"))
    config.update(zona_horaria=zona_donde_es_la_una(), intervalo_seg=1, juegos=[juego])
    config["puerto_web"] = puerto_libre()
    config["horarios"]["viernes_y_sabado"] = config["horarios"]["domingo_a_jueves"]
    (datos / rutas.CONFIG).write_text(yaml.safe_dump(config), encoding="utf-8")
    return int(config["puerto_web"])


@pytest.fixture
def parada() -> Iterator[Event]:
    evento = Event()
    yield evento
    evento.set()


def arrancar(datos: Path, parada: Event) -> Thread:
    hilo = Thread(target=principal.funcionar, args=(datos, parada), daemon=True)
    hilo.start()
    return hilo


def test_programa_completo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parada: Event, lanzar: Lanzar, nombre: str
) -> None:
    mensajes: list[str] = []
    monkeypatch.setattr(principal, "mostrar_mensaje", mensajes.append)
    puerto = escribir_config(tmp_path, nombre)
    ficticio = lanzar(nombre)

    hilo = arrancar(tmp_path, parada)
    ficticio.wait(10)
    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}", timeout=5) as respuesta:
        assert "Control de horario" in respuesta.read().decode()
    parada.set()
    hilo.join(10)

    assert not hilo.is_alive()
    assert mensajes == ["Ya son más de las 22:00, ve a descansar"]
    log = (tmp_path / rutas.LOG).read_text(encoding="utf-8").splitlines()
    assert len(log) == 1 and f"Cierre de {nombre}" in log[0]


def test_si_la_web_falla_los_cierres_siguen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parada: Event, lanzar: Lanzar, nombre: str
) -> None:
    def falla(*_: object) -> None:
        raise OSError("puerto ocupado")

    monkeypatch.setattr(principal, "mostrar_mensaje", lambda _: None)
    monkeypatch.setattr(principal, "crear_servidor", falla)
    escribir_config(tmp_path, nombre)
    ficticio = lanzar(nombre)
    hilo = arrancar(tmp_path, parada)
    ficticio.wait(10)
    parada.set()
    hilo.join(10)
    assert "Página local no disponible" in (tmp_path / rutas.LOG).read_text(encoding="utf-8")


def test_config_invalida_no_arranca_y_queda_en_el_log(tmp_path: Path) -> None:
    (tmp_path / rutas.CONFIG).write_text("juegos: []", encoding="utf-8")
    with pytest.raises(ConfigInvalida):
        principal.funcionar(tmp_path, Event())
    assert "Configuración inválida" in (tmp_path / rutas.LOG).read_text(encoding="utf-8")


def test_validar_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["validar-config", str(EJEMPLO)]) == 0
    assert "correcta" in capsys.readouterr().out
    assert cli.main(["validar-config", str(tmp_path / "no_existe.yaml")]) == 1
    assert "no se pudo leer" in capsys.readouterr().out


@pytest.mark.parametrize("guion", ["instalar.ps1", "desinstalar.ps1"])
def test_los_guiones_usan_el_mismo_nombre_y_carpeta(guion: str) -> None:
    texto = (RAIZ / "instalador" / guion).read_text(encoding="utf-8-sig")
    encontrado = re.search(r"\$Nombre = '([^']+)'", texto)
    assert encontrado and encontrado[1] == servicio.NOMBRE == rutas.DATOS.name


@pytest.mark.parametrize("guion", ["preparar.ps1", "instalar.ps1", "desinstalar.ps1"])
def test_los_guiones_llevan_bom(guion: str) -> None:
    """Sin BOM, PowerShell 5.1 estropea las tildes."""
    assert (RAIZ / "instalador" / guion).read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.parametrize("guion", ["preparar.ps1", "instalar.ps1"])
def test_los_guiones_aislan_python(guion: str) -> None:
    """Sin -I se cargarían paquetes de la carpeta personal de quien lo ejecuta."""
    texto = (RAIZ / "instalador" / guion).read_text(encoding="utf-8-sig")
    assert texto.count("-m control_horario.") == texto.count("-I -m control_horario.") > 0


def test_el_servicio_avisa_a_windows_antes_de_parar(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin el aviso, Stop-Service y el instalador daban error al actualizar."""
    instancia = servicio.Servicio.__new__(servicio.Servicio)  # sin registrarlo en Windows
    instancia._parada = Event()
    avisos: list[tuple[int, bool]] = []

    def informar(estado: int, waitHint: int) -> None:
        avisos.append((estado, instancia._parada.is_set()))

    monkeypatch.setattr(instancia, "ReportServiceStatus", informar)
    instancia.SvcStop()
    assert avisos == [(servicio.win32service.SERVICE_STOP_PENDING, False)]
    assert instancia._parada.is_set()
