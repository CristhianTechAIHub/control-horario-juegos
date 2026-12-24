"""Protecciones de la página: Host, origen, CSRF, cabeceras y límite de intentos."""

import hmac
import secrets
from collections.abc import Callable
from datetime import datetime
from threading import Lock

from flask import Flask, Response, abort, request, session

from control_horario.logica.intentos import LimiteIntentos

CABECERAS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def proteger(app: Flask, puerto: int) -> None:
    hosts = {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        SESSION_COOKIE_NAME="control_horario",
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=16_384,
    )

    @app.before_request
    def comprobar_peticion() -> None:
        # Evita que una web externa llegue aquí apuntando su dominio a 127.0.0.1.
        if request.headers.get("Host") not in hosts:
            abort(400)
        if request.method == "POST":
            _comprobar_origen(hosts)
            _comprobar_csrf()

    @app.after_request
    def poner_cabeceras(respuesta: Response) -> Response:
        respuesta.headers.update(CABECERAS)
        return respuesta

    app.jinja_env.globals["token_csrf"] = token_csrf


def token_csrf() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return str(session["csrf"])


def _comprobar_origen(hosts: set[str]) -> None:
    origen = request.headers.get("Origin")
    if origen is not None and origen not in {f"http://{host}" for host in hosts}:
        abort(403)


def _comprobar_csrf() -> None:
    esperado = str(session.get("csrf", ""))
    recibido = request.form.get("csrf", "")
    if not esperado or not hmac.compare_digest(esperado.encode(), recibido.encode()):
        abort(403)


class Acceso:
    """Comprueba la contraseña de una en una, para que no se pueda saltar el límite."""

    def __init__(self, verificar: Callable[[str], bool]) -> None:
        self._verificar = verificar
        self._intentos = LimiteIntentos()
        self._candado = Lock()

    def rechazo(self, contrasena: str, ahora: datetime) -> str | None:
        """Motivo del rechazo, o None si la contraseña es correcta."""
        with self._candado:
            if self._intentos.bloqueado(ahora):
                return "Demasiados intentos. Espera unos minutos."
            correcta = self._verificar(contrasena)
            self._intentos.anotar(correcta, ahora)
        return None if correcta else "Contraseña incorrecta."
