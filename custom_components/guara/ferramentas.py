"""As ferramentas que o modelo pode pedir, e a separação entre a casa e a internet.

Uma página pode trazer ordens escondidas. Por isso a conversa que leu uma página perde o acesso à
casa, e a que usou a casa não lê páginas: nem uma ordem dessas chega aos aparelhos, nem o estado
deles sai em um endereço. O OpenBot é um terceiro lado: recebe só o que a pessoa pediu, nunca o que
veio de uma página ou da casa, e o que ele responde não aciona nada. Quem confere é cada
ferramenta, na hora de executar.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from . import conferencia, dia, memoria, musica, regras, tempo
from .const import DOMAIN, ESPERA_PAGINA
from .guara import ErroGuara, Guara
from .leitura import texto

CASA = "casa"
INTERNET = "internet"
OPENBOT = "openbot"
_RECUSAS = {
    CASA: "Esta conversa já usou a casa e só cuida dela. Peça em uma conversa nova.",
    INTERNET: "Esta conversa já leu a internet e só faz isso. Peça em uma conversa nova.",
    OPENBOT: "Esta conversa já usou o OpenBot e só fala com ele. Peça em uma conversa nova.",
}


class Separacao:
    """De que lado a conversa está. O primeiro uso decide, e não há volta."""

    def __init__(self, lado: str | None = None) -> None:
        self.lado = lado

    @classmethod
    def da_conversa(cls, conteudo: Iterable[conversation.Content]) -> Separacao:
        """Descobre o lado pelo que já foi usado; na dúvida, é internet, que não controla nada."""
        lado = None
        for item in conteudo:
            if not isinstance(item, conversation.ToolResultContent) or item.result.error:
                continue
            nome = item.tool_name
            # "Hass..." são os comandos que o próprio Home Assistant entendeu sem usar o modelo.
            if nome in (f.name for f in _DA_CASA) or nome.startswith("Hass"):
                lado = lado or CASA
            elif nome in (f.name for f in _DO_OPENBOT):
                lado = lado or OPENBOT
            else:
                return cls(INTERNET)
        return cls(lado)

    def entra(self, lado: str) -> None:
        """Escolhe o lado; levanta ErroGuara se a conversa já for do outro."""
        if self.lado not in (None, lado):
            raise ErroGuara(_RECUSAS[self.lado])
        self.lado = lado


class _Ferramenta(llm.Tool):
    integration = DOMAIN
    lado: str
    opcionais: tuple[str, ...] = ()

    def __init__(self, guara: Guara, separacao: Separacao) -> None:
        self._guara = guara
        self._separacao = separacao

    def campos(self) -> dict[str, Any]:
        """Os parâmetros, no formato que o modelo recebe."""
        return {}

    def ficha(self) -> dict[str, Any]:
        """A descrição enviada ao modelo."""
        campos = self.campos()
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": campos,
                    "required": [c for c in campos if c not in self.opcionais],
                },
            },
        }


class VerAparelhos(_Ferramenta):
    """Situação atual dos aparelhos liberados."""

    name = "ver_aparelhos"
    description = "Mostra a situação atual dos aparelhos da casa."
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Devolve nome, cômodo, situação e nível."""
        self._separacao.entra(CASA)
        return llm.ToolResult(
            {
                "aparelhos": [
                    {"nome": a.nome, "comodo": a.comodo, "situacao": a.situacao, "nivel": a.nivel}
                    for a in self._guara.liberados()
                ]
            }
        )


