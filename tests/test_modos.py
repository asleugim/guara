"""Os modos automáticos: de noite fala baixo e pouco; com a TV reproduzindo, não interrompe."""

from datetime import datetime, timedelta

import casa as caixa
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.guara import modos
from custom_components.guara.const import (
    CONF_APARELHOS,
    CONF_AVISAR,
    CONF_CAIXA,
    CONF_FALAR,
    CONF_MODOS,
    CONF_TV,
    CONF_VOLUME,
)
from custom_components.guara.openbot import Pedido

from .test_integracao import Roteiro, _estado, _fala, _id
from .test_integracao import sala as sala  # noqa: PLC0414

TV = "media_player.tv_sala"


def _muda(hass, entrada, **opcoes):
    hass.config_entries.async_update_entry(entrada, options={**entrada.options, **opcoes})


def _modo(hass):
    return hass.states.get(_id(hass, "sensor", "situacao")).attributes["modo"]


def _sino(hass):
    return [n["message"] for n in hass.data["persistent_notification"].values()]


async def _passa(hass, freezer, segundos):
    freezer.tick(segundos)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
def noite(monkeypatch):
    monkeypatch.setattr(modos, "e_noite", lambda agora: True)


@pytest.fixture
async def cinema(hass, entrada):
    """A TV da sala reproduzindo, escolhida nas opções."""
    hass.states.async_set(TV, "playing")
    _muda(hass, entrada, **{CONF_TV: TV, CONF_AVISAR: "notify.celular"})
    await hass.async_block_till_done()


@pytest.fixture
def falas(entrada, monkeypatch):
    ditas = []
    monkeypatch.setattr(
        entrada.runtime_data, "fala", lambda texto, lembrete=False: ditas.append(texto)
    )
    return ditas


@pytest.mark.parametrize(
    ("hora", "esperado"), [((21, 59), 0), ((22, 0), 1), ((3, 0), 1), ((6, 59), 1), ((7, 0), 0)]
)
def test_horario_da_noite(relogio_de_verdade, hora, esperado):
    assert modos.e_noite(datetime(2026, 12, 24, *hora)) is bool(esperado)


@pytest.mark.parametrize(("escolhido", "dito"), [(35, 15), (10, 10)])
async def test_de_noite_fala_baixo(  # noqa: PLR0917
    hass, tv, entrada, sala, noite, monkeypatch, escolhido, dito
):
    ditos = async_mock_service(hass, "media_player", "play_media")
    _muda(hass, entrada, **{CONF_CAIXA: sala, CONF_FALAR: True, CONF_VOLUME: escolhido})
    monkeypatch.setattr(caixa, "pensa", Roteiro("Oi."))
    await _fala(hass, "oi")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ditos[0].data["extra"]["announce_volume"] == dito


