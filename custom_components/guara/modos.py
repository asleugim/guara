"""Como o Guará se comporta conforme a hora e a TV: noturno e cinema."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_PLAYING
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.util import dt as dt_util

from .const import CONF_MODOS, CONF_TV

COMECO, FIM = 22, 7
VOLUME_DE_NOITE = 15
# Uma TV pode sair de "reproduzindo" por alguns segundos no meio do vídeo.
PAUSA = 120
DE_NOITE = """É noite: responda em uma frase curta, a não ser que a pessoa peça detalhes."""


def e_noite(agora: datetime) -> bool:
    """Diz se a hora, no relógio daqui, é de falar baixo."""
    return agora.hour >= COMECO or agora.hour < FIM


class Modos:
    """O modo de agora. Os dois podem valer juntos: filme tarde da noite."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        mudou: Callable[[], None],
        acabou: Callable[[], None],
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._mudou = mudou
        self._acabou = acabou
        self._desfaz: list[Callable[[], None]] = []
        self._espera: Callable[[], None] | None = None
        self.cinema = False

    @property
    def ligados(self) -> bool:
        """O interruptor dos modos; nasce ligado."""
        return self._entry.options.get(CONF_MODOS) is not False

    @property
    def noturno(self) -> bool:
        """É hora de falar baixo e pouco."""
        return self.ligados and e_noite(dt_util.now())

    @property
    def quieto(self) -> bool:
        """O que não é urgente vai só para o sino."""
        return self.cinema or self.noturno

    @property
    def nome(self) -> str:
        """O modo que o card mostra."""
        return "cinema" if self.cinema else "noturno" if self.noturno else "normal"

    @callback
    def vigia(self) -> None:
        """Passa a acompanhar a hora e a TV; chamado de novo quando as opções mudam."""
        self._solta()
        self._desfaz = [
            async_track_time_change(self._hass, self._virou, hour=[FIM, COMECO], minute=0, second=0)
        ]
        if tv := self._entry.options.get(CONF_TV):
            self._desfaz.append(async_track_state_change_event(self._hass, [tv], self._confere))
        self._confere()

    @callback
    def para(self) -> None:
        """Deixa de acompanhar."""
        self._solta()
        self._para_espera()

    @callback
    def _solta(self) -> None:
        for desfaz in self._desfaz:
            desfaz()
        self._desfaz = []

    @callback
    def _para_espera(self) -> None:
        if self._espera:
            self._espera()
            self._espera = None

    @callback
    def _virou(self, _: datetime) -> None:
        self._mudou()

    @callback
    def _confere(self, _: Any = None) -> None:
        tv = self._entry.options.get(CONF_TV) if self.ligados else None
        if tv and self._hass.states.is_state(tv, STATE_PLAYING):
            self._para_espera()
            if not self.cinema:
                self.cinema = True
                self._mudou()
        elif self.cinema and not tv:
            self._termina()
        elif self.cinema and self._espera is None:
            self._espera = async_call_later(self._hass, PAUSA, self._termina)

    @callback
    def _termina(self, _: Any = None) -> None:
        self._para_espera()
        self.cinema = False
        self._mudou()
        self._acabou()
