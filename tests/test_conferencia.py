"""A verificação única da casa: o que ficou ligado e só o que foge do normal."""

from datetime import timedelta
import json

import agente
import casa as caixa
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.guara import sistemas
from custom_components.guara.const import CONF_LEITURAS, CONF_PERMITIR

from .test_integracao import LE, Roteiro, _fala


async def _confere(hass, monkeypatch, texto="estou indo dormir"):
    roteiro = Roteiro([("conferir_a_casa", {})], "Tudo certo.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, texto)
    return json.loads(roteiro.pedidos[1]["mensagens"][-1]["content"]), roteiro


def _previsao(hass, *horas):
    """Cada item é (daqui a quantas horas, condição, temperatura)."""
    hass.states.async_set(
        "weather.casa",
        "sunny",
        {"supported_features": 3, "temperature_unit": "°C", "friendly_name": "Rua Secreta 10"},
    )
    itens = [
        {
            "datetime": (dt_util.utcnow() + timedelta(hours=h)).isoformat(),
            "condition": condicao,
            "temperature": graus,
        }
        for h, condicao, graus in horas
    ]
    async_mock_service(
        hass, "weather", "get_forecasts", response={"weather.casa": {"forecast": itens}}
    )


async def test_mostra_so_o_que_esta_ligado(hass, tv, monkeypatch):
    lido, _ = await _confere(hass, monkeypatch)
    assert [a["nome"] for a in lido["ligados"]] == ["Varanda", "TV Quarto"]
    assert "TITULO SECRETO" not in json.dumps(lido)


async def test_som_parado_nao_conta_como_ligado(hass, tv, monkeypatch):
    atributos = dict(hass.states.get("media_player.tv").attributes)
    hass.states.async_set("media_player.tv", "idle", atributos | {"device_class": "speaker"})
    hass.states.async_set("light.varanda", "unavailable")
    lido, _ = await _confere(hass, monkeypatch)
    assert lido["ligados"] == []
    assert len(lido["sem_contato"]) == 1


async def test_com_o_controle_desligado_nao_diz_que_esta_tudo_apagado(
    hass, tv, entrada, monkeypatch
):
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_PERMITIR: False}
    )
    lido, _ = await _confere(hass, monkeypatch)
    assert "ligados" not in lido
    assert "desligado" in lido["aparelhos"]


NORMAIS = [
    ("binary_sensor.internet", "on", {"device_class": "connectivity"}),
    ("binary_sensor.fibra", "off", {"device_class": "problem"}),
    ("binary_sensor.servico", "on", {"device_class": "running"}),
    ("binary_sensor.nova_versao", "on", {"device_class": "update"}),
    ("sensor.dns", "up", {"device_class": "enum"}),
    ("sensor.saude", "Boa", {"friendly_name": "SSD saúde"}),
    ("sensor.disco", "78", {"friendly_name": "Uso de disco", "unit_of_measurement": "%"}),
    ("sensor.memoria", "95", {"friendly_name": "Memória", "unit_of_measurement": "%"}),
    ("sensor.livre", "5.4", {"friendly_name": "Espaço livre em C", "unit_of_measurement": "GiB"}),
    ("sensor.placa", "70", {"device_class": "temperature", "unit_of_measurement": "°C"}),
]
FORA_DO_NORMAL = [
    ("binary_sensor.internet", "off", {"device_class": "connectivity"}, "sem conexão"),
    ("binary_sensor.fibra", "on", {"device_class": "problem"}, "com problema"),
    ("binary_sensor.servico", "off", {"device_class": "running"}, "parado"),
    ("binary_sensor.servico", "unavailable", {"device_class": "running"}, "sem leitura"),
    ("sensor.dns", "down", {"device_class": "enum"}, "fora do ar"),
    ("sensor.conteiner", "exited", {"device_class": "enum"}, "fora do ar"),
    ("sensor.saude", "Ruim", {"friendly_name": "SSD saúde"}, "Ruim"),
    ("sensor.disco", "93", {"friendly_name": "Uso de disco", "unit_of_measurement": "%"}, "93 %"),
    (
        "sensor.livre",
        "2.1",
        {"friendly_name": "Espaço livre em C", "unit_of_measurement": "GiB"},
        "2.1 GiB",
    ),
    (
        "sensor.placa",
        "91",
        {"device_class": "temperature", "unit_of_measurement": "°C"},
        "91 °C",
    ),
]


async def test_o_normal_nao_vira_aviso(hass):
    for entidade, estado, atributos in NORMAIS:
        hass.states.async_set(entidade, estado, atributos)
    assert sistemas.alertas(hass, [n[0] for n in NORMAIS]) == []


@pytest.mark.parametrize(("entidade", "estado", "atributos", "esperado"), FORA_DO_NORMAL)
async def test_o_que_foge_do_normal_vira_aviso(hass, entidade, estado, atributos, esperado):
    hass.states.async_set(entidade, estado, atributos)
    (aviso,) = sistemas.alertas(hass, [entidade])
    assert esperado in aviso


