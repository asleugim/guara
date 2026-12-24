"""Base das entidades do Guará."""

from __future__ import annotations

from homeassistant.helpers.entity import Entity

from .guara import Guara


class EntidadeGuara(Entity):
    """Entidade que pertence ao Guará e só vale enquanto ele está conectado."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, guara: Guara, chave: str) -> None:
        self.guara = guara
        self._attr_unique_id = f"{guara.info.guara}_{chave}"
        self._attr_translation_key = chave
        self._attr_device_info = guara.aparelho()

    @property
    def available(self) -> bool:
        """Sem conexão, a última leitura não diz mais nada."""
        return self.guara.conectado

    async def async_added_to_hass(self) -> None:
        """Passa a acompanhar o Guará."""
        await super().async_added_to_hass()
        self.async_on_remove(self.guara.ouve(self.async_write_ha_state))
