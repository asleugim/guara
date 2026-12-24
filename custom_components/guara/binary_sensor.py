"""Avisa que o próprio Guará tem um problema."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria o sensor."""
    async_add_entities([Problema(entry.runtime_data)])


class Problema(EntidadeGuara, BinarySensorEntity):
    """Ligado quando algo dele está errado há pelo menos cinco minutos."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # Sem contato é justamente um dos problemas que ele precisa mostrar.
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "problema")

    @property
    def is_on(self) -> bool:
        """Há problema."""
        return bool(self.guara.diagnostico.problemas)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Quais são e o que fazer."""
        return {"problemas": [f"{p.texto} {p.dica}" for p in self.guara.diagnostico.problemas]}
