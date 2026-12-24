"""Fim de tarefa, para usar em automações."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import FINS
from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry
from .leitura import Fim


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria o evento."""
    async_add_entities([FimDeTarefa(entry.runtime_data)])


class FimDeTarefa(EntidadeGuara, EventEntity):
    """Dispara quando uma tarefa termina, com o pedido e a resposta."""

    _attr_event_types = FINS
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "fim")

    async def async_added_to_hass(self) -> None:
        """Passa a ouvir os términos."""
        await super().async_added_to_hass()
        self.async_on_remove(self.guara.ouve_fim(self._terminou))

    @callback
    def _terminou(self, fim: Fim) -> None:
        self._trigger_event(
            fim.fim,
            {
                "tarefa": fim.tarefa,
                "resposta": fim.resposta,
                "segundos": fim.segundos,
                "tokens": fim.tokens,
            },
        )
        self.async_write_ha_state()
