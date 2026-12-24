"""Porta de entrada do Guará no Home Assistant."""

from __future__ import annotations

import asyncio
from ipaddress import ip_address
import logging

from aiohttp import WSMsgType, web
from homeassistant.components.http import HomeAssistantView
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey
from homeassistant.util.network import is_local

from .const import (
    BATIMENTO,
    CAMINHO,
    DOMAIN,
    ESPERA_PAREAR,
    ESPERA_PROVA,
    MAX_MENSAGEM,
    MAX_SEM_PROVA,
)
from .guara import Guara
from .leitura import Info
from .protocolo import (
    FECHA_DESCONHECIDO,
    FECHA_PAREADO,
    FECHA_PROVA,
    FECHA_VERSAO,
    VERSAO,
    Aperto,
    Canal,
    ErroProtocolo,
    id_da_chave,
    le_bytes,
    le_objeto,
    sorteia,
    texto_de,
)

_LOGGER = logging.getLogger(__name__)
_CENTRAL: HassKey[Central] = HassKey(DOMAIN)


class _Recusa(Exception):
    """Conexão encerrada antes da prova, com o código que a TV box entende."""

    def __init__(self, codigo: int) -> None:
        super().__init__(codigo)
        self.codigo = codigo


class Central:
    """Sabe quais chaves valem: a da TV box pareada e a de quem está pareando agora."""

    def __init__(self) -> None:
        self.pareadas: dict[str, Guara] = {}
        self.pareando: dict[str, tuple[bytes, asyncio.Future[Info]]] = {}
        self.sem_prova = 0

    def chave(self, identidade: object) -> bytes | None:
        """Chave de quem se apresentou, ou `None`."""
        if not isinstance(identidade, str):
            return None
        if guara := self.pareadas.get(identidade):
            return guara.chave
        if espera := self.pareando.get(identidade):
            return espera[0]
        return None

    async def espera_tv(self, chave: bytes) -> Info:
        """Espera a TV box deste código aparecer; levanta TimeoutError se ela não vier."""
        identidade = id_da_chave(chave)
        futuro: asyncio.Future[Info] = asyncio.get_running_loop().create_future()
        self.pareando[identidade] = (chave, futuro)
        try:
            async with asyncio.timeout(ESPERA_PAREAR):
                return await futuro
        finally:
            self.pareando.pop(identidade, None)


@callback
def central(hass: HomeAssistant) -> Central:
    """Devolve a central, abrindo a porta de entrada na primeira vez."""
    if _CENTRAL not in hass.data:
        nova = hass.data[_CENTRAL] = Central()
        hass.http.register_view(Entrada(nova))

        async def _ao_desligar(_: Event) -> None:
            await asyncio.gather(*(g.encerra() for g in nova.pareadas.values()))

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _ao_desligar)
    return hass.data[_CENTRAL]


class Entrada(HomeAssistantView):
    """Recebe a TV box. Quem autentica é o aperto de mão do protocolo, não o login do HA."""

    url = CAMINHO
    name = "api:guara:ws"
    requires_auth = False

    def __init__(self, da_casa: Central) -> None:
        self._central = da_casa

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Confere a origem, prova a chave e entrega a conexão a quem cuida dela."""
        if not _da_rede_local(request.remote):
            return self.json_message("Só na rede local", 403)
        if self._central.sem_prova >= MAX_SEM_PROVA:
            return self.json_message("Ocupado", 503)
        ws = web.WebSocketResponse(
            heartbeat=BATIMENTO, max_msg_size=MAX_MENSAGEM, compress=False, timeout=2
        )
        if not ws.can_prepare(request):
            return self.json_message("Só para a TV box", 400)

        self._central.sem_prova += 1
        try:
            await ws.prepare(request)
            async with asyncio.timeout(ESPERA_PROVA):
                identidade, canal, info = await self._prova(ws)
        except _Recusa as recusa:
            await ws.close(code=recusa.codigo)
            return ws
        except (TimeoutError, ErroProtocolo, ConnectionError) as erro:
            _LOGGER.debug("Conexão recusada: %s", type(erro).__name__)
            await ws.close(code=FECHA_PROVA)
            return ws
        finally:
            self._central.sem_prova -= 1

        if espera := self._central.pareando.get(identidade):
            if not espera[1].done():
                espera[1].set_result(info)
            await ws.close(code=FECHA_PAREADO)
        elif guara := self._central.pareadas.get(identidade):
            try:
                await guara.atende(ws, canal, info)
            except ErroProtocolo as erro:
                _LOGGER.warning("Conexão com a TV box encerrada: %s", erro)
                await ws.close(code=FECHA_PROVA)
        else:
            await ws.close(code=FECHA_DESCONHECIDO)
        return ws

    async def _prova(self, ws: web.WebSocketResponse) -> tuple[str, Canal, Info]:
        ola = le_objeto(await _recebe(ws, WSMsgType.TEXT))
        if ola.get("v") != VERSAO:
            raise _Recusa(FECHA_VERSAO)
        identidade = ola.get("id")
        chave = self._central.chave(identidade)
        if chave is None:
            raise _Recusa(FECHA_DESCONHECIDO)
        aperto = Aperto(chave, le_bytes(ola.get("n")), sorteia())
        await ws.send_json({"n": texto_de(aperto.numero_ha), "p": texto_de(aperto.deriva("ha"))})
        if not aperto.confere_tv(le_objeto(await _recebe(ws, WSMsgType.TEXT)).get("p")):
            raise _Recusa(FECHA_PROVA)
        canal = aperto.canal()
        apresentacao = canal.abre(await _recebe(ws, WSMsgType.BINARY))
        if apresentacao.get("t") != "info":
            raise ErroProtocolo("sem apresentação")
        return identidade, canal, Info.le(apresentacao.get("info"))


async def _recebe(ws: web.WebSocketResponse, tipo: WSMsgType) -> str | bytes:
    quadro = await ws.receive()
    if quadro.type is not tipo:
        raise ErroProtocolo("mensagem inesperada")
    return quadro.data


def _da_rede_local(endereco: str | None) -> bool:
    try:
        return is_local(ip_address(endereco or ""))
    except ValueError:
        return False
