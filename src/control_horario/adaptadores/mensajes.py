"""Mensajes en la sesión activa, sin esperar a que el usuario responda."""

import win32con
import win32ts

TITULO = "Control de horario de juegos"
DURACION_SEG = 60  # se cierra solo, para no acumular ventanas
# Queda encima de las demás ventanas, pero no le quita el teclado al juego.
ESTILO = win32con.MB_OK | win32con.MB_ICONINFORMATION | win32con.MB_TOPMOST


def mostrar_mensaje(texto: str) -> None:
    servidor = win32ts.WTS_CURRENT_SERVER_HANDLE
    for sesion in win32ts.WTSEnumerateSessions(servidor):
        if sesion["State"] == win32ts.WTSActive:
            win32ts.WTSSendMessage(
                servidor, sesion["SessionId"], TITULO, texto, ESTILO, DURACION_SEG, False
            )
