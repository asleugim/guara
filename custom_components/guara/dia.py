"""O que aconteceu em um dia, tirado do histórico que o Home Assistant já guarda."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from . import sistemas

MAX_POR_APARELHO = 8
_MEDIDAS = ("temperature", "humidity")
_SITUACAO = {
    "on": "ligado",
    "off": "desligado",
    "standby": "desligado",
    "playing": "tocando",
    "paused": "pausado",
    "idle": "parado",
}


async def resumo(hass: HomeAssistant, nomes: dict[str, str], dia: date) -> dict[str, Any]:
    """As mudanças de cada entidade em `nomes`, com a hora; medidas viram mínimo e máximo."""
    # Os outros sensores são quase todo o histórico, e uma lista de números não conta um dia.
    nomes = {
        e: nome
        for e, nome in nomes.items()
        if (atual := hass.states.get(e))
        and (atual.domain != "sensor" or atual.attributes.get("device_class") in _MEDIDAS)
    }
    if not nomes:
        return {"observacao": "Não há aparelhos nem leituras liberados para acompanhar."}
    comeco = dt_util.start_of_local_day(dia)
    fim = dt_util.start_of_local_day(dia + timedelta(days=1))
    lido = await get_instance(hass).async_add_executor_job(
        lambda: get_significant_states(
            hass,
            dt_util.as_utc(comeco),
            dt_util.as_utc(min(fim, dt_util.now())),
            list(nomes),
            significant_changes_only=False,
            no_attributes=True,
        )
    )
    if not any(lido.values()):
        return {"observacao": "Não há histórico desse dia; só os últimos dias ficam guardados."}
    mudancas = {}
    for entidade, estados in lido.items():
        atual = hass.states.get(entidade)
        if atual is None:
            continue
        if atual.attributes.get("device_class") in _MEDIDAS:
            linhas = _faixa(atual, estados)
        else:
            linhas = _trocas(atual, estados)
        if linhas:
            mudancas[nomes[entidade]] = linhas
    return {"mudancas": mudancas, "os_outros": "sem mudança"}


def _faixa(atual: State, estados: list[State]) -> list[str]:
    numeros = []
    for estado in estados:
        try:
            numeros.append(float(estado.state))
        except ValueError:
            continue
    if not numeros:
        return []
    unidade = atual.attributes.get("unit_of_measurement", "")
    return [f"de {min(numeros):.4g} a {max(numeros):.4g} {unidade}".strip()]


def _trocas(atual: State, estados: list[State]) -> list[str]:
    linhas, anterior = [], None
    for estado in estados:
        # Ficar sem leitura, como quando o Home Assistant reinicia, não é uma queda do aparelho.
        if estado.state in ("", STATE_UNAVAILABLE, STATE_UNKNOWN):
            continue
        if atual.domain == "binary_sensor":
            valor = sistemas.valor(State(atual.entity_id, estado.state, atual.attributes))
        else:
            valor = _SITUACAO.get(estado.state, "em uso")
        # O primeiro é como o dia começou, não uma mudança.
        if anterior not in (None, valor):
            linhas.append(f"{dt_util.as_local(estado.last_updated):%H:%M} {valor}")
        anterior = valor
    if len(linhas) > MAX_POR_APARELHO:
        return [*linhas[:MAX_POR_APARELHO], f"e mais {len(linhas) - MAX_POR_APARELHO} mudanças"]
    return linhas
