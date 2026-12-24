"""Arranca el control completo a partir de la carpeta de datos."""

import logging
from datetime import UTC
from functools import partial
from pathlib import Path
from threading import Event, Thread

from flask import Flask

from control_horario import rutas
from control_horario.adaptadores.almacen import Almacen
from control_horario.adaptadores.contrasena import verificar
from control_horario.adaptadores.mensajes import mostrar_mensaje
from control_horario.adaptadores.procesos import buscar_juegos, cerrar_juegos
from control_horario.adaptadores.registro import crear_registro
from control_horario.ajustes import Ajustes
from control_horario.bucle import Adaptadores, Control, ejecutar
from control_horario.config import Config, ConfigInvalida, cargar_config
from control_horario.web.aplicacion import crear_app
from control_horario.web.servidor import crear_servidor

REINTENTO_WEB_SEG = 60


def funcionar(datos: Path, parada: Event) -> None:
    """Funciona hasta que se active `parada`. Lanza ConfigInvalida si no puede empezar."""
    config = _cargar(datos)
    registro = crear_registro(datos / rutas.LOG, config.horario.zona)
    adaptadores = Adaptadores(
        buscar=buscar_juegos,
        cerrar=cerrar_juegos,
        mostrar=mostrar_mensaje,
        almacen=Almacen(datos / rutas.ESTADO),
        registro=registro,
    )
    control = Control(config, adaptadores)
    app = crear_app(
        control,
        Ajustes(datos / rutas.CONFIG, control),
        partial(verificar, datos / rutas.HASH),
        config.puerto_web,
        registro,
    )
    web = Thread(target=_atender_web, args=(app, config.puerto_web, parada, registro), daemon=True)
    web.start()
    ejecutar(control, config.intervalo_seg, parada, registro)
    web.join(5)


def _cargar(datos: Path) -> Config:
    try:
        return cargar_config(datos / rutas.CONFIG)
    except ConfigInvalida as error:
        # Sin configuración no se conoce la zona, así que esta línea va en UTC.
        crear_registro(datos / rutas.LOG, UTC).error("Configuración inválida: %s", error)
        raise


def _atender_web(app: Flask, puerto: int, parada: Event, registro: logging.Logger) -> None:
    """Mantiene la página disponible; si falla, los cierres siguen funcionando."""
    ultimo_error = ""
    while not parada.is_set():
        try:
            _servir(app, puerto, parada)
        except Exception as error:
            if repr(error) != ultimo_error:  # el mismo error seguido se registra una vez
                registro.error("Página local no disponible: %r", error)
            ultimo_error = repr(error)
            parada.wait(REINTENTO_WEB_SEG)


def _servir(app: Flask, puerto: int, parada: Event) -> None:
    servidor = crear_servidor(app, puerto)
    hilo = Thread(target=servidor.run, daemon=True)
    hilo.start()
    try:
        while not parada.wait(1):
            if not hilo.is_alive():
                raise RuntimeError("el servidor web se detuvo")
    finally:
        servidor.close()
        hilo.join(5)
