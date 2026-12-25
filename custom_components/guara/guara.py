"""A TV box pareada: a conexão, os pedidos feitos a ela e o controle dos aparelhos."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing, suppress
from datetime import datetime
import logging
from typing import Any

from aiohttp import WSMsgType, web
from homeassistant.components import persistent_notification
from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import diagnostico, habitos, memoria, modos, musica, openbot, regras, sistemas, tempo, voz
from .const import (
    COMANDOS,
    CONF_APARELHOS,
    CONF_AVISAR,
    CONF_CAIXA,
    CONF_CHAVE,
    CONF_FALAR,
    CONF_INFO,
    CONF_LEITURAS,
    CONF_OPENBOT,
    CONF_PERMITIR,
    CONF_SOM_DA_TV,
    CONF_VOLUME,
    DOMAIN,
    ESPERA_COMANDO,
    ESPERA_TV,
    RITMO_IA,
    RITMO_TV,
    SEM_CONTATO,
)
from .leitura import Estado, Fim, Info, texto
from .protocolo import Canal, ErroProtocolo, id_da_chave

_LOGGER = logging.getLogger(__name__)

type GuaraEntry = ConfigEntry[Guara]


class ErroGuara(HomeAssistantError):
    """Pedido que não deu certo, com o motivo pronto para mostrar."""


class Guara:
    """O Guará visto pelas entidades."""

    def __init__(self, hass: HomeAssistant, entry: GuaraEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.chave = bytes.fromhex(entry.data[CONF_CHAVE])
        self.id = id_da_chave(self.chave)
        self.info = Info.le(entry.data[CONF_INFO])
        self.estado: Estado | None = None
        self._ws: web.WebSocketResponse | None = None
        self._canal: Canal | None = None
        self._ouvintes: set[Callable[[], None]] = set()
        self._ouvintes_fim: set[Callable[[Fim], None]] = set()
        self._esperas: dict[int, asyncio.Queue[dict[str, Any]]] = {}
        self._pedidos = 0
        self._falando: asyncio.Task[None] | None = None
        self._proxima_fala: str | None = None
        self._lembretes_a_falar: list[str] = []
        self._havia_musica = False
        self._ritmo_ia = regras.Ritmo(RITMO_IA)
        self._ritmo_tv = regras.Ritmo(RITMO_TV)
        self._casa_enviada: dict[str, Any] | None = None
        self.memoria = memoria.Memoria(hass, self._avisa, self._lembrete)
        self.openbot = openbot.OpenBot(
            hass, entry.async_create_background_task, self._avisa, self._openbot_avisa
        )
        self.modos = modos.Modos(hass, entry, self._avisa, self._fim_do_filme)
        self.diagnostico = diagnostico.Diagnostico(hass, self, self._avisa)
        self.habitos = habitos.Habitos(hass, self, self._avisa)
        self._guardados: list[str] = []
        self._desfaz_vigia: Callable[[], None] | None = None
        self._desfaz_envio: Callable[[], None] | None = None

    # --- situação ---

    @property
    def conectado(self) -> bool:
        """Diz se há conexão aberta e uma leitura dela."""
        return self._ws is not None and self.estado is not None

    @property
    def situacao(self) -> str:
        """O que o Guará está fazendo."""
        return self.estado.situacao if self.conectado else SEM_CONTATO

    @property
    def permitido(self) -> bool:
        """O interruptor geral do controle da casa."""
        return self.entry.options.get(CONF_PERMITIR) is True

    @property
    def usa_openbot(self) -> bool:
        """O interruptor que libera pedidos ao OpenBot."""
        return self.entry.options.get(CONF_OPENBOT) is True

    @callback
    def ouve(self, ouvinte: Callable[[], None]) -> Callable[[], None]:
        """Chama `ouvinte` a cada mudança; devolve a função que desfaz."""
        self._ouvintes.add(ouvinte)
        return lambda: self._ouvintes.discard(ouvinte)

    @callback
    def ouve_fim(self, ouvinte: Callable[[Fim], None]) -> Callable[[], None]:
        """Chama `ouvinte` a cada tarefa terminada; devolve a função que desfaz."""
        self._ouvintes_fim.add(ouvinte)
        return lambda: self._ouvintes_fim.discard(ouvinte)

    @callback
    def _avisa(self) -> None:
        for ouvinte in tuple(self._ouvintes):
            ouvinte()

    def aparelho(self) -> dr.DeviceInfo:
        """Como o Guará aparece na lista de aparelhos."""
        return dr.DeviceInfo(
            identifiers={(DOMAIN, self.info.guara)},
            name="Guará",
            model=self.info.placa or None,
            sw_version=self.info.versao or None,
        )

    # --- conexão ---

    async def atende(self, ws: web.WebSocketResponse, canal: Canal, info: Info) -> None:
        """Cuida de uma conexão já provada até ela cair."""
        if info.guara != self.info.guara:
            raise ErroProtocolo("outra TV box com a mesma chave")
        # Depois de uma queda sem aviso, ela volta antes de a conexão antiga expirar.
        await self.encerra()
        self._ws, self._canal, self.estado, self._casa_enviada = ws, canal, None, None
        self._guarda_info(info)
        try:
            await self._manda_casa()
            async for quadro in ws:
                if quadro.type is WSMsgType.ERROR:
                    break
                if quadro.type is not WSMsgType.BINARY:
                    raise ErroProtocolo("mensagem sem cifra")
                self._recebe(canal.abre(quadro.data))
        finally:
            if self._ws is ws:
                self._ws = self._canal = None
                for fila in self._esperas.values():
                    fila.put_nowait({"t": "resposta", "ok": False, "erro": "a conexão caiu"})
                self._avisa()

    @callback
    def _recebe(self, mensagem: dict[str, Any]) -> None:
        match mensagem.get("t"):
            case "estado":
                self.estado = Estado.le(mensagem)
                self._avisa()
            case "info":
                self._guarda_info(Info.le(mensagem.get("info")))
                self._avisa()
            case "pedaco" | "resposta":
                numero = mensagem.get("id")
                if isinstance(numero, int) and (fila := self._esperas.get(numero)):
                    fila.put_nowait(mensagem)
            case "fim":
                self._terminou(Fim.le(mensagem))
            case "acionar":
                self.entry.async_create_task(
                    self.hass, self._pela_tv(mensagem), "guara acionar pela TV"
                )

    async def _manda(self, mensagem: dict[str, Any]) -> None:
        if self._ws is None or self._canal is None:
            raise ConnectionError
        # Entre cifrar e entregar não há `await`, então o contador sai sempre em ordem.
        await self._ws.send_bytes(self._canal.fecha(mensagem))

    async def encerra(self) -> None:
        """Fecha a conexão aberta, se houver."""
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()

    @callback
    def _guarda_info(self, info: Info) -> None:
        mudou = info.guarda() != self.info.guarda()
        self.info = info
        if mudou:
            self.hass.config_entries.async_update_entry(
                self.entry, data={**self.entry.data, CONF_INFO: info.guarda()}
            )
            dr.async_get(self.hass).async_get_or_create(
                config_entry_id=self.entry.entry_id, **self.aparelho()
            )

    # --- pedidos à TV box ---

    async def conversa(
        self, comando: str, valor: Any = None, silencio: float = ESPERA_COMANDO
    ) -> AsyncIterator[dict[str, Any]]:
        """Pede um comando da lista e entrega os pedaços; o último é a resposta final."""
        if comando not in COMANDOS:
            raise ValueError(comando)
        if not self.conectado:
            raise ErroGuara("O Guará está sem contato com o Home Assistant.")
        self._pedidos += 1
        pedido, fila = self._pedidos, asyncio.Queue()
        self._esperas[pedido] = fila
        terminou = False
        try:
            await self._manda({"t": "pedido", "id": pedido, "c": comando, "v": valor})
            while not terminou:
                async with asyncio.timeout(silencio):
                    mensagem = await fila.get()
                terminou = mensagem["t"] == "resposta"
                if terminou and mensagem.get("ok") is not True:
                    motivo = texto(mensagem.get("erro"), 200) or "motivo não informado"
                    raise ErroGuara(f"O Guará não conseguiu: {motivo}.")
                yield mensagem
        except (TimeoutError, ConnectionError) as erro:
            raise ErroGuara("O Guará não respondeu a tempo.") from erro
        finally:
            del self._esperas[pedido]
            if not terminou:
                with suppress(ConnectionError):
                    await self._manda({"t": "parar", "id": pedido})

    async def pede(self, comando: str, valor: Any = None, espera: float = ESPERA_COMANDO) -> Any:
        """Pede um comando e devolve só o resultado."""
        async with aclosing(self.conversa(comando, valor, espera)) as partes:
            async for parte in partes:
                if parte["t"] == "resposta":
                    return parte.get("valor")
        return None

    # --- casa ---

    @callback
    def liberados(self) -> list[regras.Aparelho]:
        """Os aparelhos ao alcance do Guará agora; nenhum com o controle desligado."""
        if not self.permitido:
            return []
        return regras.aparelhos(self.hass, self.entry.options.get(CONF_APARELHOS, []))

    @callback
    def leituras(self) -> dict[str, dict[str, str]]:
        """Internet, rede, servidores e computador; não depende da permissão para controlar."""
        return sistemas.leituras(self.hass, self.entry.options.get(CONF_LEITURAS, []))

    @callback
    def acompanhados(self) -> dict[str, str]:
        """O que ele pode contar do histórico: os mesmos aparelhos e leituras de agora."""
        nomes = {
            a.entidade: f"{a.nome} ({a.comodo})" if a.comodo else a.nome for a in self.liberados()
        }
        escolhidas = self.entry.options.get(CONF_LEITURAS, [])
        for entidade, dono, nome in sistemas.nomeadas(self.hass, escolhidas):
            inteiro = f"{dono}: {nome}" if dono else nome
            if inteiro in nomes.values():
                inteiro = f"{inteiro} ({entidade.split('.', 1)[1][:60]})"
            nomes[entidade] = inteiro
        return nomes

    def sabe(self) -> dict[str, Any]:
        """O que ele sabe fazer agora, para o card sugerir só o que funciona."""
        leituras = [
            e for e in self.entry.options.get(CONF_LEITURAS, []) if sistemas.legivel(self.hass, e)
        ]
        aparelhos, caixa = self.liberados(), self.caixa_de_musica()
        ambiente = sistemas.tem_ambiente(self.hass, leituras)
        partes = {
            "guara": True,
            "aparelhos": aparelhos,
            "sistemas": leituras,
            "ambiente": ambiente,
            "tempo": tempo.fonte(self.hass),
            "musica": self.caixas_de_musica(),
            "pagina": True,
            "openbot": self.usa_openbot,
            "memoria": self.memoria.pronta,
        }
        return {
            "sabe": [nome for nome, tem in partes.items() if tem],
            "aparelhos": [a.entidade for a in aparelhos],
            "leituras": leituras,
            "caixa": caixa.entidade if caixa else None,
            "modo": self.modos.nome,
            "sugestao": self.habitos.primeira() if self.permitido else None,
        }

    @property
    def pode_falar(self) -> bool:
        """Há caixa escolhida, com contato, e um serviço de fala."""
        return voz.pronta(self.hass, self.entry.options.get(CONF_CAIXA))

    @callback
    def fala(self, resposta: str, lembrete: bool = False) -> None:
        """Diz a resposta na caixa, se a voz estiver ligada, sem segurar a conversa.

        Só a mais nova espera a vez: uma fila faria a caixa falar respostas já velhas por minutos.
        Lembretes são todos falados, depois da resposta que estiver esperando.
        """
        if self.entry.options.get(CONF_FALAR) is not True or not self.pode_falar:
            return
        if lembrete:
            self._lembretes_a_falar.append(resposta)
        else:
            self._proxima_fala = resposta
        if self._falando is None or self._falando.done():
            self._falando = self.entry.async_create_background_task(
                self.hass, self._diz(), "guara responder em voz"
            )

    async def _diz(self) -> None:
        while self._proxima_fala is not None or self._lembretes_a_falar:
            resposta, self._proxima_fala = self._proxima_fala, None
            if resposta is None:
                resposta = self._lembretes_a_falar.pop(0)
            opcoes = self.entry.options
            volume = int(opcoes.get(CONF_VOLUME, voz.VOLUME_PADRAO))
            if self.modos.noturno:
                volume = min(volume, modos.VOLUME_DE_NOITE)
            estado = self.hass.states.get(opcoes[CONF_CAIXA])
            self._havia_musica = estado is not None and estado.state == "playing"
            try:
                async with asyncio.timeout(90):
                    await voz.fala(self.hass, opcoes[CONF_CAIXA], resposta, volume)
            except (TimeoutError, HomeAssistantError, ValueError) as erro:
                _LOGGER.warning("A resposta em voz falhou: %s", type(erro).__name__)

    async def cala(self) -> None:
        """Desiste das falas e interrompe a atual, salvo se ela entrou no meio de uma música."""
        self._proxima_fala = None
        self._lembretes_a_falar.clear()
        if self._falando is None or self._falando.done():
            return
        self._falando.cancel()
        if not self._havia_musica:
            with suppress(HomeAssistantError, ValueError):
                alvo = {"entity_id": self.entry.options[CONF_CAIXA]}
                await self.hass.services.async_call("media_player", "media_stop", alvo, True)

    @callback
    def caixas_de_musica(self) -> list[regras.Aparelho]:
        """Os aparelhos liberados e com contato que tocam a biblioteca da casa."""
        return [a for a in self.liberados() if a.acoes and musica.disponivel(self.hass, a.entidade)]

    @callback
    def caixa_de_musica(self) -> regras.Aparelho | None:
        """Onde a música toca se a pessoa não disser: a caixa da voz ou, sem ela, a única que há."""
        caixas = self.caixas_de_musica()
        da_voz = self.entry.options.get(CONF_CAIXA)
        return next(
            (c for c in caixas if c.entidade == da_voz), caixas[0] if len(caixas) == 1 else None
        )

    @callback
    def som_da_tv(self) -> regras.Aparelho | None:
        """A caixa que sai na TV em que o Guará aparece, se puder tocar."""
        som = self.entry.options.get(CONF_SOM_DA_TV)
        return next((c for c in self.caixas_de_musica() if c.entidade == som), None)

    def _onde_tocar(self, onde: str) -> regras.Aparelho:
        caixas = self.caixas_de_musica()
        if not caixas:
            raise ErroGuara("Não há caixa de som liberada e com contato para tocar música.")
        if onde:
            caixa = next((c for c in caixas if c.nome.casefold() == onde.casefold()), None)
        else:
            caixa = self.caixa_de_musica()
        if caixa is None:
            raise ErroGuara(f"Diga onde tocar: {', '.join(c.nome for c in caixas)}.")
        return caixa

    async def toca(
        self, nome: str, artista: str, tipo: str, onde: str, contexto: Context
    ) -> tuple[musica.Achado | None, list[str], dict[str, Any]]:
        """Toca o que foi pedido e conta onde; sem achar, devolve os nomes das playlists."""
        caixa = self._onde_tocar(onde)
        if not self._ritmo_ia.cabe():
            raise ErroGuara("Foram pedidos demais em um minuto. Espere um pouco.")
        try:
            async with asyncio.timeout(30):
                achado = await musica.procura(self.hass, nome, artista, tipo, contexto)
                if achado is None:
                    return None, await musica.playlists(self.hass, contexto), {}
        except (TimeoutError, HomeAssistantError, ValueError) as erro:
            _LOGGER.warning("Procurar música falhou: %s", type(erro).__name__)
            raise ErroGuara("A biblioteca de músicas não respondeu.") from erro
        lugar: dict[str, Any] = {"onde": caixa.nome}
        if caixa.entidade == self.entry.options.get(CONF_SOM_DA_TV):
            # Com a TV desligada ou em outra entrada, a música tocaria sem ninguém ouvir.
            try:
                await self.mostra()
            except ErroGuara as erro:
                lugar["observacao"] = f"A TV pode estar desligada ou em outra entrada: {erro}"
        try:
            async with asyncio.timeout(30):
                pedido = f"pediu na conversa: tocar {achado.nome}"
                async_log_entry(self.hass, "Guará", pedido, DOMAIN, caixa.entidade, contexto)
                self._proxima_fala = None
                await musica.toca(self.hass, caixa.entidade, achado, contexto)
        except (TimeoutError, HomeAssistantError, ValueError) as erro:
            _LOGGER.warning("Tocar música falhou: %s", type(erro).__name__)
            raise ErroGuara(f"{caixa.nome} não conseguiu tocar.") from erro
        return achado, [], lugar

    async def aciona(
        self, entidade: str, acao: str, valor: Any, contexto: Context, *, pela_ia: bool
    ) -> regras.Aparelho:
        """Confere todas as regras e só então aciona; levanta ErroGuara se alguma não deixar."""
        if not self.permitido:
            raise ErroGuara("O controle da casa está desligado no Home Assistant.")
        aparelho = next((a for a in self.liberados() if a.entidade == entidade), None)
        if aparelho is None:
            raise ErroGuara("Este aparelho não está liberado para o Guará.")
        if not aparelho.acoes:
            raise ErroGuara(f"{aparelho.nome} está sem contato.")
        if acao not in aparelho.acoes:
            raise ErroGuara(f"{aparelho.nome} aceita só: {', '.join(aparelho.acoes)}.")
        dominio = entidade.split(".", 1)[0]
        try:
            servico, dados = regras.servico(dominio, acao, valor, aparelho.fontes)
        except regras.ValorInvalido as erro:
            raise ErroGuara(f"Valor inválido: {erro}.") from erro
        if not (self._ritmo_ia if pela_ia else self._ritmo_tv).cabe():
            raise ErroGuara("Foram pedidos demais em um minuto. Espere um pouco.")
        origem = "na conversa" if pela_ia else "pela TV"
        async_log_entry(self.hass, "Guará", f"pediu {origem}: {acao}", DOMAIN, entidade, contexto)
        try:
            async with asyncio.timeout(20):
                await self.hass.services.async_call(
                    dominio, servico, {"entity_id": entidade, **dados}, True, contexto
                )
        except (TimeoutError, HomeAssistantError, ValueError) as erro:
            _LOGGER.warning("%s em %s falhou: %s", acao, entidade, type(erro).__name__)
            raise ErroGuara(f"{aparelho.nome} não respondeu.") from erro
        return aparelho

    async def mostra(self, contexto: Context | None = None) -> None:
        """Liga a TV em que a TV box está e troca para a entrada dela, pelo cabo HDMI."""
        if contexto is not None:
            if not self.permitido:
                raise ErroGuara("O controle da casa está desligado no Home Assistant.")
            if not self._ritmo_ia.cabe():
                raise ErroGuara("Foram pedidos demais em um minuto. Espere um pouco.")
            pedido = "pediu na conversa: mostrar o Guará na TV"
            async_log_entry(self.hass, "Guará", pedido, DOMAIN, None, contexto)
        # Com a própria tela apagada, a TV ligaria em uma imagem preta.
        if self.estado and not self.estado.tela:
            await self.pede("tela", True)
        await self.pede("tv", "mostrar", ESPERA_TV)

    async def _troca_voz(self) -> None:
        """Liga ou desliga as respostas faladas; não mexe em aparelho nenhum."""
        if not self.pode_falar:
            raise ErroGuara("A voz não está disponível agora.")
        if not self._ritmo_tv.cabe():
            raise ErroGuara("Foram pedidos demais em um minuto. Espere um pouco.")
        ligar = self.entry.options.get(CONF_FALAR) is not True
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, CONF_FALAR: ligar}
        )
        if not ligar:
            await self.cala()

    async def _pela_tv(self, mensagem: dict[str, Any]) -> None:
        entidade, pedido, nivel = mensagem.get("e"), mensagem.get("c"), mensagem.get("v")
        resposta: dict[str, Any] = {"t": "feito", "ok": True}
        try:
            if pedido == "voz":
                await self._troca_voz()
                return
            aparelho = next((a for a in self.liberados() if a.entidade == entidade), None)
            acao = _acao_do_toque(aparelho, pedido) if aparelho else ""
            await self.aciona(str(entidade), acao, nivel, Context(), pela_ia=False)
        except ErroGuara as erro:
            resposta = {"t": "feito", "ok": False, "erro": str(erro)}
        with suppress(ConnectionError):
            await self._manda(resposta)

    @callback
    def vigia(self) -> None:
        """Passa a acompanhar os aparelhos escolhidos; chamado de novo quando a escolha muda."""
        self.para_vigia()
        escolhidos = self.entry.options.get(CONF_APARELHOS, []) if self.permitido else []
        self._desfaz_vigia = async_track_state_change_event(
            self.hass,
            [
                *escolhidos,
                *([caixa] if (caixa := self.entry.options.get(CONF_CAIXA)) else []),
                "sun.sun",
                *self.hass.states.async_entity_ids("weather"),
            ],
            self._mudou,
        )
        self.modos.vigia()
        self.diagnostico.vigia()
        self._agenda_casa()
        self._avisa()

    @callback
    def para_vigia(self) -> None:
        """Deixa de acompanhar os aparelhos."""
        for desfaz in (self._desfaz_vigia, self._desfaz_envio):
            if desfaz:
                desfaz()
        self._desfaz_vigia = self._desfaz_envio = None
        self.modos.para()
        self.diagnostico.para()

    @callback
    def _mudou(self, _: Event) -> None:
        self._agenda_casa()

    @callback
    def _agenda_casa(self) -> None:
        # Ligar uma luz gera várias mudanças seguidas; a TV só precisa da última.
        if self._desfaz_envio is None and self._ws is not None:
            self._desfaz_envio = async_call_later(self.hass, 0.2, self._hora_da_casa)

    async def _hora_da_casa(self, _: Any) -> None:
        self._desfaz_envio = None
        with suppress(ConnectionError):
            await self._manda_casa()

    async def _manda_casa(self) -> None:
        casa = {
            "t": "casa",
            "permitido": self.permitido,
            "clima": regras.clima(self.hass),
            "voz": self.entry.options.get(CONF_FALAR) is True if self.pode_falar else None,
            "itens": [
                {
                    "e": a.entidade,
                    "n": a.nome,
                    "a": a.comodo,
                    "s": a.situacao,
                    "l": a.ligado,
                    "v": a.nivel,
                }
                for a in self.liberados()[:60]
            ],
        }
        if casa != self._casa_enviada:
            self._casa_enviada = casa
            await self._manda(casa)

    # --- fim de tarefa ---

    @callback
    def _openbot_avisa(self, pedido: openbot.Pedido) -> None:
        """Conta o fim de um pedido ao OpenBot, ou que ele parou para perguntar algo."""
        if pedido.ativo:
            aviso = "O OpenBot precisa de uma decisão sua. Abra o OpenBot para responder."
            if self.modos.quieto:
                self.no_sino(aviso, "guara_tarefa")
            else:
                self.fala(aviso)
            return
        inicio = {"pronta": "O OpenBot terminou.", "cancelada": "O pedido ao OpenBot parou."}.get(
            pedido.situacao, "O OpenBot não conseguiu terminar."
        )
        resumo = next((linha for linha in pedido.resposta.split("\n") if linha), "")
        if not self.modos.quieto:
            self.fala(f"{inicio} {resumo[:500]}".strip())
        segundos = (dt_util.utcnow() - datetime.fromisoformat(pedido.quando)).total_seconds()
        self._terminou(
            Fim(pedido.situacao, pedido.texto, pedido.resposta[:1000], round(segundos), None)
        )

    @callback
    def _terminou(self, fim: Fim) -> None:
        for ouvinte in tuple(self._ouvintes_fim):
            ouvinte(fim)
        titulo = {"pronta": "Tarefa pronta", "cancelada": "Tarefa cancelada"}.get(
            fim.fim, "A tarefa não deu certo"
        )
        mensagem = f"{fim.tarefa[:120]}\n\n{fim.resposta[:300]}".strip()
        if self.modos.quieto:
            self.no_sino(f"{titulo}: {mensagem}", "guara_tarefa")
        elif destino := self.entry.options.get(CONF_AVISAR):
            self.entry.async_create_task(
                self.hass,
                self._avisa_no_celular(destino, titulo, mensagem),
                "guara avisar no celular",
            )

    @callback
    def no_sino(self, texto: str, chave: str) -> None:
        """Deixa um aviso escrito no Home Assistant."""
        persistent_notification.async_create(self.hass, texto, "Guará", chave)

    @callback
    def _fim_do_filme(self) -> None:
        """Fala, de uma vez, os lembretes que esperaram a TV parar."""
        if self._guardados:
            self.fala(f"Enquanto a TV estava ligada: {'; '.join(self._guardados)}.", lembrete=True)
            self._guardados.clear()

    @callback
    def _lembrete(self, item: memoria.Item, atrasado: bool) -> None:
        """Avisa no Home Assistant e no celular; em voz, só na hora certa."""
        texto = f"Lembrete: {item.texto}"
        if atrasado and item.quando:
            texto += f" (era para {dt_util.as_local(item.quando):%d/%m às %H:%M})"
        elif self.modos.cinema:
            self._guardados.append(item.texto)
        else:
            self.fala(texto, lembrete=True)
        self.no_sino(texto, f"guara_lembrete_{item.numero}")
        if destino := self.entry.options.get(CONF_AVISAR):
            self.entry.async_create_task(
                self.hass,
                self._avisa_no_celular(destino, "Lembrete", texto),
                "guara lembrar no celular",
            )

    async def _avisa_no_celular(self, destino: str, titulo: str, mensagem: str) -> None:
        dados = {"entity_id": destino, "title": f"Guará: {titulo}", "message": mensagem}
        try:
            await self.hass.services.async_call("notify", "send_message", dados, True)
        except HomeAssistantError as erro:
            _LOGGER.warning("Aviso no celular falhou: %s", type(erro).__name__)


def _acao_do_toque(aparelho: regras.Aparelho, pedido: Any) -> str:
    """O que OK e as setas do controle significam para cada tipo de aparelho."""
    if pedido == "nivel":
        return "brilho" if aparelho.tipo == "luz" else "volume"
    if pedido == "apagar":
        return "desligar"
    if pedido != "ok":
        return ""
    if aparelho.tipo == "som":
        toque = "pausar" if aparelho.situacao == "tocando" else "tocar"
        if toque in aparelho.acoes:
            return toque
    return "desligar" if aparelho.ligado else "ligar"
