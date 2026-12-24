"""Escolha do modelo."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria a escolha."""
    async_add_entities([Modelo(entry.runtime_data)])


class Modelo(EntidadeGuara, SelectEntity):
    """Vale para as tarefas e para a conversa, como a escolha feita na TV."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "modelo")

    @property
    def options(self) -> list[str]:
        """Os modelos que o serviço oferece, sempre com o atual."""
        atual = self.current_option
        lista = list(self.guara.info.modelos)
        return lista if atual is None or atual in lista else [atual, *lista]

    @property
    def current_option(self) -> str | None:
        """O modelo em uso."""
        return (self.guara.estado.modelo if self.guara.estado else None) or None

    async def async_select_option(self, option: str) -> None:
        """Troca a partir da próxima tarefa."""
        await self.guara.pede("modelo", option)
