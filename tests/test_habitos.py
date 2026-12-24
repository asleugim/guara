"""Hábitos tirados do histórico, e o que nunca pode virar sugestão."""

from datetime import datetime, timedelta
import json
from unittest.mock import AsyncMock

import casa as caixa
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.guara import habitos

from .test_integracao import Roteiro, _fala, _id

HOJE = datetime(2026, 12, 24, 12, 0)
LUZ = "light.varanda"


def _dias(hora, quantos=9, varia=(0, 7, -9, 12, 3, -4, 8, -11, 5), liga="18:20"):
    """Uma noite por dia: acende sempre em horas bem diferentes e apaga perto de `hora`."""
    trocas = []
    h, m = map(int, hora.split(":"))
    for n in range(1, quantos + 1):
        dia = (HOJE - timedelta(days=n)).replace(hour=0, minute=0)
        fim = dia + timedelta(days=h < 5, hours=h, minutes=m + varia[n % len(varia)])
        acende = dia + timedelta(hours=7 + (n * 5) % 13)
        trocas += [(acende, True), (fim, False)]
    return sorted(trocas)


def test_acha_a_hora_de_apagar():
    (achado,) = habitos.acha(_dias("23:10"), HOJE)
    assert (achado.ligar, achado.vezes, achado.dias) == (False, 9, 9)
    assert achado.hora in ("23:10", "23:15")


def test_depois_da_meia_noite_conta_como_a_noite_anterior():
    (achado,) = habitos.acha(_dias("00:05"), HOJE)
    assert achado.hora in ("00:05", "00:10")


def test_horario_exato_ja_e_uma_automacao():
    """Quem já programou a lâmpada no aplicativo dela não precisa da sugestão."""
    assert habitos.acha(_dias("23:00", varia=(0,)), HOJE) == []


def test_pouco_ou_espalhado_nao_e_habito():
    assert habitos.acha(_dias("23:10", quantos=4), HOJE) == []
    assert habitos.acha(_dias("20:00", varia=(0, 90, -120, 200, -60, 150)), HOJE) == []
    assert habitos.acha([], HOJE) == []


def test_so_a_ultima_vez_que_apagou_no_dia_conta():
    """Quem acende e apaga o dia inteiro não tem hábito de apagar às dez da manhã."""
    trocas = _dias("23:10")
    for n in range(1, 10):
        cedo = (HOJE - timedelta(days=n)).replace(hour=6, minute=n)
        trocas += [(cedo, True), (cedo + timedelta(minutes=2), False)]
    achados = habitos.acha(sorted(trocas), HOJE)
    assert [a.hora[:2] for a in achados if not a.ligar] == ["23"]
    assert not any(a.ligar for a in achados)


def test_hoje_ainda_nao_acabou():
    trocas = [*_dias("23:10", quantos=4), (HOJE - timedelta(hours=1), False)]
    assert habitos.acha(trocas, HOJE) == []


@pytest.fixture
def _um_habito(entrada, monkeypatch):
    lido = {LUZ: _dias("23:10"), "media_player.tv": _dias("23:40"), "camera.porta": _dias("22:00")}
    pedidos = []

    async def historico(hass, entidades):
        pedidos.append(entidades)
        return {e: t for e, t in lido.items() if e in entidades}

    monkeypatch.setattr(habitos, "historico", historico)
    monkeypatch.setattr(habitos.dt_util, "now", lambda: dt_util.as_local(HOJE))
    return pedidos


async def test_sugere_sem_criar_nada(hass, tv, entrada, _um_habito, monkeypatch):
    guara = entrada.runtime_data
    chamadas = AsyncMock()
    monkeypatch.setattr(guara, "aciona", chamadas)
    await guara.habitos.procura()
    assert "camera.porta" not in _um_habito[0]
    sugestao = hass.states.get(_id(hass, "sensor", "situacao")).attributes["sugestao"]
    assert sugestao["texto"].startswith("Você costuma")
    automacao = sugestao["automacao"]
    assert automacao["triggers"][0]["trigger"] == "time"
    assert automacao["actions"][0]["target"]["entity_id"] in (LUZ, "media_player.tv")
    assert not hass.states.async_entity_ids("automation") and not chamadas.called


async def test_o_home_assistant_aceita_a_automacao(hass, tv, entrada, _um_habito, freezer):
    """O texto sugerido precisa valer como automação de verdade, e agir no horário."""
    await entrada.runtime_data.habitos.procura()
    automacao = next(s.automacao for s in entrada.runtime_data.habitos.lista if LUZ in s.chave)
    apaga = async_mock_service(hass, "light", "turn_off")
    assert await async_setup_component(hass, "automation", {"automation": [automacao]})
    await hass.async_block_till_done()
    (criada,) = hass.states.async_all("automation")
    assert criada.state == "on"
    hora, minuto = map(int, automacao["triggers"][0]["at"].split(":")[:2])
    proximo = dt_util.now().replace(hour=hora, minute=minuto, second=1) + timedelta(days=1)
    freezer.move_to(proximo)
    async_fire_time_changed(hass, proximo)
    await hass.async_block_till_done()
    assert apaga[0].data["entity_id"] == [LUZ]


async def test_recusada_nao_volta(hass, tv, entrada, _um_habito):
    guara = entrada.runtime_data
    await guara.habitos.procura()
    primeira = guara.habitos.lista[0].chave
    await hass.services.async_call("guara", "responder_sugestao", {"chave": primeira}, True)
    assert primeira not in {s.chave for s in guara.habitos.lista}
    await guara.habitos.procura()
    assert primeira not in {s.chave for s in guara.habitos.lista}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("guara", "responder_sugestao", {"chave": "inventada"}, True)


async def test_conta_os_habitos_na_conversa(hass, tv, entrada, _um_habito, monkeypatch):
    roteiro = Roteiro([("ver_habitos", {})], "Você apaga a varanda às 23h.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "que automações você sugere?")
    lido = json.loads(roteiro.pedidos[1]["mensagens"][-1]["content"])
    assert "Varanda" in json.dumps(lido, ensure_ascii=False)
    assert "light." not in json.dumps(lido) and "card" in lido["observacao"]
