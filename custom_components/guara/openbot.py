"""Pedidos a um agente do OpenBot, por uma ponte local que só aceita tarefas.

O trabalho pode levar minutos: o pedido fica guardado, e uma tarefa de fundo espera a resposta,
mesmo que o Home Assistant ou o OpenBot reiniciem no meio.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import json
import logging
import time
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .leitura import paragrafos, texto

_LOGGER = logging.getLogger(__name__)

AGENTE = "Guará Orchestrator"
LIVRE = "livre"
TRABALHANDO = "trabalhando"
ESPERANDO = "esperando_voce"
SITUACOES = [LIVRE, TRABALHANDO, ESPERANDO, "pronta", "erro", "cancelada"]
MAX_PEDIDO = 4000
MAX_RESPOSTA = 6000
DESISTE = timedelta(hours=24)
PAUSA = 10
REPETE = 2
RECUO = 15

_FINS = {
    "completed": "pronta",
    "failed": "erro",
    "interrupted": "cancelada",
    "cancelled": "cancelada",
}
# A resposta se perdeu no caminho: repetir com o mesmo número não cria outra tarefa.
_INCERTOS = {"ponte_fora", "openbot_fora", "demorou", "outcome_unknown"}
_SEM_VOLTA = {"not_found", "access_denied"}
_MOTIVOS = {
    "ponte_fora": "A ponte com o OpenBot está fora do ar.",
    "openbot_fora": "O OpenBot está fora do ar ou reiniciando.",
    "demorou": "O OpenBot demorou demais para responder.",
    "sem_acesso": "O OpenBot não aceitou a conexão do Guará.",
    "access_denied": "O OpenBot não aceitou a conexão do Guará.",
    "rate_limited": "O limite de pedidos por hora no OpenBot foi atingido.",
    "concurrency_limited": "O OpenBot já está ocupado com um pedido do Guará.",
    "budget_limited": "O limite de gasto do Guará no OpenBot foi atingido.",
    "outcome_unknown": "Não sei se o pedido chegou. Confira no OpenBot antes de repetir.",
}
_MOLDE = """Pedido feito por quem mora na casa, por meio do Guará, o assistente dela:

{pedido}

