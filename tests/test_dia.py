"""O que aconteceu em um dia, tirado do histórico que o Home Assistant já guarda."""

from datetime import timedelta
import json
import logging

import casa as caixa
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.guara.const import CONF_LEITURAS, CONF_PERMITIR

from .test_integracao import Roteiro, _fala

# O pacote de testes liga o registro de cada comando SQL.
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


@pytest.fixture(autouse=True)
def _integracao(recorder_mock, enable_custom_integrations, socket_enabled):
    """O histórico precisa existir antes do Home Assistant de teste."""


async def _pergunta(hass, monkeypatch, dia):
    roteiro = Roteiro([("ver_o_dia", {"dia": dia})], "Pronto.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "o que aconteceu?")
    return json.loads(roteiro.pedidos[1]["mensagens"][-1]["content"])


async def test_conta_as_mudancas_do_que_esta_liberado(hass, tv, entrada, monkeypatch):
    rede = {"friendly_name": "Internet", "device_class": "connectivity"}
    ar = {"friendly_name": "Ar", "device_class": "temperature", "unit_of_measurement": "°C"}
    hass.states.async_set("binary_sensor.internet", "on", rede)
    hass.states.async_set("sensor.ar", "21", ar)
    hass.states.async_set("binary_sensor.porta", "on", {"device_class": "door"})
    hass.config_entries.async_update_entry(
        entrada,
        options={
            **entrada.options,
            CONF_LEITURAS: ["binary_sensor.internet", "sensor.ar", "binary_sensor.porta"],
        },
    )
    luz = dict(hass.states.get("light.varanda").attributes)
    for estado in ("off", "on"):
        await async_wait_recording_done(hass)
        hass.states.async_set("light.varanda", estado, luz)
        hass.states.async_set("binary_sensor.internet", estado, rede)
        hass.states.async_set("sensor.ar", "28" if estado == "on" else "24", ar)
        hass.states.async_set("camera.porta", estado)
        hass.states.async_set("binary_sensor.porta", estado, {"device_class": "door"})
    await async_wait_recording_done(hass)
    lido = await _pergunta(hass, monkeypatch, dt_util.now().strftime("%Y-%m-%d"))
    mudancas = lido["mudancas"]
    assert [m.split(" ", 1)[1] for m in mudancas["Varanda"]][-2:] == ["desligado", "ligado"]
    assert [m.split(" ", 1)[1] for m in mudancas["Internet"]][-2:] == ["sem conexão", "conectado"]
    assert mudancas["Ar"] == ["de 21 a 28 °C"]
    assert "porta" not in json.dumps(lido).lower()


async def test_dia_sem_historico_futuro_ou_errado(hass, tv, monkeypatch):
    antigo = (dt_util.now() - timedelta(days=400)).strftime("%Y-%m-%d")
    assert "histórico" in json.dumps(await _pergunta(hass, monkeypatch, antigo), ensure_ascii=False)
    for dia in ((dt_util.now() + timedelta(days=2)).strftime("%Y-%m-%d"), "ontem"):
        assert "error" in await _pergunta(hass, monkeypatch, dia)


async def test_muitas_mudancas_sao_resumidas(hass, tv, monkeypatch):
    luz = dict(hass.states.get("light.varanda").attributes)
    for n in range(40):
        hass.states.async_set("light.varanda", "on" if n % 2 else "off", luz)
    await async_wait_recording_done(hass)
    lido = await _pergunta(hass, monkeypatch, dt_util.now().strftime("%Y-%m-%d"))
    assert len(lido["mudancas"]["Varanda"]) <= 9
    assert "mais" in lido["mudancas"]["Varanda"][-1]


async def test_sem_nada_liberado_responde_sem_erro(hass, tv, entrada, monkeypatch):
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_PERMITIR: False, CONF_LEITURAS: []}
    )
    lido = await _pergunta(hass, monkeypatch, dt_util.now().strftime("%Y-%m-%d"))
    assert "error" not in lido and "observacao" in lido


async def test_leitura_perdida_nao_vira_queda(hass, tv, entrada, monkeypatch):
    """Um modem sem leitura não pode virar queda da internet no resumo."""
    rede = {"friendly_name": "Internet", "device_class": "connectivity"}
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_LEITURAS: ["binary_sensor.internet"]}
    )
    for estado in ("on", "unavailable", None, "unknown", "on", "off"):
        if estado:
            hass.states.async_set("binary_sensor.internet", estado, rede)
        else:
            hass.states.async_remove("binary_sensor.internet")
        await async_wait_recording_done(hass)
    lido = await _pergunta(hass, monkeypatch, dt_util.now().strftime("%Y-%m-%d"))
    assert [m.split(" ", 1)[1] for m in lido["mudancas"]["Internet"]] == ["sem conexão"]


async def test_a_medida_diz_de_que_comodo_e(hass, tv, entrada, monkeypatch):
    """A temperatura da varanda não pode ser contada como a de dentro."""
    aparelho = dr.async_get(hass).async_get_or_create(
        config_entry_id=entrada.entry_id, identifiers={("teste", "ar")}, name="Sensor do ar"
    )
    item = er.async_get(hass).async_get_or_create(
        "sensor", "teste", "ar", device_id=aparelho.id, original_name="Temperatura"
    )
    er.async_get(hass).async_update_entity(
        item.entity_id, area_id=ar.async_get(hass).async_get_or_create("Varanda").id
    )
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_LEITURAS: [item.entity_id]}
    )
    for valor in ("21", "28"):
        hass.states.async_set(
            item.entity_id,
            valor,
            {"device_class": "temperature", "unit_of_measurement": "°C", "friendly_name": "Ar"},
        )
        await async_wait_recording_done(hass)
    lido = await _pergunta(hass, monkeypatch, dt_util.now().strftime("%Y-%m-%d"))
    assert lido["mudancas"]["Sensor do ar (Varanda): Temperatura"] == ["de 21 a 28 °C"]
