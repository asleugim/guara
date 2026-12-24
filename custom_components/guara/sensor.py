"""Situação, tarefa e temperatura."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SITUACOES
from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry
from .openbot import SITUACOES as SITUACOES_OPENBOT


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria os sensores."""
    guara = entry.runtime_data
    async_add_entities([Situacao(guara), Tarefa(guara), Temperatura(guara), PedidoAoOpenBot(guara)])


class Situacao(EntidadeGuara, SensorEntity):
    """O que o Guará está fazendo; também diz quando ele sumiu."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = SITUACOES
    # Só o card usa; não há por que guardar no histórico.
    _unrecorded_attributes = frozenset(
        {"sabe", "aparelhos", "leituras", "caixa", "modo", "sugestao"}
    )
    available = True

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "situacao")

    @property
    def native_value(self) -> str:
        """Situação atual."""
        return self.guara.situacao

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """O que ele sabe fazer agora."""
        return self.guara.sabe()


class Tarefa(EntidadeGuara, SensorEntity):
    """O pedido em andamento."""

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "tarefa")

    @property
    def native_value(self) -> str:
        """Texto do pedido, ou um traço."""
        return (self.guara.estado.tarefa if self.guara.estado else "") or "–"


class PedidoAoOpenBot(EntidadeGuara, SensorEntity):
    """Em que pé está o pedido mais recente ao OpenBot, com a resposta para o card."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = SITUACOES_OPENBOT
    # A resposta pode ser longa e já fica guardada no OpenBot.
    _unrecorded_attributes = frozenset({"pedido", "resposta", "quando"})

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "openbot")

    @property
    def available(self) -> bool:
        """Depende do interruptor, não da TV box."""
        return self.guara.usa_openbot

    @property
    def native_value(self) -> str:
        """Situação do pedido."""
        return self.guara.openbot.situacao

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """O pedido e a resposta."""
        if (pedido := self.guara.openbot.pedido) is None:
            return {}
        return {"pedido": pedido.texto, "resposta": pedido.resposta, "quando": pedido.quando}


class Temperatura(EntidadeGuara, SensorEntity):
    """Temperatura do processador da TV box."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, guara: Guara) -> None:
        super().__init__(guara, "temperatura")

    @property
    def native_value(self) -> float | None:
        """Graus Celsius."""
        return self.guara.estado.temperatura if self.guara.estado else None