Responda em português do Brasil, em texto simples. Comece a resposta final com um resumo de até três
frases, porque ele será lido em voz alta. Se faltar uma decisão da pessoa, diga qual na resposta."""


class ErroOpenBot(HomeAssistantError):
    """O pedido não deu certo; leva o código e o motivo pronto para mostrar."""

    def __init__(self, codigo: str) -> None:
        super().__init__(_MOTIVOS.get(codigo, "O OpenBot recusou o pedido."))
        self.codigo = codigo


@dataclass(slots=True)
class Pedido:
    """O pedido mais recente."""

    texto: str
    recibo: str
    quando: str
    situacao: str = TRABALHANDO
    resposta: str = ""

    @property
    def ativo(self) -> bool:
        """Se ainda há o que esperar."""
        return self.situacao in (TRABALHANDO, ESPERANDO)


class OpenBot:
    """Um pedido por vez ao agente dedicado."""

    def __init__(
        self,
        hass: HomeAssistant,
        fundo: Callable[..., asyncio.Task[None]],
        mudou: Callable[[], None],
        terminou: Callable[[Pedido], None],
    ) -> None:
        self._hass = hass
        self._fundo = fundo
        self._mudou = mudou
        self._terminou = terminou
        self._soquete = hass.config.path(DOMAIN, "openbot.sock")
        self._guarda: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.openbot", private=True)
        self._pedindo = asyncio.Lock()
        self.pedido: Pedido | None = None

    @property
    def situacao(self) -> str:
        """Em que pé está o pedido mais recente."""
        return self.pedido.situacao if self.pedido else LIVRE

    async def carrega(self) -> None:
        """Lê o pedido guardado e volta a esperar por ele, se não tinha terminado."""
        if guardado := await self._guarda.async_load():
            self.pedido = Pedido(**guardado)
            if self.pedido.ativo:
                self._espera(self.pedido)

    async def pede(self, pedido: str) -> None:
        """Entrega o pedido ao agente; levanta ErroOpenBot ou HomeAssistantError com o motivo."""
        async with self._pedindo:
            if self.pedido and self.pedido.ativo:
                raise HomeAssistantError(
                    "O OpenBot ainda está em outro pedido. Espere terminar ou mande parar."
                )
            agente = await self._agente()
            dados = {
                "agentId": agente,
                "text": _MOLDE.format(pedido=paragrafos(pedido, MAX_PEDIDO)),
                "requestId": uuid4().hex,
            }
            try:
                aceito = await self._chama("start_task", dados)
            except ErroOpenBot as erro:
                if erro.codigo not in _INCERTOS:
                    raise
                await asyncio.sleep(REPETE)
                try:
                    aceito = await self._chama("start_task", dados)
                except ErroOpenBot as de_novo:
                    if de_novo.codigo in _INCERTOS:
                        raise ErroOpenBot("outcome_unknown") from de_novo
                    raise
            recibo = texto(aceito.get("receipt"), 200)
            if not recibo:
                raise ErroOpenBot("resposta_invalida")
            self.pedido = Pedido(texto(pedido, 250), recibo, dt_util.utcnow().isoformat())
            await self._anota()
            self._espera(self.pedido)

    async def para(self) -> None:
        """Manda parar; o fim chega pela espera, como qualquer outro."""
        if not self.pedido or not self.pedido.ativo:
            raise HomeAssistantError("Não há pedido em andamento no OpenBot.")
        await self._chama("stop_task", {"taskRef": self.pedido.recibo})

    async def _agente(self) -> str:
        """O agente dedicado, pelo nome exato: nenhum outro recebe pedidos do Guará."""
        lista = (await self._chama("list_agents", {})).get("agents")
        for agente in lista if isinstance(lista, list) else []:
            nome = texto(agente.get("name"), 100).casefold()
            if nome == AGENTE.casefold() and isinstance(agente.get("id"), str):
                return agente["id"]
        raise HomeAssistantError(f"Não achei o agente {AGENTE} no OpenBot.")

    async def _chama(self, ferramenta: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            async with asyncio.timeout(55):
                leitor, escritor = await asyncio.open_unix_connection(
                    self._soquete, limit=4 * 1024 * 1024
                )
                try:
                    escritor.write(
                        json.dumps({"ferramenta": ferramenta, "args": args}).encode() + b"\n"
                    )
                    await escritor.drain()
                    lido = json.loads(await leitor.readline())
                finally:
                    escritor.close()
        except TimeoutError as erro:
            raise ErroOpenBot("demorou") from erro
        except (OSError, ValueError) as erro:
            raise ErroOpenBot("ponte_fora") from erro
        if not isinstance(lido, dict) or lido.get("ok") is not True:
            codigo = lido.get("erro") if isinstance(lido, dict) else None
            raise ErroOpenBot(texto(codigo, 60))
        return lido["valor"]

    async def _anota(self) -> None:
        if self.pedido:
            await self._guarda.async_save(asdict(self.pedido))
        self._mudou()

    @callback
    def _espera(self, pedido: Pedido) -> None:
        self._fundo(self._hass, self._acompanha(pedido), "guara esperar o OpenBot")

    async def _acompanha(self, pedido: Pedido) -> None:
        limite = datetime.fromisoformat(pedido.quando) + DESISTE
        falhas = 0
        while dt_util.utcnow() < limite:
            comeco = time.monotonic()
            try:
                lido = await self._chama("wait_for_task", {"receipt": pedido.recibo, "seconds": 25})
            except ErroOpenBot as erro:
                falhas += 1
                if erro.codigo in _SEM_VOLTA and falhas >= 3:
                    break
                # O OpenBot pode ficar parado por um bom tempo, em um backup; a tarefa continua lá.
                await asyncio.sleep(min(RECUO * 2 ** min(falhas, 5), 300))
                continue
            falhas = 0
            estado = lido.get("state")
            if fim := _FINS.get(estado):
                await self._acaba(pedido, fim, paragrafos(lido.get("answer"), MAX_RESPOSTA))
                return
            agora = ESPERANDO if estado == "waiting_for_person" else TRABALHANDO
            if agora != pedido.situacao:
                pedido.situacao = agora
                await self._anota()
                if agora == ESPERANDO:
                    self._terminou(pedido)
            if time.monotonic() - comeco < 5:
                await asyncio.sleep(PAUSA)
        await self._acaba(pedido, "erro", "Perdi o contato com esse pedido. Confira no OpenBot.")

    async def _acaba(self, pedido: Pedido, fim: str, resposta: str) -> None:
        pedido.situacao, pedido.resposta = fim, resposta
        await self._anota()
        self._terminou(pedido)
