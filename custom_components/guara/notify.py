"""Avisos na TV."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria o destino de avisos."""
    async_add_entities([Aviso(entry.runtime_data)])


class Aviso(EntidadeGuara, NotifyEntity):
    """Mostra um aviso grande na tela do Guará, só com texto."""

    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "aviso")

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Envia o aviso; ele some sozinho depois de 20 segundos."""
        await self.guara.pede("aviso", {"titulo": (title or "")[:80], "texto": message[:400]})
