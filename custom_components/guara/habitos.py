"""Horários que se repetem no histórico viram sugestão de automação. Aqui, nada é criado.

Quem cria é a pessoa, com um toque no card e a permissão da conta dela no Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING, Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

if TYPE_CHECKING:
    from .guara import Guara

# O Home Assistant guarda dez dias, se ninguém mudar.
DIAS = 10
MIN_DIAS, PARTE = 5, 0.6
# O dia vira de madrugada: apagar a luz à 0h30 ainda é a noite anterior.
VIRADA = timedelta(hours=5)
FOLGA = 30
# Ligar por engano e desligar em seguida não é começar a usar.
USO_MINIMO = timedelta(minutes=10)
RECUSA = timedelta(days=30)
ESPERA_INICIAL = 600
_SEM_LEITURA = ("", STATE_UNAVAILABLE, STATE_UNKNOWN)
_DESLIGADO = ("off", "standby")

type Trocas = list[tuple[datetime, bool]]


@dataclass(frozen=True, slots=True)
class Achado:
    """Um horário que se repete."""

    ligar: bool
    hora: str
    vezes: int
    dias: int


@dataclass(frozen=True, slots=True)
class Sugestao:
    """O hábito de um aparelho, em palavras e já no formato de automação."""

    chave: str
    texto: str
    automacao: dict[str, Any]


def acha(trocas: Trocas, agora: datetime) -> list[Achado]:
    """A hora da primeira vez que liga e da última que desliga, se elas se repetem."""
    hoje = (agora - VIRADA).date()
    primeiras: dict[Any, int] = {}
    ultimas: dict[Any, int] = {}
    dias = set()
    for n, (quando, ligou) in enumerate(trocas):
        momento = quando - VIRADA
        dia, minuto = momento.date(), momento.hour * 60 + momento.minute
        # O dia de hoje ainda não acabou.
        if dia >= hoje:
            continue
        dias.add(dia)
        if not ligou:
            ultimas[dia] = minuto
        elif dia not in primeiras:
            seguinte = next((q for q, aceso in trocas[n + 1 :] if not aceso), None)
            if seguinte is None or seguinte - quando >= USO_MINIMO:
                primeiras[dia] = minuto
    if not dias:
        return []
    observados = (hoje - min(dias)).days
    achados = []
    for ligar, minutos in ((True, list(primeiras.values())), (False, list(ultimas.values()))):
        if hora := _repete(minutos, observados):
            achados.append(Achado(ligar, *hora, observados))
    return achados


def _repete(minutos: list[int], dias: int) -> tuple[str, int] | None:
    if not minutos:
        return None
    meio = median(minutos)
    perto = [m for m in minutos if abs(m - meio) <= FOLGA]
    if len(perto) < max(MIN_DIAS, PARTE * dias):
        return None
    # Ninguém aperta um botão no mesmo minuto todo dia: isso já é uma automação.
    if sum(abs(m - meio) <= 1 for m in perto) >= 0.8 * len(perto):
        return None
    minuto = (round(median(perto) / 5) * 5 + int(VIRADA.total_seconds()) // 60) % 1440
    return f"{minuto // 60:02d}:{minuto % 60:02d}", len(perto)


async def historico(hass: HomeAssistant, entidades: Iterable[str]) -> dict[str, Trocas]:
    """Quando cada aparelho ligou e desligou, no relógio daqui."""
    if "recorder" not in hass.config.components or not (lista := list(entidades)):
        return {}
    lido = await get_instance(hass).async_add_executor_job(
        lambda: get_significant_states(
            hass,
            dt_util.utcnow() - timedelta(days=DIAS),
            None,
            lista,
            significant_changes_only=False,
            no_attributes=True,
        )
    )
    trocas: dict[str, Trocas] = {}
    for entidade, estados in lido.items():
        anterior, daqui = None, trocas.setdefault(entidade, [])
        for estado in estados:
            if estado.state in _SEM_LEITURA:
                continue
            ligado = estado.state not in _DESLIGADO
            if anterior not in (None, ligado):
                daqui.append((dt_util.as_local(estado.last_changed), ligado))
            anterior = ligado
    return trocas


class Habitos:
    """As sugestões de agora e as que a pessoa já recusou."""

    def __init__(self, hass: HomeAssistant, guara: Guara, mudou: Callable[[], None]) -> None:
        self._hass = hass
        self._guara = guara
        self._mudou = mudou
        self._guarda: Store[dict[str, str]] = Store(hass, 1, f"{DOMAIN}.habitos", private=True)
        self._recusadas: dict[str, str] = {}
        self._desfaz: list[Callable[[], None]] = []
        self.lista: list[Sugestao] = []

    async def carrega(self) -> None:
        """Lê as recusas e marca as buscas: logo depois de ligar e toda madrugada."""
        self._recusadas = await self._guarda.async_load() or {}
        self._desfaz = [
            async_call_later(self._hass, ESPERA_INICIAL, self.procura),
            async_track_time_change(self._hass, self.procura, hour=5, minute=10, second=0),
        ]

    @callback
    def para(self) -> None:
        """Desmarca as buscas."""
        for desfaz in self._desfaz:
            desfaz()
        self._desfaz = []

    async def procura(self, _: Any = None) -> None:
        """Refaz a lista, da mais repetida para a menos."""
        agora = dt_util.now()
        # Caixa de som não entra: música tocando em uma hora certa não é um aparelho ligado.
        aparelhos = {a.entidade: a for a in self._guara.liberados() if a.tipo != "som"}
        achadas = []
        for entidade, trocas in (await historico(self._hass, list(aparelhos))).items():
            aparelho = aparelhos[entidade]
            for achado in acha(trocas, agora):
                # Ligar uma TV sozinha, sem ninguém olhando, só gasta energia.
                if achado.ligar and aparelho.tipo != "luz":
                    continue
                sugestao = _sugestao(entidade, aparelho.nome, achado)
                if not self._recusada(sugestao.chave, agora):
                    achadas.append((achado.vezes / achado.dias, sugestao))
        achadas.sort(key=lambda par: par[0], reverse=True)
        self.lista = [sugestao for _, sugestao in achadas]
        self._mudou()

    def _recusada(self, chave: str, agora: datetime) -> bool:
        quando = dt_util.parse_datetime(self._recusadas.get(chave, ""))
        return quando is not None and dt_util.as_utc(agora) - quando < RECUSA

    async def responde(self, chave: str) -> bool:
        """Tira a sugestão da lista, aceita ou recusada; ela só pode voltar em um mês."""
        if chave not in {s.chave for s in self.lista}:
            return False
        self._recusadas[chave] = dt_util.utcnow().isoformat()
        self.lista = [s for s in self.lista if s.chave != chave]
        await self._guarda.async_save(self._recusadas)
        self._mudou()
        return True

    def primeira(self) -> dict[str, Any] | None:
        """A que o card mostra: uma por vez."""
        return asdict(self.lista[0]) if self.lista else None


def _sugestao(entidade: str, nome: str, achado: Achado) -> Sugestao:
    verbo, servico = ("ligar", "turn_on") if achado.ligar else ("desligar", "turn_off")
    dominio = entidade.split(".", 1)[0]
    return Sugestao(
        f"{entidade}:{verbo}",
        f"Você costuma {verbo} {nome} perto das {achado.hora} "
        f"({achado.vezes} dos últimos {achado.dias} dias).",
        {
            "alias": f"Guará: {verbo} {nome} às {achado.hora}",
            "description": "Criada a partir de um hábito que o Guará notou.",
            "triggers": [{"trigger": "time", "at": f"{achado.hora}:00"}],
            "conditions": [],
            "actions": [{"action": f"{dominio}.{servico}", "target": {"entity_id": entidade}}],
            "mode": "single",
        },
    )
