"""Cambios de horario y programas hechos desde la página local."""

from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from control_horario.bucle import Control
from control_horario.config import Config, guardar_config, leer_datos, validar_datos


@dataclass(frozen=True)
class Cambios:
    """Valores tal como se escriben en el formulario, sin validar."""

    semana_inicio: str
    semana_fin: str
    finde_inicio: str
    finde_fin: str
    juegos: tuple[str, ...]

    @classmethod
    def desde_config(cls, config: Config) -> "Cambios":
        semana, finde = config.horario.domingo_a_jueves, config.horario.viernes_y_sabado
        return cls(
            semana_inicio=f"{semana.inicio:%H:%M}",
            semana_fin=f"{semana.fin:%H:%M}",
            finde_inicio=f"{finde.inicio:%H:%M}",
            finde_fin=f"{finde.fin:%H:%M}",
            juegos=config.juegos,
        )


class Ajustes:
    """Valida, guarda y aplica los cambios, en ese orden."""

    def __init__(self, ruta: Path, control: Control) -> None:
        self._ruta = ruta
        self._control = control
        self._candado = Lock()

    def actuales(self) -> Cambios:
        return Cambios.desde_config(self._control.config)

    def cambiar(self, cambios: Cambios) -> None:
        """Lanza ConfigInvalida u OSError sin haber cambiado nada.

        Parte del archivo, para conservar los demás valores que edite un administrador.
        """
        with self._candado:
            datos = leer_datos(self._ruta)
            validar_datos(datos)
            datos["horarios"] = {
                "domingo_a_jueves": {"inicio": cambios.semana_inicio, "fin": cambios.semana_fin},
                "viernes_y_sabado": {"inicio": cambios.finde_inicio, "fin": cambios.finde_fin},
            }
            datos["juegos"] = list(cambios.juegos)
            config = validar_datos(datos)
            guardar_config(self._ruta, config)
            self._control.cambiar_config(config)
