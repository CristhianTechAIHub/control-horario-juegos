"""Rutas de la página local."""

import logging
from collections.abc import Callable
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from control_horario.adaptadores.contrasena import ContrasenaError
from control_horario.bucle import Control, ahora_utc
from control_horario.logica.pausa import DuracionPausa
from control_horario.web.seguridad import Acceso, proteger


def crear_app(
    control: Control,
    verificar: Callable[[str], bool],
    puerto: int,
    registro: logging.Logger,
    reloj: Callable[[], datetime] = ahora_utc,
) -> Flask:
    app = Flask(__name__)
    app.logger = registro  # los errores van al log del programa
    proteger(app, puerto)
    acceso = Acceso(verificar)

    @app.get("/")
    def inicio() -> str:
        return render_template("inicio.html", estado=control.estado(reloj()))

    @app.post("/prorroga")
    def prorroga() -> Response:
        flash(control.pedir_prorroga(reloj()).mensaje)
        return _volver()

    @app.post("/pausa")
    def pausa() -> Response:
        flash(_pausar(control, acceso, registro, reloj()))
        return _volver()

    @app.errorhandler(403)
    def formulario_vencido(_: Exception) -> tuple[str, int]:
        return "El formulario venció. Vuelve a abrir la página e inténtalo de nuevo.", 403

    return app


def _volver() -> Response:
    return redirect(url_for("inicio"), code=303)


def _pausar(
    control: Control, acceso: Acceso, registro: logging.Logger, ahora: datetime
) -> str:
    try:
        duracion = DuracionPausa(request.form.get("duracion"))
    except ValueError:
        return "Elige una duración."
    try:
        rechazo = acceso.rechazo(request.form.get("contrasena", ""), ahora)
    except ContrasenaError as error:
        registro.error("Pausa no disponible: %s", error)
        return "No se pudo comprobar la contraseña. Avisa a un administrador."
    return rechazo or f"Pausa activa hasta las {control.pausar(duracion, ahora):%H:%M}."
