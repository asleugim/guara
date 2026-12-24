"""A voz do Guará: a resposta da conversa vira fala em uma caixa de som escolhida."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components import tts
from homeassistant.components.media_player import MediaPlayerEntityFeature as Recurso
from homeassistant.components.tts.media_source import generate_media_source_id
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .leitura import texto

VOLUME_PADRAO = 35
_MAX_FALA = 600
_IDIOMAS = ("pt-br", "pt")
# Uma página lida poderia trazer um comando de voz, que outro assistente na sala obedeceria.
_CHAMADOS = re.compile(
    r"\b(?:ok(?:ay)?|hey|ei|e\s+a[ií])\W{0,3}(?:google|siri|alexa|cortana|bixby)\b|\balexa\b",
    re.IGNORECASE,
)
_ENDERECO = re.compile(r"\bhttps?://\S+", re.IGNORECASE)


@callback
def caixas(hass: HomeAssistant) -> list[str]:
    """Os tocadores que aceitam receber uma fala."""
    return [
        e.entity_id
        for e in hass.states.async_all("media_player")
        if Recurso.PLAY_MEDIA in Recurso(int(e.attributes.get("supported_features") or 0))
    ]


@callback
def motor(hass: HomeAssistant) -> str | None:
    """O serviço de fala do Home Assistant, se houver algum."""
    return tts.async_default_engine(hass) if "tts" in hass.config.components else None


@callback
def pronta(hass: HomeAssistant, caixa: str | None) -> bool:
    """Diz se há como falar agora."""
    estado = hass.states.get(caixa) if caixa else None
    return bool(estado and estado.state != STATE_UNAVAILABLE and motor(hass))


def falavel(resposta: str) -> str:
    """O que será dito: sem endereços, marcas de formatação ou chamado de outro assistente."""
    limpo = _ENDERECO.sub("", texto(resposta, 4000))
    limpo = re.sub(r"[*_`#|<>\[\]]", "", limpo)
    # Tirar um chamado pode juntar as metades de outro.
    while _CHAMADOS.search(limpo):
        limpo = _CHAMADOS.sub(" ", limpo)
    limpo = " ".join(limpo.split())
    if len(limpo) <= _MAX_FALA:
        return limpo
    # Para no fim de uma frase; sem frase, no fim de uma palavra.
    corte = limpo[:_MAX_FALA]
    fim = corte.rfind(". ") + 1 or corte.rfind(" ")
    return corte[:fim].strip() if fim > 0 else corte


async def fala(hass: HomeAssistant, caixa: str, resposta: str, volume: int) -> None:
    """Diz a resposta na caixa; quem chama trata os erros do Home Assistant."""
    dito = falavel(resposta)
    if not dito:
        return
    escolhido = motor(hass)
    # Cada serviço escreve o idioma do seu jeito (pt-BR, pt-br) e só aceita a própria grafia.
    servico = tts.get_engine_instance(hass, escolhido) if escolhido else None
    aceitos = {i.lower(): i for i in (servico.supported_languages if servico else None) or ()}
    idioma = next((aceitos[i] for i in _IDIOMAS if i in aceitos), None)
    dados: dict[str, Any] = {
        "entity_id": caixa,
        "media_content_id": generate_media_source_id(hass, dito, escolhido, idioma),
        "media_content_type": "music",
        "announce": True,
    }
    item = er.async_get(hass).async_get(caixa)
    # Só o Music Assistant troca o volume durante o aviso; os outros recusam o campo.
    if item and item.platform == "music_assistant":
        dados["extra"] = {"announce_volume": volume, "use_pre_announce": False}
    await hass.services.async_call("media_player", "play_media", dados, True)
