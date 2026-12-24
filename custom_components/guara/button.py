"""Botões de cancelar a tarefa, parar o OpenBot e mostrar o Guará na TV."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria os botões."""
    async_add_entities([tipo(entry.runtime_data) for tipo in (Cancelar, PararOpenBot, Mostrar)])


class Cancelar(EntidadeGuara, ButtonEntity):
    """Interrompe a tarefa em andamento."""

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "cancelar")

    @property
    def available(self) -> bool:
        """Só faz sentido com uma tarefa rodando."""
        return super().available and self.guara.situacao == "trabalhando"

    async def async_press(self) -> None:
        """Pede o cancelamento."""
        await self.guara.pede("cancelar")


class PararOpenBot(EntidadeGuara, ButtonEntity):
    """Para o pedido em andamento no OpenBot."""

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "parar_openbot")

    @property
    def available(self) -> bool:
        """Continua valendo com o interruptor desligado, para o pedido não ficar sem freio."""
        pedido = self.guara.openbot.pedido
        return pedido is not None and pedido.ativo

    async def async_press(self) -> None:
        """Manda parar."""
        await self.guara.openbot.para()


class Mostrar(EntidadeGuara, ButtonEntity):
    """Liga a TV do Guará na entrada dele."""

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "mostrar")

    async def async_press(self) -> None:
        """Pede pelo cabo HDMI."""
        await self.guara.mostra()
