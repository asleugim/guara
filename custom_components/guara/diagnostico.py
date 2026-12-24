"""O Guará confere a si mesmo e avisa no sino, mesmo com a TV box fora do ar.

O aviso sai daqui, do Home Assistant, porque um assistente parado não tem como contar que parou.
Só problemas dele: os da casa e dos servidores são de `conferir_a_casa`.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CONF_FALAR, CONF_TV, DOMAIN

if TYPE_CHECKING:
    from .guara import Guara

INTERVALO = timedelta(minutes=1)
# Um reinício ou uma troca do cabo para o Wi-Fi se resolve sozinho antes disso.
FIRMEZA = timedelta(minutes=5)
JANELA = timedelta(hours=1)
QUENTE, CHEIO, LENTO, MIN_RESPOSTAS = 85, 90, 20, 3
AVISO = "guara_diagnostico"


@dataclass(frozen=True, slots=True)
class Problema:
    """Um defeito do próprio Guará e o que a pessoa pode fazer."""

    chave: str
    texto: str
    dica: str


class Diagnostico:
    """Os problemas que duraram, conferidos a cada minuto."""

    def __init__(self, hass: HomeAssistant, guara: Guara, mudou: Callable[[], None]) -> None:
        self._hass = hass
        self._guara = guara
        self._mudou = mudou
        self._desde: dict[str, datetime] = {}
        self._solta: Callable[[], None] | None = None
        self.problemas: list[Problema] = []
        # Quando cada resposta do modelo começou a chegar, e em quantos segundos; None se falhou.
        self.respostas: deque[tuple[datetime, float | None]] = deque(maxlen=10)

    @callback
    def vigia(self) -> None:
        """Começa a conferir."""
        self.para()
        self._solta = async_track_time_interval(self._hass, self._olha, INTERVALO)

    @callback
    def para(self) -> None:
        """Deixa de conferir."""
        if self._solta:
            self._solta()
            self._solta = None

    @callback
    def respondeu(self, segundos: float | None) -> None:
        """Anota uma ida ao modelo."""
        self.respostas.append((dt_util.utcnow(), segundos))

    async def confere(self) -> list[Problema]:
        """Tudo o que está errado neste instante."""
        guara, achados = self._guara, []
        if not guara.conectado:
            achados.append(
                Problema(
                    "contato",
                    "A TV box está sem contato com o Home Assistant.",
                    "Veja se ela está ligada na tomada e com rede.",
                )
            )
        else:
            achados += self._da_caixa() + self._do_modelo()
        if not guara.memoria.pronta:
            achados.append(
                Problema(
                    "memoria",
                    "A memória não abriu, e os lembretes não vão tocar.",
                    "Reinicie o Home Assistant; se continuar, restaure uma cópia de segurança.",
                )
            )
        opcoes = guara.entry.options
        if opcoes.get(CONF_FALAR) is True and not guara.pode_falar:
            achados.append(
                Problema(
                    "voz",
                    "A caixa de som da voz está sem contato.",
                    "Veja se ela está ligada e na rede.",
                )
            )
        if (tv := opcoes.get(CONF_TV)) and self._hass.states.get(tv) is None:
            achados.append(
                Problema(
                    "cinema",
                    "A TV escolhida para o modo cinema não existe mais.",
                    "Escolha outra nas opções do Guará.",
                )
            )
        if guara.usa_openbot:
            soquete = Path(self._hass.config.path(DOMAIN, "openbot.sock"))
            if not await self._hass.async_add_executor_job(soquete.exists):
                achados.append(
                    Problema(
                        "openbot",
                        "A ponte com o OpenBot não está rodando.",
                        "Veja no servidor o serviço guara-ponte.",
                    )
                )
        return achados

    def _da_caixa(self) -> list[Problema]:
        estado = self._guara.estado
        if estado is None:
            return []
        casos = (
            (
                estado.situacao == "sem_chave",
                "chave",
                "Falta a chave do modelo na TV box.",
                "Guarde a chave na TV box.",
            ),
            (
                estado.rede == "wifi",
                "rede",
                "A TV box está no Wi-Fi reserva: o cabo de rede está sem sinal.",
                "Confira as duas pontas do cabo de rede dela.",
            ),
            (
                (estado.temperatura or 0) >= QUENTE,
                "calor",
                f"A TV box está quente: {estado.temperatura:g} °C."
                if estado.temperatura is not None
                else "",
                "Deixe espaço em volta dela para o ar passar.",
            ),
            (
                (estado.disco or 0) >= CHEIO,
                "disco",
                f"O cartão da TV box está {estado.disco or 0:g}% cheio.",
                "Apague trabalhos antigos do Guará.",
            ),
            (
                bool(estado.parados),
                "servico",
                f"Parou na TV box: {', '.join(estado.parados)}.",
                "Tire a TV box da tomada e ligue de novo.",
            ),
        )
        return [Problema(chave, texto, dica) for vale, chave, texto, dica in casos if vale]

    def _do_modelo(self) -> list[Problema]:
        agora = dt_util.utcnow()
        recentes = [s for quando, s in self.respostas if agora - quando <= JANELA]
        if len(recentes) < MIN_RESPOSTAS:
            return []
        dica = "Troque o modelo pelo controle da TV box ou pelo Home Assistant."
        ultimas = recentes[-MIN_RESPOSTAS:]
        if all(s is None for s in ultimas):
            return [Problema("modelo", "O serviço do modelo falhou nas últimas respostas.", dica)]
        tempos = [s for s in recentes if s is not None]
        if len(tempos) >= MIN_RESPOSTAS and (meio := median(tempos)) >= LENTO:
            texto = f"O modelo está lento: leva uns {meio:.0f} segundos para começar a responder."
            return [Problema("lento", texto, dica)]
        return []

    def leituras(self) -> dict[str, str]:
        """Os números dele, para quem perguntar como ele está."""
        estado = self._guara.estado if self._guara.conectado else None
        lidos = {
            "temperatura": f"{estado.temperatura:g} °C"
            if estado and estado.temperatura is not None
            else "",
            "cartao": f"{estado.disco:g}% cheio" if estado and estado.disco is not None else "",
            "rede": {"cabo": "cabo", "wifi": "Wi-Fi reserva"}.get(estado.rede, "")
            if estado
            else "",
            "modelo": estado.modelo if estado else "",
        }
        tempos = [s for _, s in self.respostas if s is not None]
        if tempos:
            lidos["resposta_do_modelo"] = f"começa em uns {median(tempos):.0f} segundos"
        return {nome: lido for nome, lido in lidos.items() if lido}

    async def _olha(self, _: Any = None) -> None:
        agora = dt_util.utcnow()
        achados = await self.confere()
        self._desde = {p.chave: self._desde.get(p.chave, agora) for p in achados}
        firmes = [p for p in achados if agora - self._desde[p.chave] >= FIRMEZA]
        if firmes == self.problemas:
            return
        antes = {p.chave for p in self.problemas}
        self.problemas = firmes
        if not firmes:
            persistent_notification.async_dismiss(self._hass, AVISO)
        elif {p.chave for p in firmes} != antes:
            texto = "\n".join(f"- {p.texto} {p.dica}" for p in firmes)
            self._guara.no_sino(texto, AVISO)
        self._mudou()
