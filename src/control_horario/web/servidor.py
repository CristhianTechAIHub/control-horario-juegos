"""Servidor HTTP que solo escucha en este equipo."""

import socket

from flask import Flask
from waitress.server import BaseWSGIServer, create_server

DIRECCION = "127.0.0.1"


def crear_servidor(app: Flask, puerto: int) -> BaseWSGIServer:
    """Se atiende con `run()` y se detiene con `close()`."""
    servidor = create_server(app, sockets=[_abrir_puerto(puerto)], threads=4, ident=None)
    assert isinstance(servidor, BaseWSGIServer)  # con un solo socket no es múltiple
    return servidor


def _abrir_puerto(puerto: int) -> socket.socket:
    """Abre el puerto en exclusiva, para que otro programa no pueda suplantar la página."""
    enlace = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        enlace.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        enlace.bind((DIRECCION, puerto))
    except OSError:
        enlace.close()
        raise
    return enlace
