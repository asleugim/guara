"""Quais aparelhos o Guará alcança e o que pode fazer com cada um.

Tudo aqui é lista do que pode; o que não está escrito é recusado. As regras valem de novo a cada
pedido, para que um aparelho marcado por engano, ou que mudou depois, continue fora do alcance.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import timedelta
from time import monotonic
from typing import Any

from homeassistant.components.media_player import MediaPlayerEntityFeature as Recurso
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .leitura import texto
from .tempo import CONDICOES

DOMINIOS = ("light", "media_player", "switch")
# Um "interruptor transformado em luz" ou um grupo esconde o que está por trás: poderia ser a tomada
# do servidor com nome de lâmpada.
_PLATAFORMAS_FORA = frozenset({"switch_as_x", "group", "pc_windows", "portainer", "guara"})
# Único tipo de interruptor aceito: os que o dono escreveu, como um que liga a TV por infravermelho.
_INTERRUPTOR_ACEITO = "template"
_VIZINHOS_FORA = frozenset({"camera", "siren", "lock", "alarm_control_panel"})
# Repetem um aparelho que já aparece por outra integração, ou são só telas de um aplicativo.
_NAO_SUGERIR = frozenset({"localtuya", "jellyfin", "plex", "dlna_dmr", "cast"})

CORES = {
    "branco": (255, 255, 255),
    "vermelho": (255, 0, 0),
    "laranja": (255, 110, 0),
    "amarelo": (255, 210, 0),
    "verde": (0, 255, 0),
    "azul": (0, 60, 255),
    "roxo": (140, 0, 255),
    "rosa": (255, 60, 150),
}
_MODOS_DE_COR = {"hs", "rgb", "rgbw", "rgbww", "xy"}
_ACOES_DE_MIDIA = {
    "ligar": (Recurso.TURN_ON, "turn_on", None),
    "desligar": (Recurso.TURN_OFF, "turn_off", None),
    "volume": (Recurso.VOLUME_SET, "volume_set", None),
    "mudo": (Recurso.VOLUME_MUTE, "volume_mute", {"is_volume_muted": True}),
    "com som": (Recurso.VOLUME_MUTE, "volume_mute", {"is_volume_muted": False}),
    "tocar": (Recurso.PLAY, "media_play", None),
    "pausar": (Recurso.PAUSE, "media_pause", None),
    "parar": (Recurso.STOP, "media_stop", None),
    "próxima": (Recurso.NEXT_TRACK, "media_next_track", None),
    "anterior": (Recurso.PREVIOUS_TRACK, "media_previous_track", None),
    "fonte": (Recurso.SELECT_SOURCE, "select_source", None),
}
MAX_FONTES = 30
ACOES = ("brilho", "cor", *_ACOES_DE_MIDIA)
_DESLIGADO = {"off", "standby", STATE_UNAVAILABLE, STATE_UNKNOWN}
_SITUACAO_DE_MIDIA = {
    "off": "desligada",
    "standby": "desligada",
    "on": "ligada",
    "idle": "parada",
    "playing": "tocando",
    "paused": "pausada",
    "buffering": "carregando",
}


@callback
def clima(hass: HomeAssistant) -> dict[str, Any] | None:
    """Temperatura e tempo lá fora, só para a tela inicial da TV; não vai para a conversa."""
    for estado in hass.states.async_all("weather"):
        graus = estado.attributes.get("temperature")
        if estado.state in CONDICOES and isinstance(graus, int | float):
            return {
                "t": round(graus),
                "s": CONDICOES[estado.state],
                "c": estado.state,
                **_sol(hass),
            }
    return None


def _sol(hass: HomeAssistant) -> dict[str, Any]:
    """Altura do sol e quanto do dia já passou, para o cenário da TV. O endereço da casa não sai."""
    sol = hass.states.get("sun.sun")
    altura = sol.attributes.get("elevation") if sol else None
    if not isinstance(altura, int | float):
        return {}
    passou = None
    nasce = dt_util.parse_datetime(str(sol.attributes.get("next_rising")))
    poe = dt_util.parse_datetime(str(sol.attributes.get("next_setting")))
    if sol.state == "above_horizon" and nasce and poe:
        inicio = nasce - timedelta(days=1)
        passou = round(min(1, max(0, (dt_util.utcnow() - inicio) / (poe - inicio))), 2)
    return {
        "alt": round(altura),
        "p": passou,
        "sobe": sol.attributes.get("rising") is True,
        "sul": hass.config.latitude < 0,
    }


class ValorInvalido(ValueError):
    """O valor pedido não serve para a ação."""


@dataclass(frozen=True, slots=True)
class Aparelho:
    """Um aparelho liberado, já sem nada além do que pode sair do Home Assistant."""

    entidade: str
    nome: str
    comodo: str
    tipo: str
    acoes: tuple[str, ...]
    situacao: str
    ligado: bool
    nivel: int | None
    fontes: tuple[str, ...] = ()


@callback
def alcancavel(hass: HomeAssistant, entidade: str) -> bool:
    """Diz se as regras deixam este aparelho ser liberado."""
    registro = er.async_get(hass)
    item = registro.async_get(entidade)
    if item is None or item.domain not in DOMINIOS:
        return False
    if item.disabled_by or item.hidden_by or item.entity_category:
        return False
    if item.platform in _PLATAFORMAS_FORA:
        return False
    if item.domain == "switch" and item.platform != _INTERRUPTOR_ACEITO:
        return False
    if item.device_id is None:
        return True
    vizinhos = er.async_entries_for_device(registro, item.device_id, include_disabled_entities=True)
    return not any(v.domain in _VIZINHOS_FORA for v in vizinhos)


@callback
def candidatos(hass: HomeAssistant) -> list[str]:
    """Tudo o que pode aparecer na tela de escolha."""
    return sorted(e for e in er.async_get(hass).entities if alcancavel(hass, e))


@callback
def sugeridos(hass: HomeAssistant) -> list[str]:
    """O que já vem marcado: em uso agora, sem repetir o mesmo aparelho."""
    registro = er.async_get(hass)
    escolhidos: dict[str, str] = {}
    # O Music Assistant recria TVs com o mesmo nome; a integração da própria TV tem preferência.
    por_ultimo = sorted(
        candidatos(hass), key=lambda e: registro.async_get(e).platform == "music_assistant"
    )
    for entidade in por_ultimo:
        estado = hass.states.get(entidade)
        if registro.async_get(entidade).platform in _NAO_SUGERIR:
            continue
        if estado and estado.state != STATE_UNAVAILABLE:
            escolhidos.setdefault(estado.name.casefold(), entidade)
    return sorted(escolhidos.values())


@callback
def _comodo(hass: HomeAssistant, entidade: str) -> str:
    item = er.async_get(hass).async_get(entidade)
    area = item.area_id
    if not area and item.device_id and (aparelho := dr.async_get(hass).async_get(item.device_id)):
        area = aparelho.area_id
    achada = ar.async_get(hass).async_get_area(area) if area else None
    return achada.name if achada else ""


def _acoes(estado: State) -> tuple[str, ...]:
    if estado.state == STATE_UNAVAILABLE:
        return ()
    if estado.domain == "media_player":
        recursos = Recurso(int(estado.attributes.get("supported_features") or 0))
        return tuple(
            a
            for a, (recurso, _, _) in _ACOES_DE_MIDIA.items()
            if recurso in recursos and (a != "fonte" or _fontes(estado))
        )
    acoes = ["ligar", "desligar"]
    if estado.domain == "light":
        modos = {str(m) for m in estado.attributes.get("supported_color_modes") or ()}
        if modos - {"onoff", "unknown"}:
            acoes.append("brilho")
        if modos & _MODOS_DE_COR:
            acoes.append("cor")
    return tuple(acoes)


def _fontes(estado: State) -> tuple[str, ...]:
    """Os aplicativos e entradas de uma TV; só nomes que caibam inteiros em uma linha."""
    lista = estado.attributes.get("source_list")
    if estado.attributes.get("device_class") != "tv" or not isinstance(lista, list):
        return ()
    return tuple(f for f in lista[:MAX_FONTES] if isinstance(f, str) and f and texto(f, 40) == f)


def _nivel(estado: State, acoes: tuple[str, ...]) -> int | None:
    if "brilho" in acoes:
        brilho = estado.attributes.get("brightness")
        return round(brilho / 2.55) if isinstance(brilho, int | float) else 0
    volume = estado.attributes.get("volume_level")
    if "volume" in acoes and isinstance(volume, int | float):
        return round(volume * 100)
    return None


def _situacao(estado: State) -> str:
    if estado.state == STATE_UNAVAILABLE:
        return "sem contato"
    if estado.domain == "media_player":
        return _SITUACAO_DE_MIDIA.get(estado.state, "ligada")
    fim = "a" if estado.domain == "light" else "o"
    return f"ligad{fim}" if estado.state == "on" else f"desligad{fim}"


def _tipo(estado: State) -> str:
    if estado.domain == "light":
        return "luz"
    if estado.domain == "switch":
        return "interruptor"
    return "TV" if estado.attributes.get("device_class") == "tv" else "som"


@callback
def aparelhos(hass: HomeAssistant, escolhidos: list[str]) -> list[Aparelho]:
    """Os escolhidos que as regras aceitam, cada um com nome único.

    O título do que está tocando fica de fora: é texto de terceiros, que poderia trazer ordens
    escondidas para o modelo.
    """
    lista: list[Aparelho] = []
    usados: set[str] = set()
    for entidade in escolhidos:
        estado = hass.states.get(entidade)
        if estado is None or not alcancavel(hass, entidade):
            continue
        comodo = _comodo(hass, entidade)
        base = nome = " ".join(estado.name.split())[:60]
        if nome.casefold() in usados and comodo:
            base = nome = f"{base} ({comodo})"
        n = 2
        while nome.casefold() in usados:
            nome, n = f"{base} {n}", n + 1
        usados.add(nome.casefold())
        acoes = _acoes(estado)
        lista.append(
            Aparelho(
                entidade,
                nome,
                comodo,
                _tipo(estado),
                acoes,
                _situacao(estado),
                estado.state not in _DESLIGADO,
                _nivel(estado, acoes),
                _fontes(estado),
            )
        )
    return lista


def _porcento(valor: Any) -> int:
    try:
        lido = float(str(valor).strip().rstrip("%").strip())
    except ValueError as erro:
        raise ValorInvalido("diga um número de 0 a 100") from erro
    if not 0 <= lido <= 100:
        raise ValorInvalido("diga um número de 0 a 100")
    return round(lido)


def servico(
    dominio: str, acao: str, valor: Any = None, fontes: tuple[str, ...] = ()
) -> tuple[str, dict[str, Any]]:
    """Traduz uma ação para o serviço do Home Assistant e os dados dele."""
    if dominio == "media_player":
        _, nome, fixos = _ACOES_DE_MIDIA[acao]
        if acao == "volume":
            return nome, {"volume_level": _porcento(valor) / 100}
        if acao == "fonte":
            pedida = str(valor).strip().casefold()
            fonte = next((f for f in fontes if f.casefold() == pedida), None)
            if fonte is None:
                raise ValorInvalido("possíveis: " + ", ".join(fontes))
            return nome, {"source": fonte}
        return nome, dict(fixos or {})
    if acao == "brilho":
        porcento = _porcento(valor)
        return ("turn_on", {"brightness_pct": porcento}) if porcento else ("turn_off", {})
    if acao == "cor":
        cor = CORES.get(str(valor).strip().casefold())
        if cor is None:
            raise ValorInvalido("cores possíveis: " + ", ".join(CORES))
        return "turn_on", {"rgb_color": list(cor)}
    return {"ligar": ("turn_on", {}), "desligar": ("turn_off", {})}[acao]


class Ritmo:
    """Limite de ações por minuto."""

    def __init__(self, maximo: int) -> None:
        self._maximo = maximo
        self._quando: deque[float] = deque()

    def cabe(self) -> bool:
        """Conta mais uma ação, se ainda couber neste minuto."""
        agora = monotonic()
        while self._quando and agora - self._quando[0] > 60:
            self._quando.popleft()
        if len(self._quando) >= self._maximo:
            return False
        self._quando.append(agora)
        return True
