"""O que o Guará pode ler sobre internet, rede, servidores e o clima da casa. Só leitura.

As leituras vão para o serviço de IA. Por isso ficam de fora, mesmo que estejam na escolha, o
celular, a presença de pessoas e qualquer nome ou valor com endereço de rede ou de aparelho.
"""

from __future__ import annotations

from collections.abc import Iterator
import re

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .leitura import texto

DOMINIOS = ("sensor", "binary_sensor")
MAX_LEITURAS = 150
_PLATAFORMAS_FORA = frozenset({"mobile_app", "guara"})
_CLASSES_FORA = frozenset(
    {
        "door",
        "garage_door",
        "lock",
        "motion",
        "moving",
        "occupancy",
        "opening",
        "presence",
        "sound",
        "vibration",
        "window",
    }
)
_ENDERECO = re.compile(
    r"\d{1,3}(?:\.\d{1,3}){3}"
    r"|(?:[0-9a-f]{2}[:_-]){3,}[0-9a-f]{2}"
    r"|[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){3,}",
    re.IGNORECASE,
)
_LIGA_DESLIGA = {
    "connectivity": ("conectado", "sem conexão"),
    "problem": ("com problema", "sem problema"),
    "running": ("funcionando", "parado"),
    "update": ("atualização disponível", "atualizado"),
}
# O estado que pede atenção em cada tipo; atualização disponível não pede.
_RUIM = {"connectivity": "off", "problem": "on", "running": "off"}
_FORA_DO_AR = frozenset({"down", "exited", "dead", "paused", "restarting"})
# Acima do que a casa tem no dia a dia, para o aviso não virar rotina.
DISCO_CHEIO, LIVRE_MINIMO, QUENTE = 90, 5, 85
MAX_ALERTAS = 15


@callback
def legivel(hass: HomeAssistant, entidade: str) -> bool:
    """Diz se a leitura pode ser escolhida; vale de novo a cada consulta."""
    if entidade.split(".", 1)[0] not in DOMINIOS:
        return False
    estado, item = hass.states.get(entidade), er.async_get(hass).async_get(entidade)
    if estado is None or (item and item.platform in _PLATAFORMAS_FORA):
        return False
    classe = estado.attributes.get("device_class")
    return classe not in _CLASSES_FORA and not _ENDERECO.search(f"{entidade} {estado.name}")


@callback
def candidatas(hass: HomeAssistant) -> list[str]:
    """Tudo o que a tela de escolha oferece."""
    return [e for e in hass.states.async_entity_ids(DOMINIOS) if legivel(hass, e)]


@callback
def tem_ambiente(hass: HomeAssistant, escolhidas: list[str]) -> bool:
    """Há medida da casa entre as escolhidas; só sensor de ambiente mede umidade do ar."""
    return any(
        hass.states.get(e).attributes.get("device_class") == "humidity"
        for e in escolhidas
        if legivel(hass, e)
    )


@callback
def nomeadas(hass: HomeAssistant, escolhidas: list[str]) -> Iterator[tuple[str, str, str]]:
    """Cada leitura liberada, com o aparelho e o cômodo dela e o nome."""
    entidades, aparelhos = er.async_get(hass), dr.async_get(hass)
    for entidade in escolhidas[:MAX_LEITURAS]:
        if not legivel(hass, entidade):
            continue
        estado, item = hass.states.get(entidade), entidades.async_get(entidade)
        aparelho = item and item.device_id and aparelhos.async_get(item.device_id)
        dono = texto(aparelho.name_by_user or aparelho.name, 60) if aparelho else ""
        # "Sensor de temperatura" só diz algo com o cômodo ao lado.
        area = (item.area_id or aparelho.area_id) if aparelho else None
        if comodo := ar.async_get(hass).async_get_area(area) if area else None:
            dono = f"{dono} ({texto(comodo.name, 40)})"
        if _ENDERECO.search(dono):
            continue
        # No painel, "Em uso" pode ser processador ou memória; o nome de origem não deixa dúvida.
        yield entidade, dono, texto((aparelho and item.original_name) or estado.name, 80)


