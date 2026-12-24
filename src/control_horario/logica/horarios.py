"""Rangos restringidos que cruzan la medianoche.

Una "noche" se identifica por la fecha en que EMPIEZA su rango: el sábado a las
00:30 pertenece a la noche del viernes.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

UN_DIA = timedelta(days=1)
VIERNES, SABADO = 4, 5  # date.weekday()


@dataclass(frozen=True)
class Rango:
    """Horas de inicio (incluida) y fin (excluida, al día siguiente)."""

    inicio: time
    fin: time

    def __post_init__(self) -> None:
        if self.fin >= self.inicio:
            raise ValueError(
                f"el rango {self.inicio:%H:%M}-{self.fin:%H:%M} debe cruzar la "
                "medianoche; para empezar a las 00:00 usa 23:59"
            )


@dataclass(frozen=True)
class Noche:
    """Un rango aplicado a una fecha concreta."""

    dia: date
    inicio: datetime
    fin: datetime

    def contiene(self, ahora: datetime) -> bool:
        return self.inicio <= ahora < self.fin


@dataclass(frozen=True)
class Horario:
    domingo_a_jueves: Rango
    viernes_y_sabado: Rango
    zona: tzinfo

    def __post_init__(self) -> None:
        entre_semana, fin_de_semana = self.domingo_a_jueves, self.viernes_y_sabado
        if entre_semana.fin > fin_de_semana.inicio or fin_de_semana.fin > entre_semana.inicio:
            raise ValueError("los rangos de dos noches seguidas se superponen")

    def rango_de(self, dia: date) -> Rango:
        if dia.weekday() in (VIERNES, SABADO):
            return self.viernes_y_sabado
        return self.domingo_a_jueves

    def noche_de(self, dia: date) -> Noche:
        """Noche que empieza en la fecha indicada."""
        rango = self.rango_de(dia)
        return Noche(
            dia=dia,
            inicio=datetime.combine(dia, rango.inicio, self.zona),
            fin=datetime.combine(dia + UN_DIA, rango.fin, self.zona),
        )

    def noche_vigente(self, ahora: datetime) -> Noche | None:
        """Noche cuyo rango restringido contiene `ahora`, o None si se puede jugar."""
        noche = self.noche_actual_o_proxima(ahora)
        return noche if noche.contiene(ahora) else None

    def noche_actual_o_proxima(self, ahora: datetime) -> Noche:
        """Noche en curso o, si se puede jugar, la que empieza a continuación."""
        local = self._a_hora_local(ahora)
        anterior = self.noche_de(local.date() - UN_DIA)
        return anterior if local < anterior.fin else self.noche_de(local.date())

    def _a_hora_local(self, ahora: datetime) -> datetime:
        if ahora.utcoffset() is None:
            raise ValueError("la hora debe incluir zona horaria")
        return ahora.astimezone(self.zona)
