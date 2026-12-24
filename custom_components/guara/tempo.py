"""O tempo lá fora: agora, nas próximas horas e nos próximos dias.

O nome da entidade costuma trazer o bairro ou a cidade; por isso só saem os números e as condições.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .leitura import texto

CONDICOES = {
    "clear-night": "céu limpo",
    "cloudy": "nublado",
    "exceptional": "tempo severo",
    "fog": "neblina",
    "hail": "granizo",
    "lightning": "raios",
    "lightning-rainy": "chuva com raios",
    "partlycloudy": "parcialmente nublado",
    "pouring": "chuva forte",
    "rainy": "chuva",
    "snowy": "neve",
    "snowy-rainy": "chuva e neve",
    "sunny": "sol",
    "windy": "vento",
    "windy-variant": "vento e nuvens",
}
_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_MEDIDAS = (
    ("temperature", "temperatura", "temperature_unit"),
    ("templow", "minima", "temperature_unit"),
    ("humidity", "umidade", "%"),
    ("precipitation", "chuva", "precipitation_unit"),
    ("precipitation_probability", "chance_de_chuva", "%"),
    ("wind_speed", "vento", "wind_speed_unit"),
    ("uv_index", "indice_uv", ""),
)
_CHUVA = frozenset({"hail", "lightning-rainy", "pouring", "rainy", "snowy-rainy"})
CHANCE = 50
# Tipo de previsão, recurso que a entidade anuncia, nome na resposta e quantos itens bastam.
_PREVISOES = (("hourly", 2, "proximas_horas", 24), ("daily", 1, "proximos_dias", 7))


@callback
def fonte(hass: HomeAssistant) -> State | None:
    """A primeira previsão do Home Assistant com leitura."""
    fora = (STATE_UNAVAILABLE, STATE_UNKNOWN)
    return next((e for e in hass.states.async_all("weather") if e.state not in fora), None)


async def previsao(hass: HomeAssistant, contexto: Context) -> dict[str, Any] | None:
    """O tempo de agora e o que vem; sem uma das previsões, devolve o resto."""
    estado = fonte(hass)
    if estado is None:
        return None
    unidades = estado.attributes
    resposta: dict[str, Any] = {"agora": _medidas(estado.state, unidades, unidades)}
    for tipo, recurso, nome, quantos in _PREVISOES:
        if not int(unidades.get("supported_features") or 0) & recurso:
            continue
        itens = await _itens(hass, contexto, estado, tipo)
        if itens is None:
            continue
        resposta[nome] = [
            {"quando": _quando(i, tipo)} | _medidas(i.get("condition"), i, unidades)
            for i in itens[:quantos]
        ]
    return resposta


async def proximas(hass: HomeAssistant, contexto: Context, horas: int) -> dict[str, str] | None:
    """Se chove e entre que temperaturas fica nas próximas horas; None sem previsão."""
    estado = fonte(hass)
    if estado is None:
        return None
    agora = dt_util.utcnow()
    previstas = [
        (quando, i)
        for i in await _itens(hass, contexto, estado, "hourly") or []
        if (quando := dt_util.parse_datetime(str(i.get("datetime"))))
        # A hora em curso começou há menos de uma hora.
        and agora - timedelta(hours=1) < quando <= agora + timedelta(hours=horas)
    ]
    if not previstas:
        return None
    chuva = next((quando for quando, i in previstas if _chove(i)), None)
    resposta = {"chuva": "não prevista"}
    if chuva:
        resposta["chuva"] = (
            f"a partir de {dt_util.as_local(chuva):%H:%M}" if chuva > agora else "agora"
        )
    graus = [t for _, i in previstas if isinstance(t := i.get("temperature"), int | float)]
    if graus:
        unidade = texto(estado.attributes.get("temperature_unit"), 10)
        resposta["temperatura"] = f"de {min(graus):g} a {max(graus):g} {unidade}".strip()
    return resposta


def _chove(item: dict[str, Any]) -> bool:
    chance = item.get("precipitation_probability")
    return item.get("condition") in _CHUVA or (isinstance(chance, int | float) and chance >= CHANCE)


async def _itens(
    hass: HomeAssistant, contexto: Context, estado: State, tipo: str
) -> list[dict[str, Any]] | None:
    try:
        lido = await hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": estado.entity_id, "type": tipo},
            True,
            contexto,
            return_response=True,
        )
    except HomeAssistantError:
        return None
    previstos = lido.get(estado.entity_id) if isinstance(lido, dict) else None
    itens = previstos.get("forecast") if isinstance(previstos, dict) else None
    return itens or []


def _quando(item: dict[str, Any], tipo: str) -> str:
    momento = dt_util.parse_datetime(str(item.get("datetime")))
    if momento is None:
        return ""
    local = dt_util.as_local(momento)
    dia = f"{_DIAS[local.weekday()]} {local:%d/%m}"
    return dia if tipo == "daily" else f"{dia} {local:%H:%M}"


def _medidas(condicao: Any, de: Any, unidades: Any) -> dict[str, str]:
    medidas = {"tempo": CONDICOES.get(str(condicao), "sem informação")}
    for campo, nome, unidade in _MEDIDAS:
        valor = de.get(campo)
        if isinstance(valor, int | float):
            sufixo = unidade if unidade in ("%", "") else texto(unidades.get(unidade), 10)
            medidas[nome] = f"{valor:g} {sufixo}".strip()
    return medidas