@callback
def leituras(hass: HomeAssistant, escolhidas: list[str]) -> dict[str, dict[str, str]]:
    """As leituras de agora, reunidas por aparelho."""
    grupos: dict[str, dict[str, str]] = {}
    for entidade, dono, nome in nomeadas(hass, escolhidas):
        estado = hass.states.get(entidade)
        lido = valor(estado)
        if _ENDERECO.search(lido):
            continue
        grupo = grupos.setdefault(dono or "Outros", {})
        repetido = f"{nome} ({texto(estado.name, 60)}, {entidade.split('.', 1)[1][:60]})"
        grupo[repetido if nome in grupo else nome] = lido
    return grupos


@callback
def ambiente(hass: HomeAssistant, escolhidas: list[str]) -> dict[str, dict[str, str]]:
    """Temperatura e umidade dos sensores de ar, por aparelho e cômodo."""
    lidos: dict[str, dict[str, str]] = {}
    do_ar = set()
    for entidade, dono, nome in nomeadas(hass, escolhidas):
        estado = hass.states.get(entidade)
        classe = estado.attributes.get("device_class")
        if classe not in ("temperature", "humidity"):
            continue
        lidos.setdefault(dono or nome, {})[nome] = valor(estado)
        # Processador e placa de vídeo também têm temperatura, mas não umidade.
        if classe == "humidity":
            do_ar.add(dono or nome)
    return {dono: medidas for dono, medidas in lidos.items() if dono in do_ar}


@callback
def alertas(hass: HomeAssistant, escolhidas: list[str]) -> list[str]:
    """Só o que foge do normal, em frases curtas."""
    registro, avisos = er.async_get(hass), []
    for entidade, dono, nome in nomeadas(hass, escolhidas):
        estado, item = hass.states.get(entidade), registro.async_get(entidade)
        # O computador fica sem leitura toda vez que é desligado.
        if item and item.platform == "pc_windows" and estado.state == STATE_UNAVAILABLE:
            continue
        motivo = _motivo(estado, nome)
        if motivo and not _ENDERECO.search(motivo):
            avisos.append(f"{dono}: {nome}: {motivo}" if dono else f"{nome}: {motivo}")
    if len(avisos) > MAX_ALERTAS:
        return [*avisos[:MAX_ALERTAS], f"e mais {len(avisos) - MAX_ALERTAS}"]
    return avisos


def _motivo(estado: State, nome: str) -> str:
    """Por que esta leitura pede atenção; vazio se está normal."""
    lido, nome = valor(estado), nome.casefold()
    if estado.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return lido
    classe, unidade = (
        str(estado.attributes.get(a) or "") for a in ("device_class", "unit_of_measurement")
    )
    if estado.domain == "binary_sensor":
        return lido if _RUIM.get(classe) == estado.state else ""
    if classe == "enum":
        return "fora do ar" if estado.state in _FORA_DO_AR else ""
    if nome.endswith("saúde"):
        return "" if estado.state.casefold() == "boa" else lido
    try:
        numero = float(estado.state)
    except ValueError:
        return ""
    cheio = unidade == "%" and "disco" in nome and numero >= DISCO_CHEIO
    acabando = unidade in ("GB", "GiB") and "livre" in nome and numero < LIVRE_MINIMO
    quente = classe == "temperature" and unidade == "°C" and numero >= QUENTE
    return lido if cheio or acabando or quente else ""


def valor(estado: State) -> str:
    """O estado em palavras."""
    if estado.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return "sem leitura"
    classe = estado.attributes.get("device_class")
    if estado.domain == "binary_sensor":
        sim, nao = _LIGA_DESLIGA.get(str(classe), ("ligado", "desligado"))
        return sim if estado.state == "on" else nao
    if classe == "timestamp" and (quando := dt_util.parse_datetime(estado.state)):
        return _ha_quanto(quando.timestamp())
    unidade = texto(estado.attributes.get("unit_of_measurement"), 15)
    try:
        numero = f"{float(estado.state):.4g}" if len(estado.state) < 30 else ""
    except ValueError:
        numero = ""
    if numero and "e" not in numero and "n" not in numero:
        return f"{numero} {unidade}".strip()
    return f"{texto(estado.state, 60)} {unidade}".strip()


def _ha_quanto(quando: float) -> str:
    segundos = dt_util.utcnow().timestamp() - quando
    if segundos < 0:
        return dt_util.as_local(dt_util.utc_from_timestamp(quando)).strftime("%d/%m/%Y %H:%M")
    for tamanho, nome in ((86400, "dias"), (3600, "horas"), (60, "minutos")):
        if segundos >= 2 * tamanho:
            return f"há {int(segundos // tamanho)} {nome}"
    return "há pouco"