class VerSistemas(_Ferramenta):
    """Leituras escolhidas da rede, dos servidores, do computador e do ar da casa."""

    name = "ver_sistemas"
    description = (
        "Mostra como estão agora a internet, o Wi-Fi, a rede, os servidores, os serviços, o "
        "computador e a temperatura e a umidade dentro de casa."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Devolve as leituras de agora, por aparelho."""
        self._separacao.entra(CASA)
        return llm.ToolResult({"leituras": self._guara.leituras()})


class ConferirACasa(_Ferramenta):
    """Tudo o que importa ao dormir, sair ou chegar, de uma vez."""

    name = "conferir_a_casa"
    description = (
        "Confere a casa inteira de uma vez: o que está ligado, o que precisa de atenção, o tempo "
        "das próximas horas, os lembretes até amanhã e as rotinas guardadas. Só lê."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Reúne as leituras sem acionar nada."""
        self._separacao.entra(CASA)
        contexto = llm_context.context or Context()
        return llm.ToolResult(await conferencia.confere(hass, self._guara, contexto))


class VerTempo(_Ferramenta):
    """O tempo lá fora e a previsão."""

    name = "ver_tempo"
    description = (
        "Mostra o tempo lá fora agora e a previsão para as próximas horas e os próximos dias."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Devolve condições e números, sem o nome do lugar."""
        self._separacao.entra(CASA)
        lido = await tempo.previsao(hass, llm_context.context or Context())
        if lido is None:
            raise ErroGuara("A previsão do tempo está sem leitura agora.")
        return llm.ToolResult(lido)


class Controlar(_Ferramenta):
    """Aciona um aparelho liberado."""

    name = "controlar_aparelho"
    description = (
        "Aciona um aparelho da casa. Use só quando a pessoa pedir. Para vários aparelhos, chame "
        "uma vez para cada."
    )
    lado = CASA
    opcionais = ("valor",)
    annotations = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)

    def campos(self) -> dict[str, Any]:
        """O nome do aparelho é uma lista fechada, com os liberados de agora."""
        return {
            "aparelho": {"type": "string", "enum": [a.nome for a in self._guara.liberados()]},
            "acao": {"type": "string", "enum": list(regras.ACOES)},
            "valor": {
                "type": "string",
                "description": "Só para brilho e volume (0 a 100), para fonte (o nome do "
                "aplicativo ou da entrada da TV) e para cor (" + ", ".join(regras.CORES) + ")",
            },
        }

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Encontra o aparelho pelo nome e passa pelas regras."""
        self._separacao.entra(CASA)
        pedido = tool_input.tool_args
        nome = str(pedido.get("aparelho", "")).strip().casefold()
        achado = next((a for a in self._guara.liberados() if a.nome.casefold() == nome), None)
        acao = str(pedido.get("acao", "")).strip().casefold()
        antes = await self._guara.aciona(
            achado.entidade if achado else "",
            acao,
            pedido.get("valor"),
            llm_context.context or Context(),
            pela_ia=True,
        )
        if acao in ("ligar", "desligar") and antes.ligado is (acao == "ligar"):
            return llm.ToolResult({"feito": True, "observacao": f"já estava {antes.situacao}"})
        return llm.ToolResult({"feito": True})


class MostrarNaTv(_Ferramenta):
    """Põe o Guará na TV em que ele está ligado."""

    name = "mostrar_guara_na_tv"
    description = (
        "Liga a TV em que você, o Guará, está ligado e mostra a sua tela nela. Use só quando a "
        "pessoa pedir para ver você na TV."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Espera a TV confirmar."""
        self._separacao.entra(CASA)
        await self._guara.mostra(llm_context.context or Context())
        return llm.ToolResult({"feito": True})


class Autodiagnostico(_Ferramenta):
    """Como o próprio Guará está."""

    name = "autodiagnostico"
    description = (
        "Confere você mesmo: contato, rede, temperatura, cartão, modelo, voz e memória. Use quando "
        "a pessoa perguntar se você está bem, lento ou com problema."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Confere na hora, sem esperar a vigia."""
        self._separacao.entra(CASA)
        achados = await self._guara.diagnostico.confere()
        return llm.ToolResult(
            {
                "problemas": [{"problema": p.texto, "o_que_fazer": p.dica} for p in achados],
                "leituras": self._guara.diagnostico.leituras(),
            }
        )


class VerHabitos(_Ferramenta):
    """Horários que se repetem na casa."""

    name = "ver_habitos"
    description = (
        "Mostra os horários em que a pessoa costuma ligar ou desligar aparelhos, para sugerir "
        "automações."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Procura de novo e só conta; criar é com a pessoa."""
        self._separacao.entra(CASA)
        habitos = self._guara.habitos
        await habitos.procura()
        return llm.ToolResult(
            {
                "habitos": [s.texto for s in habitos.lista],
                "observacao": "Você não cria automações: a pessoa cria tocando em Criar no card "
                "do Guará."
                if habitos.lista
                else "Ainda não há horário que se repita o bastante nos últimos dias.",
            }
        )


class TocarMusica(_Ferramenta):
    """Toca algo da biblioteca de músicas da casa."""

    name = "tocar_musica"
    description = (
        "Procura na biblioteca de músicas da casa e toca em uma caixa de som. Use só quando a "
        "pessoa pedir música. Se não achar, devolve as playlists que existem."
    )
    lado = CASA
    opcionais = ("artista", "onde")
    annotations = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)

    def campos(self) -> dict[str, Any]:
        """O nome pedido, o que ele é e onde tocar, em uma lista fechada."""
        return {
            "nome": {
                "type": "string",
                "description": "Nome da música, do artista, do álbum ou da playlist",
            },
            "tipo": {"type": "string", "enum": [*musica.TIPOS, "qualquer"]},
            "artista": {"type": "string", "description": "Só se a pessoa disser de quem é"},
            "onde": {
                "type": "string",
                "enum": [c.nome for c in self._guara.caixas_de_musica()],
                "description": "Só se a pessoa disser onde quer ouvir",
            },
        }

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Procura, toca e conta o que começou e onde."""
        self._separacao.entra(CASA)
        nome, artista, tipo, onde = (
            texto(tool_input.tool_args.get(c), 120).strip()
            for c in ("nome", "artista", "tipo", "onde")
        )
        if not nome:
            raise ErroGuara("Diga o nome da música, do artista, do álbum ou da playlist.")
        contexto = llm_context.context or Context()
        achado, playlists, lugar = await self._guara.toca(nome, artista, tipo, onde, contexto)
        if achado is None:
            return llm.ToolResult({"erro": "não achei na biblioteca", "playlists": playlists})
        return llm.ToolResult(
            {"tocando": achado.nome, "tipo": achado.tipo, "artista": achado.artista, **lugar}
        )


class LerPagina(_Ferramenta):
    """Lê uma página pública; quem busca é a TV box, que recusa endereços da rede da casa."""

    name = "ler_pagina"
    description = "Lê o texto de uma página pública da internet."
    lado = INTERNET
    annotations = llm.ToolAnnotations(read_only=True, destructive=False)

    def campos(self) -> dict[str, Any]:
        """Só o endereço."""
        return {"url": {"type": "string", "description": "Endereço http ou https"}}

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Marca a conversa antes de buscar, para que nada a alcance no meio do caminho."""
        self._separacao.entra(INTERNET)
        url = str(tool_input.tool_args.get("url", ""))[:2000]
        try:
            lido = await self._guara.pede("pagina", url, ESPERA_PAGINA)
        except ErroGuara:
            return llm.ToolResult({"erro": "não consegui ler esta página"})
        return llm.ToolResult({"texto_da_pagina": str(lido)[:12_000]})


class PedirAoOpenBot(_Ferramenta):
    """Entrega um trabalho ao agente do OpenBot, que responde depois."""

    name = "pedir_ao_openbot"
    description = (
        "Entrega um trabalho demorado ao OpenBot, como pesquisar, comparar ou escrever. Use só "
        "quando a pessoa pedir pelo OpenBot. A resposta chega depois, e a pessoa é avisada."
    )
    lado = OPENBOT
    annotations = llm.ToolAnnotations(destructive=False, idempotent=False, open_world=True)

    def campos(self) -> dict[str, Any]:
        """O pedido, com as palavras da pessoa."""
        return {
            "pedido": {
                "type": "string",
                "description": "O pedido completo, só com o que a pessoa disse",
            }
        }

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Marca a conversa antes de enviar."""
        _exige_openbot(self._guara)
        self._separacao.entra(OPENBOT)
        pedido = str(tool_input.tool_args.get("pedido", "")).strip()
        if not pedido:
            raise ErroGuara("Diga o que pedir ao OpenBot.")
        await self._guara.openbot.pede(pedido)
        return llm.ToolResult({"entregue": True, "observacao": "a resposta chega depois"})


class VerPedidoDoOpenBot(_Ferramenta):
    """O pedido mais recente e a resposta, se já houver."""

    name = "ver_pedido_do_openbot"
    description = "Mostra como está o pedido mais recente ao OpenBot e o que ele respondeu."
    lado = OPENBOT
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True)

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Lê o que já está guardado, sem chamar o OpenBot."""
        _exige_openbot(self._guara)
        self._separacao.entra(OPENBOT)
        openbot = self._guara.openbot
        if openbot.pedido is None:
            return llm.ToolResult({"situacao": "nenhum pedido feito"})
        return llm.ToolResult(
            {
                "pedido": openbot.pedido.texto,
                "situacao": openbot.situacao,
                "resposta_do_openbot": openbot.pedido.resposta,
            }
        )


class PararOpenBot(_Ferramenta):
    """Para o pedido em andamento."""

    name = "parar_openbot"
    description = "Para o pedido em andamento no OpenBot. Use só quando a pessoa pedir."
    lado = OPENBOT
    annotations = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Manda parar."""
        _exige_openbot(self._guara)
        self._separacao.entra(OPENBOT)
        await self._guara.openbot.para()
        return llm.ToolResult({"parando": True})


def _exige_openbot(guara: Guara) -> None:
    if not guara.usa_openbot:
        raise ErroGuara("Os pedidos ao OpenBot estão desligados no Home Assistant.")


_DO_OPENBOT = (PedirAoOpenBot, VerPedidoDoOpenBot, PararOpenBot)


class Lembrar(_Ferramenta):
    """Guarda ou troca uma memória."""

    name = "lembrar"
    description = (
        "Guarda algo que a pessoa pediu para lembrar. Tipos: preferencia (gostos), fato (sobre "
        "ela, a casa e os equipamentos), rotina (nome e passos, em texto) e lembrete (avisar em "
        "uma data)."
    )
    lado = CASA
    opcionais = ("quando", "troca")
    annotations = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)

    def campos(self) -> dict[str, Any]:
        """O tipo é uma lista fechada."""
        return {
            "tipo": {"type": "string", "enum": list(memoria.TIPOS)},
            "texto": {"type": "string", "description": "Frase curta que faça sentido sozinha"},
            "quando": {"type": "string", "description": "Só em lembrete: AAAA-MM-DD HH:MM"},
            "troca": {
                "type": "integer",
                "description": "Número da memória que esta corrige, se houver",
            },
        }

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Confere a data e guarda."""
        self._separacao.entra(CASA)
        pedido = tool_input.tool_args
        quando = None
        if escrito := pedido.get("quando"):
            try:
                quando = dt_util.parse_datetime(str(escrito))
            except ValueError:
                quando = None
            if quando is None:
                raise ErroGuara("Não entendi a data. Use AAAA-MM-DD HH:MM.")
            quando = dt_util.as_utc(quando)
        numero = await self._guara.memoria.grava(
            str(pedido.get("tipo", "")),
            str(pedido.get("texto", "")),
            quando,
            _numero(pedido["troca"]) if pedido.get("troca") else None,
        )
        return llm.ToolResult({"guardado": True, "numero": numero})


class BuscarNaMemoria(_Ferramenta):
    """Procura no que já foi guardado."""

    name = "buscar_na_memoria"
    description = (
        "Procura no que a pessoa pediu para lembrar. Sem busca, mostra as mais recentes; com tipo, "
        "só as desse tipo."
    )
    lado = CASA
    opcionais = ("busca", "tipo")
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    def campos(self) -> dict[str, Any]:
        """Os dois filtros são opcionais."""
        return {
            "busca": {"type": "string", "description": "Palavras do assunto"},
            "tipo": {"type": "string", "enum": list(memoria.TIPOS)},
        }

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Devolve número, tipo, texto e data."""
        self._separacao.entra(CASA)
        busca, tipo = (str(tool_input.tool_args.get(c) or "") for c in ("busca", "tipo"))
        guardadas = self._guara.memoria
        if busca:
            achadas = await guardadas.busca(busca)
        else:
            achadas = [i for i in reversed(guardadas.itens) if not i.feita]
        return llm.ToolResult(
            {
                "memorias": [
                    {
                        "numero": i.numero,
                        "tipo": i.tipo,
                        "texto": i.texto,
                        "quando": memoria.data(i),
                    }
                    for i in achadas
                    if tipo in ("", i.tipo)
                ][:20]
            }
        )


class Esquecer(_Ferramenta):
    """Apaga uma memória."""

    name = "esquecer"
    description = "Apaga uma memória pelo número. Use só quando a pessoa pedir para esquecer."
    lado = CASA
    annotations = llm.ToolAnnotations(destructive=True, idempotent=True, open_world=False)

    def campos(self) -> dict[str, Any]:
        """Uma por vez."""
        return {"numero": {"type": "integer"}}

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Apaga de vez."""
        self._separacao.entra(CASA)
        await self._guara.memoria.apaga(_numero(tool_input.tool_args.get("numero")))
        return llm.ToolResult({"apagada": True})


class VerODia(_Ferramenta):
    """O que mudou na casa e na rede em um dia."""

    name = "ver_o_dia"
    description = (
        "Mostra o que mudou em um dia: luzes, TVs, música, internet, serviços e a temperatura. "
        "Só há histórico dos últimos dias. Serviço parado não quer dizer que a internet caiu: para "
        "isso, vale só a leitura da internet."
    )
    lado = CASA
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    def campos(self) -> dict[str, Any]:
        """A data, já calculada a partir de hoje."""
        return {"dia": {"type": "string", "description": "AAAA-MM-DD"}}

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Lê o histórico só do que já é liberado."""
        self._separacao.entra(CASA)
        pedido = dt_util.parse_date(str(tool_input.tool_args.get("dia", "")))
        if pedido is None or pedido > dt_util.now().date():
            raise ErroGuara("Diga um dia que já passou, no formato AAAA-MM-DD.")
        if "recorder" not in hass.config.components:
            raise ErroGuara("O histórico do Home Assistant está desligado.")
        return llm.ToolResult(await dia.resumo(hass, self._guara.acompanhados(), pedido))


def _numero(valor: Any) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError) as erro:
        raise ErroGuara("Diga o número da memória.") from erro


_COM_PERMISSAO = (MostrarNaTv.name, VerHabitos.name)
_DA_MEMORIA = (Lembrar, BuscarNaMemoria, Esquecer)
_DA_CASA = (
    VerAparelhos,
    VerSistemas,
    ConferirACasa,
    VerTempo,
    Controlar,
    TocarMusica,
    MostrarNaTv,
    Autodiagnostico,
    VerHabitos,
    VerODia,
    *_DA_MEMORIA,
)


class ApiGuara(llm.API):
    """Reúne as ferramentas de uma resposta. Não é registrada: só o Guará a usa."""

    def __init__(self, hass: HomeAssistant, guara: Guara, separacao: Separacao, vez: str) -> None:
        # O Home Assistant reaproveita ferramentas quando o identificador se repete, e as antigas
        # guardam a separação da resposta anterior.
        super().__init__(hass=hass, id=f"{DOMAIN}-{vez}", name="Guará")
        self.separacao = separacao
        self._guara = guara
        self.ferramentas = [f(guara, separacao) for f in (*_DA_CASA, LerPagina, *_DO_OPENBOT)]

    def fichas(self) -> list[dict[str, Any]]:
        """Só o que ainda pode ser usado nesta conversa."""
        return [
            f.ficha()
            for f in self.ferramentas
            if self.separacao.lado in (None, f.lado)
            and (f.name != VerSistemas.name or self._guara.leituras())
            and (f.name != VerTempo.name or tempo.fonte(self._guara.hass))
            and (f.name != TocarMusica.name or self._guara.caixas_de_musica())
            and (f.name not in _COM_PERMISSAO or self._guara.permitido)
            and (f.lado != OPENBOT or self._guara.usa_openbot)
            and (not isinstance(f, _DA_MEMORIA) or self._guara.memoria.pronta)
        ]

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        """Entrega as ferramentas ao registro da conversa."""
        return llm.APIInstance(
            api=self, api_prompt="", llm_context=llm_context, tools=list(self.ferramentas)
        )
