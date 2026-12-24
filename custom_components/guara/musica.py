"""Procura na biblioteca de músicas da casa e toca em uma caixa do Music Assistant."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any
import unicodedata

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .leitura import texto

MA = "music_assistant"
# Do que a pessoa diz para o nome no Music Assistant, na ordem de preferência entre nomes iguais.
TIPOS = {
    "artista": ("artist", "artists"),
    "playlist": ("playlist", "playlists"),
    "album": ("album", "albums"),
    "musica": ("track", "tracks"),
}


@dataclass(frozen=True, slots=True)
class Achado:
    """Um item da biblioteca."""

    tipo: str
    nome: str
    artista: str
    uri: str


@callback
def disponivel(hass: HomeAssistant, caixa: str | None) -> bool:
    """Diz se a caixa é do Music Assistant e ele está no ar."""
    item = er.async_get(hass).async_get(caixa) if caixa else None
    return bool(item and item.platform == MA and _entrada(hass))


def _entrada(hass: HomeAssistant) -> str | None:
    return next((e.entry_id for e in hass.config_entries.async_loaded_entries(MA)), None)


def _simples(nome: str) -> str:
    """Sem acento, pontuação nem maiúsculas, para comparar o que foi dito com o que está escrito."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento.casefold()))


def _le(resposta: Any, tipo: str) -> list[Achado]:
    itens = resposta.get(TIPOS[tipo][1]) if isinstance(resposta, dict) else None
    achados = []
    for item in itens or []:
        uri = str(item.get("uri") or "")
        artistas = ", ".join(a.get("name", "") for a in item.get("artists") or [])
        # Só o que está guardado em casa; um endereço da internet não entra.
        if uri.startswith("library://"):
            achados.append(Achado(tipo, texto(item.get("name"), 80), texto(artistas, 80), uri))
    return achados


async def procura(
    hass: HomeAssistant, nome: str, artista: str, tipo: str, contexto: Context
) -> Achado | None:
    """O item que melhor combina com o pedido, ou nada."""
    tipos = [tipo] if tipo in TIPOS else list(TIPOS)
    resposta = await hass.services.async_call(
        MA,
        "search",
        {
            "config_entry_id": _entrada(hass),
            "name": nome,
            "media_type": [TIPOS[t][0] for t in tipos],
            "limit": 25,
            "library_only": True,
        },
        True,
        contexto,
        return_response=True,
    )
    pedido, de = _simples(nome), _simples(artista)

    def nota(achado: Achado) -> int:
        dito = _simples(achado.nome)
        igual = 3 if dito == pedido else 2 if dito.startswith(pedido) else 1
        return igual if pedido and set(pedido.split()) <= set(dito.split()) else 0

    achados = [a for t in tipos for a in _le(resposta, t)]
    if de:
        # O modelo às vezes repete o artista nos dois campos; ele próprio não tem "de quem é".
        achados = [
            a
            for a in achados
            if a.tipo == "playlist" or de in _simples(a.nome if a.tipo == "artista" else a.artista)
        ]
    # `max` fica com o primeiro entre notas iguais, e a lista já vem na ordem de TIPOS.
    melhor = max(achados, key=nota, default=None)
    return melhor if melhor and (nota(melhor) or tipo in TIPOS) else None


async def playlists(hass: HomeAssistant, contexto: Context) -> list[str]:
    """Os nomes das playlists, para quando o pedido não bate com nada."""
    resposta = await hass.services.async_call(
        MA,
        "get_library",
        {"config_entry_id": _entrada(hass), "media_type": "playlist", "limit": 40},
        True,
        contexto,
        return_response=True,
    )
    itens = resposta.get("items") if isinstance(resposta, dict) else None
    return [texto(i.get("name"), 80) for i in itens or []]


async def toca(hass: HomeAssistant, caixa: str, achado: Achado, contexto: Context) -> None:
    """Troca o que estiver tocando pelo item; artista e playlist vão em ordem aleatória."""
    await hass.services.async_call(
        MA,
        "play_media",
        {
            "entity_id": caixa,
            "media_id": achado.uri,
            "media_type": TIPOS[achado.tipo][0],
            "enqueue": "replace",
            "shuffle": achado.tipo in ("artista", "playlist"),
        },
        True,
        contexto,
    )
