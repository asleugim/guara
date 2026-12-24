"""Integração Guará."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .conexao import central
from .const import DOMAIN, MAX_TEXTO_TAREFA
from .guara import Guara, GuaraEntry

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CONVERSATION,
    Platform.EVENT,
    Platform.NOTIFY,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TODO,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registra as ações de enviar tarefa e de responder a uma sugestão."""

    async def _enviar(chamada: ServiceCall) -> ServiceResponse:
        entradas = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entradas:
            raise ServiceValidationError("O Guará ainda não foi pareado.")
        guara: Guara = entradas[0].runtime_data
        return {"id": str(await guara.pede("tarefa", chamada.data["texto"].strip()))}

    hass.services.async_register(
        DOMAIN,
        "enviar_tarefa",
        _enviar,
        vol.Schema(
            {
                vol.Required("texto"): vol.All(
                    cv.string, vol.Strip, vol.Length(min=1, max=MAX_TEXTO_TAREFA)
                )
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def _responder(chamada: ServiceCall) -> None:
        entradas = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entradas or not await entradas[0].runtime_data.habitos.responde(
            chamada.data["chave"]
        ):
            raise ServiceValidationError("Esta sugestão não existe mais.")

    hass.services.async_register(
        DOMAIN, "responder_sugestao", _responder, vol.Schema({vol.Required("chave"): cv.string})
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GuaraEntry) -> bool:
    """Cria as entidades e passa a aceitar a conexão da TV box."""
    entry.runtime_data = guara = Guara(hass, entry)
    await guara.memoria.carrega()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    guara.vigia()
    await guara.openbot.carrega()
    await guara.habitos.carrega()
    entry.async_on_unload(entry.add_update_listener(_mudou))
    central(hass).pareadas[guara.id] = guara
    return True


async def _mudou(hass: HomeAssistant, entry: GuaraEntry) -> None:
    entry.runtime_data.vigia()


async def async_unload_entry(hass: HomeAssistant, entry: GuaraEntry) -> bool:
    """Deixa de aceitar a TV box, fecha a conexão e remove as entidades."""
    guara = entry.runtime_data
    central(hass).pareadas.pop(guara.id, None)
    guara.para_vigia()
    guara.habitos.para()
    await guara.encerra()
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await guara.memoria.fecha()
    return True