async def test_de_noite_pede_resposta_curta(hass, tv, monkeypatch):
    roteiro = Roteiro("Oi.", "Oi.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "oi")
    monkeypatch.setattr(modos, "e_noite", lambda agora: True)
    await _fala(hass, "oi")
    de_dia, de_noite = (p["mensagens"][0]["content"] for p in roteiro.pedidos)
    assert modos.DE_NOITE in de_noite and modos.DE_NOITE not in de_dia


async def test_lembrete_de_noite_ainda_e_falado(hass, entrada, noite, falas, freezer):
    quando = dt_util.utcnow() + timedelta(seconds=30)
    await entrada.runtime_data.memoria.grava("lembrete", "Tomar o remédio", quando)
    await _passa(hass, freezer, 31)
    assert falas == ["Lembrete: Tomar o remédio"]


async def test_lembrete_espera_o_filme_acabar(hass, entrada, cinema, falas, freezer):
    async_mock_service(hass, "notify", "send_message")
    quando = dt_util.utcnow() + timedelta(seconds=30)
    await entrada.runtime_data.memoria.grava("lembrete", "Tirar o lixo", quando)
    await _passa(hass, freezer, 31)
    assert falas == [] and _sino(hass) == ["Lembrete: Tirar o lixo"]
    # Uma TV pode sair de "reproduzindo" por alguns segundos no meio do vídeo.
    hass.states.async_set(TV, "on")
    await _passa(hass, freezer, 60)
    hass.states.async_set(TV, "playing")
    await _passa(hass, freezer, 300)
    assert falas == [] and _modo(hass) == "cinema"
    hass.states.async_set(TV, "off")
    await _passa(hass, freezer, 121)
    assert falas == ["Enquanto a TV estava ligada: Tirar o lixo."]
    assert _modo(hass) == "normal"
    hass.states.async_set(TV, "playing")
    await hass.async_block_till_done()
    hass.states.async_set(TV, "off")
    await _passa(hass, freezer, 121)
    assert len(falas) == 1


async def test_quem_pergunta_no_cinema_ouve_a_resposta(hass, tv, cinema, falas, monkeypatch):
    monkeypatch.setattr(caixa, "pensa", Roteiro("Oi."))
    await _fala(hass, "oi")
    assert [f.strip() for f in falas] == ["Oi."]


@pytest.mark.parametrize("modo", ["noite", "cinema"])
async def test_fim_de_pedido_vai_so_para_o_sino(hass, entrada, falas, request, modo):
    if modo == "noite":
        request.getfixturevalue("noite")
        _muda(hass, entrada, **{CONF_AVISAR: "notify.celular"})
    else:
        hass.states.async_set(TV, "playing")
        _muda(hass, entrada, **{CONF_TV: TV, CONF_AVISAR: "notify.celular"})
    await hass.async_block_till_done()
    celular = async_mock_service(hass, "notify", "send_message")
    fins = async_capture_events(hass, "state_changed")
    agora = dt_util.utcnow().isoformat()
    guara = entrada.runtime_data
    guara._openbot_avisa(Pedido("compare cafeteiras", "r1", agora, "pronta", "A terceira."))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert falas == [] and not celular
    (aviso,) = _sino(hass)
    assert "compare cafeteiras" in aviso and "A terceira." in aviso
    assert any(e.data["entity_id"] == _id(hass, "event", "fim") for e in fins)
    guara._openbot_avisa(Pedido("outra", "r2", agora, "esperando_voce", ""))
    assert falas == [] and any("decisão sua" in m for m in _sino(hass))


async def test_interruptor_desliga_os_modos_e_solta_o_que_esperava(  # noqa: PLR0917
    hass, entrada, cinema, falas, freezer, monkeypatch
):
    async_mock_service(hass, "notify", "send_message")
    botao = _id(hass, "switch", "modos")
    assert _estado(hass, "switch", "modos") == "on" and _modo(hass) == "cinema"
    quando = dt_util.utcnow() + timedelta(seconds=30)
    await entrada.runtime_data.memoria.grava("lembrete", "Tirar o lixo", quando)
    await _passa(hass, freezer, 31)
    await hass.services.async_call("switch", "turn_off", {"entity_id": botao}, True)
    await hass.async_block_till_done()
    assert falas == ["Enquanto a TV estava ligada: Tirar o lixo."] and _modo(hass) == "normal"
    monkeypatch.setattr(modos, "e_noite", lambda agora: True)
    assert not entrada.runtime_data.modos.noturno
    # Mudar os aparelhos na tela não religa os modos nem perde a escolha.
    fluxo = await hass.config_entries.options.async_init(entrada.entry_id)
    await hass.config_entries.options.async_configure(
        fluxo["flow_id"], {CONF_APARELHOS: [], CONF_TV: TV}
    )
    assert entrada.options[CONF_MODOS] is False and entrada.options[CONF_TV] == TV


async def test_o_modo_muda_na_virada_da_hora(hass, entrada, relogio_de_verdade, freezer):
    virada = dt_util.now().replace(hour=22, minute=0, second=0, microsecond=0) + timedelta(days=1)
    freezer.move_to(virada - timedelta(minutes=1))
    entrada.runtime_data.vigia()
    assert _modo(hass) == "normal"
    freezer.move_to(virada + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _modo(hass) == "noturno"