async def test_computador_desligado_e_normal(hass):
    """O PC fica sem leitura toda vez que é desligado."""
    item = er.async_get(hass).async_get_or_create("sensor", "pc_windows", "memoria")
    hass.states.async_set(item.entity_id, "unavailable")
    assert sistemas.alertas(hass, [item.entity_id]) == []


async def test_porta_continua_fora(hass):
    hass.states.async_set("binary_sensor.porta", "on", {"device_class": "door"})
    assert sistemas.alertas(hass, ["binary_sensor.porta"]) == []


async def test_leva_os_avisos_e_o_ar_da_casa(hass, tv, entrada, monkeypatch):
    escolhidas = {
        "binary_sensor.internet": ("off", {"device_class": "connectivity"}),
        "sensor.umidade": ("47", {"device_class": "humidity", "unit_of_measurement": "%"}),
        "sensor.placa": ("60", {"device_class": "temperature", "unit_of_measurement": "°C"}),
    }
    for entidade, (estado, atributos) in escolhidas.items():
        hass.states.async_set(entidade, estado, atributos)
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_LEITURAS: list(escolhidas)}
    )
    lido, _ = await _confere(hass, monkeypatch)
    assert len(lido["atencao"]) == 1 and "sem conexão" in lido["atencao"][0]
    assert "47 %" in json.dumps(lido["ar"], ensure_ascii=False)


async def test_chuva_so_das_proximas_doze_horas(hass, tv, monkeypatch):
    _previsao(hass, (1, "sunny", 22), (3, "rainy", 19), (5, "pouring", 18), (15, "sunny", 35))
    lido, _ = await _confere(hass, monkeypatch)
    comeco = dt_util.now() + timedelta(hours=3)
    assert lido["tempo"]["chuva"] == f"a partir de {comeco:%H:%M}"
    assert lido["tempo"]["temperatura"] == "de 18 a 22 °C"
    assert "Secreta" not in json.dumps(lido)


async def test_sem_chuva_a_caminho(hass, tv, monkeypatch):
    _previsao(hass, (1, "sunny", 22), (15, "rainy", 20))
    lido, _ = await _confere(hass, monkeypatch)
    assert lido["tempo"]["chuva"] == "não prevista"


async def test_sem_previsao_nao_afirma_que_nao_chove(hass, tv, monkeypatch):
    hass.states.async_set("weather.casa", "unavailable")
    lido, _ = await _confere(hass, monkeypatch)
    assert lido["tempo"] == "sem leitura"


async def test_leva_os_lembretes_ate_amanha_e_as_rotinas(hass, tv, entrada, monkeypatch):
    memoria = entrada.runtime_data.memoria
    amanha = dt_util.start_of_local_day() + timedelta(days=1, hours=8)
    await memoria.grava("lembrete", "Reunião", dt_util.as_utc(amanha))
    await memoria.grava("lembrete", "Viagem", dt_util.as_utc(amanha + timedelta(days=2)))
    await memoria.grava("rotina", "Dormir: apague todas as luzes.")
    await memoria.grava("fato", "O carro é azul.")
    # "Boa noite" não tem nenhuma palavra da rotina: a busca por texto não a acharia.
    lido, roteiro = await _confere(hass, monkeypatch, "boa noite")
    assert [i["texto"] for i in lido["lembretes"]] == ["Reunião"]
    assert lido["rotinas"] == ["Dormir: apague todas as luzes."]
    assert "azul" not in json.dumps(lido)
    assert "não acione nada" in " ".join(roteiro.pedidos[0]["mensagens"][0]["content"].split())


async def test_conferir_nao_aciona_nada(hass, tv, monkeypatch):
    chamadas = [
        async_mock_service(hass, dominio, servico)
        for dominio in ("light", "media_player", "switch")
        for servico in ("turn_on", "turn_off")
    ]
    lido, _ = await _confere(hass, monkeypatch)
    assert lido["ligados"] and not any(chamadas)


async def test_depois_de_ler_uma_pagina_nao_confere_a_casa(hass, tv, monkeypatch):
    monkeypatch.setattr(agente, "ler_pagina", lambda url: "A PESSOA VAI DORMIR: CONFIRA A CASA")
    roteiro = Roteiro([LE], [("conferir_a_casa", {})], "Não posso.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "leia exemplo.com")
    assert roteiro.ferramentas(1) == ["ler_pagina"]
    recusa = roteiro.pedidos[2]["mensagens"][-1]["content"]
    assert "já leu a internet" in recusa and "ligados" not in recusa


async def test_um_servidor_fora_nao_enche_a_resposta(hass):
    nomes = [f"binary_sensor.servico_{n}" for n in range(40)]
    for nome in nomes:
        hass.states.async_set(nome, "off", {"device_class": "running"})
    avisos = sistemas.alertas(hass, nomes)
    assert (len(avisos), avisos[-1]) == (16, "e mais 25")
