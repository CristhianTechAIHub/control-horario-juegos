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
from control_horario.logica.horarios import Noche
from control_horario.logica.pausa import (
    DURACION_MINIMA_MIN,
    DuracionPausa,
    limite_con_pausa,
    vencimiento,
)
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


@dataclass(frozen=True)
class Estado:
    """Lo que muestra la página local."""

    limite: datetime
    fin: datetime
    rechazo_prorroga: str | None
    pausa_hasta: datetime | None


class Control:
    """Estado en marcha. La web lo usa desde otros hilos."""

    def __init__(self, config: Config, adaptadores: Adaptadores) -> None:
        self._config = config
        self._ad = adaptadores
        self._candado = Lock()
        self._avisos: AvisosDados | None = None
        self._fallidos: set[int] = set()  # PID ya registrados como imposibles de cerrar
        self._prorroga_en = self._leer_prorroga()
        self._pausa_hasta: datetime | None = None  # solo en memoria

    @property
    def config(self) -> Config:
        return self._config

    def cambiar_config(self, config: Config) -> None:
        """Aplica horarios y programas nuevos; el puerto y el intervalo exigen reiniciar."""
        self._config = config

    def limite(self, ahora: datetime) -> datetime:
        """Límite de la noche en curso o de la próxima, con la prórroga incluida."""
        return self._limite_de(self._noche(ahora))

    def revisar(self, ahora: datetime) -> None:
        """Una vuelta del bucle: cierra juegos o avisa, según la hora."""
        noche = self._noche(ahora)
        limite = self._limite_de(noche)
        efectivo = limite_con_pausa(noche, limite, self._pausa_hasta, ahora)
        if efectivo is None:
            return
        if ahora >= efectivo:
            self._cerrar(limite)
        elif efectivo == limite:
            self._avisar(self._config.avisos_min, limite, ahora)
        else:
            # Al vencer una pausa solo se usan los avisos más cortos que ella.
            cortos = [u for u in self._config.avisos_min if u < DURACION_MINIMA_MIN]
            self._avisar(cortos, efectivo, ahora)

    def estado(self, ahora: datetime) -> Estado:
        noche = self._noche(ahora)
        minutos = self._config.prorroga_min
        pausa = self._pausa_hasta
        return Estado(
            limite=self._limite_de(noche),
            fin=noche.fin,
            rechazo_prorroga=motivo_rechazo(noche, self._prorroga_en, minutos, ahora),
            pausa_hasta=pausa if pausa and ahora < pausa else None,
        )

    def pausar(self, duracion: DuracionPausa, ahora: datetime) -> datetime:
        """Pausa los cierres; quien llama ya comprobó la contraseña. Reemplaza la anterior."""
        hasta = vencimiento(self._noche(ahora), duracion, ahora)
        self._pausa_hasta = hasta
        self._ad.registro.info("Pausa hasta %s", f"{hasta:%Y-%m-%d %H:%M}")
        return hasta

    def pedir_prorroga(self, ahora: datetime) -> RespuestaProrroga:
        noche = self._noche(ahora)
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

    def _noche(self, ahora: datetime) -> Noche:
        return self._config.horario.noche_actual_o_proxima(ahora)

    def _limite_de(self, noche: Noche) -> datetime:
        return limite_de(noche, self._prorroga_en, self._config.prorroga_min)

    def _leer_prorroga(self) -> date | None:
        # Ignorar un archivo dañado no regala tiempo: la prórroga siempre cuenta
        # desde el límite original.
        try:
            return self._ad.almacen.leer_prorroga()
        except AlmacenError as error:
            self._ad.registro.error("Estado ignorado: %s", error)
            return None

    def _avisar(self, umbrales: Iterable[int], limite: datetime, ahora: datetime) -> None:
        dados = avisar(umbrales, limite, ahora, self._avisos)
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
