"""Servicio de Windows. Lo inicia el sistema: python -I -m control_horario.adaptadores.servicio"""

import os
import traceback
from threading import Event

import pywintypes
import servicemanager
import win32service
import win32serviceutil
import winerror

from control_horario import rutas
from control_horario.config import ConfigInvalida
from control_horario.principal import funcionar

NOMBRE = "ControlHorarioJuegos"  # debe coincidir con instalar.ps1
ESPERA_PARADA_MS = 15_000


class Servicio(win32serviceutil.ServiceFramework):
    _svc_name_ = NOMBRE
    _svc_display_name_ = "Control de horario de juegos"

    def __init__(self, args: list[str]) -> None:
        super().__init__(args)
        self._parada = Event()

    def SvcStop(self) -> None:
        # Sin este aviso, Stop-Service cree que la parada falló.
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING, waitHint=ESPERA_PARADA_MS)
        self._parada.set()

    SvcShutdown = SvcStop

    def SvcDoRun(self) -> None:
        try:
            funcionar(rutas.DATOS, self._parada)
        except ConfigInvalida:
            raise  # Windows lo muestra detenido con error; reiniciarlo no lo arreglaría
        except Exception:
            servicemanager.LogErrorMsg(traceback.format_exc())
            # Salir sin informar a Windows activa la recuperación ante fallos.
            os._exit(1)


def main() -> int:
    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(Servicio)
    try:
        servicemanager.StartServiceCtrlDispatcher()  # type: ignore[no-untyped-call]
    except pywintypes.error as error:
        if error.winerror != winerror.ERROR_FAILED_SERVICE_CONTROLLER_CONNECT:
            raise
        print(f"Este módulo lo inicia Windows. Usa: Start-Service {NOMBRE}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
