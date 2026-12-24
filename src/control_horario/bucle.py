"""Une la lógica con los adaptadores y repite la revisión cada pocos segundos."""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from threading import Event, Lock

from control_horario.adaptadores.almacen import Almacen, AlmacenError
from control_horario.adaptadores.procesos import Cierre, Juego
from control_horario.config import Config
from control_horario.logica.avisos import AvisosDados, avisar, minutos_restantes
from control_horario.logica.prorroga import limite_de, motivo_rechazo


@dataclass(frozen=True)
class Adaptadores:
    buscar: Callable[[Iterable[str]], list[Juego]]
    cerrar: Callable[[Iterable[Juego]], list[Cierre]]
    mostrar: Callable[[str], None]
    almacen: Almacen
    registro: logging.Logger


@dataclass(frozen=True)
class RespuestaProrroga:
    concedida: bool
    mensaje: str


class Control:
    """Estado en marcha. La web llamará a `pedir_prorroga` desde otro hilo."""

    def __init__(self, config: Config, adaptadores: Adaptadores) -> None:
        self._config = config
        self._ad = adaptadores
        self._candado = Lock()
        self._avisos: AvisosDados | None = None
        self._fallidos: set[int] = set()  # PID ya registrados como imposibles de cerrar
        self._prorroga_en = self._leer_prorroga()

    def limite(self, ahora: datetime) -> datetime:
        """Límite de la noche en curso o de la próxima, con la prórroga incluida."""
        noche = self._config.horario.noche_actual_o_proxima(ahora)
        return limite_de(noche, self._prorroga_en, self._config.prorroga_min)

    def revisar(self, ahora: datetime) -> None:
        """Una vuelta del bucle: cierra juegos o avisa, según la hora."""
        limite = self.limite(ahora)
        if ahora >= limite:
            self._cerrar(limite)
        else:
            self._avisar(limite, ahora)

    def pedir_prorroga(self, ahora: datetime) -> RespuestaProrroga:
        noche = self._config.horario.noche_actual_o_proxima(ahora)
        minutos = self._config.prorroga_min
        with self._candado:
            if motivo := motivo_rechazo(noche, self._prorroga_en, minutos, ahora):
                return RespuestaProrroga(False, motivo)
            try:
                self._ad.almacen.guardar_prorroga(noche.dia)
            except AlmacenError as error:
                self._ad.registro.error("Prórroga no concedida: %s", error)
                return RespuestaProrroga(False, "No se pudo guardar la prórroga.")
            self._prorroga_en = noche.dia
        limite = limite_de(noche, noche.dia, minutos)
        self._ad.registro.info("Prórroga de %d min: nuevo límite %s", minutos, f"{limite:%H:%M}")
        return RespuestaProrroga(True, f"Puedes jugar hasta las {limite:%H:%M}.")

    def _leer_prorroga(self) -> date | None:
        # Ignorar un archivo dañado no regala tiempo: la prórroga siempre cuenta
        # desde el límite original.
        try:
            return self._ad.almacen.leer_prorroga()
        except AlmacenError as error:
            self._ad.registro.error("Estado ignorado: %s", error)
            return None

    def _avisar(self, limite: datetime, ahora: datetime) -> None:
        dados = avisar(self._config.avisos_min, limite, ahora, self._avisos)
        if dados is None or not self._ad.buscar(self._config.juegos):
            return
        self._avisos = dados
        self._mostrar(texto_aviso(minutos_restantes(limite, ahora), limite))

    def _cerrar(self, limite: datetime) -> None:
        cierres = self._ad.cerrar(self._ad.buscar(self._config.juegos))
        fallidos = {cierre.pid for cierre in cierres if cierre.error}
        # Un juego que no se deja cerrar se registra y anuncia una vez, no cada 20 s.
        nuevos = [c for c in cierres if not c.error or c.pid not in self._fallidos]
        self._fallidos = fallidos
        for cierre in nuevos:
            self._registrar(cierre)
        if nuevos:
            self._mostrar(texto_cierre(limite))

    def _registrar(self, cierre: Cierre) -> None:
        if cierre.error:
            self._ad.registro.error(
                "No se pudo cerrar %s (PID %d): %s", cierre.nombre, cierre.pid, cierre.error
            )
        else:
            self._ad.registro.info("Cierre de %s (PID %d)", cierre.nombre, cierre.pid)

    def _mostrar(self, texto: str) -> None:
        try:
            self._ad.mostrar(texto)
        except Exception:  # no ver el mensaje no debe impedir que el control siga
            self._ad.registro.exception("No se pudo mostrar el mensaje")


def texto_aviso(minutos: int, limite: datetime) -> str:
    cuenta = "Queda 1 minuto" if minutos == 1 else f"Quedan {minutos} minutos"
    return f"{cuenta} para las {limite:%H:%M}. Guarda tu partida: el juego se cerrará a esa hora."


def texto_cierre(limite: datetime) -> str:
    return f"Ya son más de las {limite:%H:%M}, ve a descansar"


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def ejecutar(
    control: Control,
    intervalo_seg: float,
    parada: Event,
    registro: logging.Logger,
    reloj: Callable[[], datetime] = ahora_utc,
) -> None:
    """Revisa hasta que se active `parada`. Un error se registra y no detiene el bucle."""
    ultimo_error = ""
    while not parada.is_set():
        try:
            control.revisar(reloj())
            ultimo_error = ""
        except Exception as error:
            if repr(error) != ultimo_error:  # el mismo error seguido se registra una vez
                registro.exception("Error al revisar")
            ultimo_error = repr(error)
        parada.wait(intervalo_seg)
