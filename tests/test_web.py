import logging
import re
import socket
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from threading import Thread

import pytest
from conftest import puerto_libre
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from control_horario.adaptadores.contrasena import ContrasenaError
from control_horario.ajustes import Ajustes
from control_horario.config import guardar_config
from control_horario.web.aplicacion import crear_app
from control_horario.web.servidor import crear_servidor
from test_bucle import CONFIG, Escena, hora

PUERTO = puerto_libre()  # el servicio instalado puede estar usando el 8765
BASE = f"http://127.0.0.1:{PUERTO}"
CORRECTA = "ficticia-correcta"


class Pagina:
    def __init__(self, carpeta: Path) -> None:
        self.ahora: datetime = hora("21:45")
        self.escena = Escena(carpeta)
        self.sin_hash = False
        self.ruta_config = carpeta / "config.yaml"
        guardar_config(self.ruta_config, CONFIG)
        self.app = crear_app(
            self.escena.control,
            Ajustes(self.ruta_config, self.escena.control),
            self.verificar,
            PUERTO,
            self.escena.registro,
            lambda: self.ahora,
        )
        self.cliente: FlaskClient = self.app.test_client()

    def verificar(self, contrasena: str) -> bool:
        if self.sin_hash:
            raise ContrasenaError("todavía no se ha definido la contraseña")
        return contrasena == CORRECTA

    def ver(self, ruta: str = "/") -> str:
        return self.cliente.get(ruta, base_url=BASE).text

    def token(self) -> str:
        encontrado = re.search(r'name="csrf" value="([^"]+)"', self.ver())
        assert encontrado
        return encontrado[1]

    def enviar(self, ruta: str, **datos: str) -> TestResponse:
        datos.setdefault("csrf", self.token())
        return self.cliente.post(ruta, base_url=BASE, data=datos)

    def pausar(self, contrasena: str, duracion: str = "1h") -> str:
        assert self.enviar("/pausa", contrasena=contrasena, duracion=duracion).status_code == 303
        return self.ver()

    def pausada(self) -> bool:
        return self.escena.control.estado(self.ahora).pausa_hasta is not None


@pytest.fixture
def pagina(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Pagina:
    caplog.set_level(logging.INFO)
    return Pagina(tmp_path)


def test_muestra_el_horario(pagina: Pagina) -> None:
    texto = pagina.ver()
    assert "22:00" in texto and "06:00" in texto and "Pedir prórroga" in texto


def test_prorroga_sin_contrasena_y_una_sola_vez(pagina: Pagina) -> None:
    assert pagina.enviar("/prorroga").status_code == 303
    texto = pagina.ver()
    assert "Puedes jugar hasta las 22:15." in texto and "Pedir prórroga" not in texto
    pagina.enviar("/prorroga")
    assert "Ya usaste la prórroga" in pagina.ver()


def test_pausa_con_contrasena_correcta(pagina: Pagina, caplog: pytest.LogCaptureFixture) -> None:
    assert "Pausa activa hasta las 22:45." in pagina.pausar(CORRECTA)
    assert pagina.pausada()
    assert CORRECTA not in caplog.text


@pytest.mark.parametrize("contrasena", ["", "incorrecta-xyz"])
def test_pausa_con_contrasena_incorrecta(
    pagina: Pagina, caplog: pytest.LogCaptureFixture, contrasena: str
) -> None:
    assert "Contraseña incorrecta." in pagina.pausar(contrasena)
    assert not pagina.pausada()
    assert caplog.text == ""


def test_duracion_invalida(pagina: Pagina) -> None:
    assert "Elige una duración." in pagina.pausar(CORRECTA, "siempre")
    assert not pagina.pausada()


def test_bloqueo_por_intentos(pagina: Pagina) -> None:
    for _ in range(5):
        pagina.pausar("incorrecta")
    assert "Demasiados intentos" in pagina.pausar(CORRECTA)
    assert not pagina.pausada()
    pagina.ahora += timedelta(minutes=5)
    pagina.pausar(CORRECTA)
    assert pagina.pausada()


def test_contrasena_sin_definir(pagina: Pagina, caplog: pytest.LogCaptureFixture) -> None:
    pagina.sin_hash = True
    assert "Avisa a un administrador" in pagina.pausar(CORRECTA)
    assert not pagina.pausada()
    assert "Contraseña no disponible" in caplog.text


@pytest.mark.parametrize("ruta", ["/prorroga", "/pausa"])
def test_exige_csrf(pagina: Pagina, ruta: str) -> None:
    datos = {"contrasena": CORRECTA, "duracion": "1h"}
    assert pagina.enviar(ruta, csrf="", **datos).status_code == 403
    assert pagina.enviar(ruta, csrf="falso-ñ", **datos).status_code == 403
    sin_cookie = pagina.app.test_client()
    datos["csrf"] = pagina.token()
    assert sin_cookie.post(ruta, base_url=BASE, data=datos).status_code == 403
    assert not pagina.pausada() and "Pedir prórroga" in pagina.ver()


@pytest.mark.parametrize(
    "host", ["malicioso.example", f"malicioso.example:{PUERTO}", "127.0.0.1", "127.0.0.1:1"]
)
def test_rechaza_otros_hosts(pagina: Pagina, host: str) -> None:
    assert pagina.cliente.get("/", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize("origen", ["http://malicioso.example", "null", "http://127.0.0.1:1"])
def test_rechaza_otros_origenes(pagina: Pagina, origen: str) -> None:
    respuesta = pagina.cliente.post(
        "/prorroga", base_url=BASE, data={"csrf": pagina.token()}, headers={"Origin": origen}
    )
    assert respuesta.status_code == 403


def test_get_no_cambia_nada(pagina: Pagina) -> None:
    for ruta in ("/prorroga", "/pausa"):
        assert pagina.cliente.get(ruta, base_url=BASE).status_code == 405


def test_cabeceras_y_cookie(pagina: Pagina) -> None:
    cabeceras = pagina.cliente.get("/", base_url=BASE).headers
    assert "frame-ancestors 'none'" in cabeceras["Content-Security-Policy"]
    assert cabeceras["Cache-Control"] == "no-store"
    assert "HttpOnly" in cabeceras["Set-Cookie"] and "SameSite=Strict" in cabeceras["Set-Cookie"]


def test_rechaza_formularios_enormes(pagina: Pagina) -> None:
    assert pagina.enviar("/pausa", contrasena="x" * 20_000).status_code == 413


def test_servidor_real_solo_local_y_exclusivo(pagina: Pagina) -> None:
    servidor = crear_servidor(pagina.app, PUERTO)
    hilo = Thread(target=servidor.run, daemon=True)
    hilo.start()
    try:
        with urllib.request.urlopen(BASE, timeout=5) as respuesta:
            assert "Control de horario" in respuesta.read().decode()
            assert "Server" not in respuesta.headers
        assert servidor.socket.getsockname() == ("127.0.0.1", PUERTO)
        with socket.socket() as intruso:
            intruso.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with pytest.raises(OSError):
                intruso.bind(("127.0.0.1", PUERTO))
    finally:
        servidor.close()
        hilo.join(5)
    assert not hilo.is_alive()
