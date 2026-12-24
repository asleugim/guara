"""Diagnóstico para baixar, sem a chave, os pedidos nem os nomes dos aparelhos."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_APARELHOS, CONF_AVISAR
from .guara import GuaraEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GuaraEntry
) -> dict[str, Any]:
    """Devolve a situação e os totais."""
    guara = entry.runtime_data
    return {
        "conectado": guara.conectado,
        "situacao": guara.situacao,
        "placa": guara.info.placa,
        "versao": guara.info.versao,
        "modelos": len(guara.info.modelos),
        "controle_permitido": guara.permitido,
        "aparelhos_escolhidos": len(entry.options.get(CONF_APARELHOS, [])),
        "aparelhos_liberados": len(guara.liberados()),
        "avisa_no_celular": bool(entry.options.get(CONF_AVISAR)),
    }
