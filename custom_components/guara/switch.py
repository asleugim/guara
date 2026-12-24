"""Permissão para controlar a casa, resposta em voz e imagem da TV."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_FALAR, CONF_MODOS, CONF_OPENBOT, CONF_PERMITIR
from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria os interruptores."""
    async_add_entities(
        [cria(entry.runtime_data) for cria in (Permitir, Voz, UsarOpenBot, ModosAutomaticos, Tela)]
    )


class _Escolha(EntidadeGuara, SwitchEntity):
    """Um liga e desliga guardado na configuração. Fica fora do alcance do próprio Guará."""

    _attr_entity_category = EntityCategory.CONFIG
    _opcao: str

    @property
    def is_on(self) -> bool:
        """A escolha guardada."""
        return self.guara.entry.options.get(self._opcao) is True

    @callback
    def _guarda(self, valor: bool) -> None:
        # Fica na configuração, e não só no estado, para valer antes de as entidades voltarem.
        entrada = self.guara.entry
        self.hass.config_entries.async_update_entry(
            entrada, options={**entrada.options, self._opcao: valor}
        )
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Liga."""
        self._guarda(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Desliga na hora."""
        self._guarda(False)


class Permitir(_Escolha):
    """Desligado, corta a casa da conversa e da TV."""

    _opcao = CONF_PERMITIR
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "permitir")


class Voz(_Escolha):
    """Ligado, as respostas da conversa também são faladas na caixa escolhida."""

    _opcao = CONF_FALAR

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "voz")

    @property
    def available(self) -> bool:
        """Depende da caixa e do serviço de fala, não da TV box."""
        return self.guara.pode_falar

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Desliga e cala na hora."""
        await super().async_turn_off(**kwargs)
        await self.guara.cala()


class UsarOpenBot(_Escolha):
    """Ligado, a conversa pode entregar pedidos ao agente dedicado do OpenBot."""

    _opcao = CONF_OPENBOT
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "openbot")


class ModosAutomaticos(_Escolha):
    """Ligado, o Guará fala baixo à noite e não interrompe a TV."""

    _opcao = CONF_MODOS
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "modos")

    @property
    def is_on(self) -> bool:
        """Nasce ligado, ao contrário dos que dão permissões."""
        return self.guara.modos.ligados


class Tela(EntidadeGuara, SwitchEntity):
    """A imagem que a TV box manda para a TV."""

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "tela")

    @property
    def is_on(self) -> bool | None:
        """Se há imagem."""
        return self.guara.estado.tela if self.guara.estado else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Mostra a tela."""
        await self.guara.pede("tela", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Deixa a imagem preta; as tarefas continuam."""
        await self.guara.pede("tela", False)
