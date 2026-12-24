"""Rutas de la página local."""

import logging
from collections.abc import Callable
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from control_horario.adaptadores.contrasena import ContrasenaError
from control_horario.ajustes import Ajustes, Cambios
from control_horario.bucle import Control, ahora_utc
from control_horario.config import ConfigInvalida
from control_horario.logica.pausa import DuracionPausa
from control_horario.web.seguridad import Acceso, proteger


def crear_app(
    control: Control,
    ajustes: Ajustes,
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

    @app.get("/ajustes")
    def ver_ajustes() -> str:
        return render_template("ajustes.html", valores=ajustes.actuales(), error=None)

    @app.post("/ajustes")
    def guardar_ajustes() -> Response | tuple[str, int]:
        cambios = _leer_cambios()
        error = _comprobar_contrasena(acceso, registro, reloj()) or _guardar(
            ajustes, cambios, registro
        )
        if error:
            # Se devuelve lo escrito para poder corregirlo, salvo la contraseña.
            return render_template("ajustes.html", valores=cambios, error=error), 400
        flash("Ajustes guardados. Ya están en vigor.")
        return _volver()

    @app.errorhandler(403)
    def formulario_vencido(_: Exception) -> tuple[str, int]:
        return "El formulario venció. Vuelve a abrir la página e inténtalo de nuevo.", 403

    return app


def _volver() -> Response:
    return redirect(url_for("inicio"), code=303)


def _comprobar_contrasena(
    acceso: Acceso, registro: logging.Logger, ahora: datetime
) -> str | None:
    """Motivo del rechazo, o None si la contraseña del formulario es correcta."""
    try:
        return acceso.rechazo(request.form.get("contrasena", ""), ahora)
    except ContrasenaError as error:
        registro.error("Contraseña no disponible: %s", error)
        return "No se pudo comprobar la contraseña. Avisa a un administrador."


def _pausar(
    control: Control, acceso: Acceso, registro: logging.Logger, ahora: datetime
) -> str:
    try:
        duracion = DuracionPausa(request.form.get("duracion"))
    except ValueError:
        return "Elige una duración."
    rechazo = _comprobar_contrasena(acceso, registro, ahora)
    return rechazo or f"Pausa activa hasta las {control.pausar(duracion, ahora):%H:%M}."


def _leer_cambios() -> Cambios:
    lineas = (linea.strip() for linea in request.form.get("juegos", "").splitlines())
    return Cambios(
        semana_inicio=request.form.get("semana_inicio", ""),
        semana_fin=request.form.get("semana_fin", ""),
        finde_inicio=request.form.get("finde_inicio", ""),
        finde_fin=request.form.get("finde_fin", ""),
        juegos=tuple(linea for linea in lineas if linea),
    )


def _guardar(ajustes: Ajustes, cambios: Cambios, registro: logging.Logger) -> str | None:
    try:
        ajustes.cambiar(cambios)
    except ConfigInvalida as error:
        return f"No se guardó nada. {error}"
    except OSError as error:
        registro.error("Ajustes no guardados: %r", error)
        return "No se pudo guardar el archivo. Avisa a un administrador."
    return None
