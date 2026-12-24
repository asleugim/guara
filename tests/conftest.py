"""Ambiente comum: um Home Assistant de teste e o programa verdadeiro da TV box ligado a ele."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import threading

from homeassistant.const import EntityCategory
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.guara.const import (
    CONF_APARELHOS,
    CONF_CHAVE,
    CONF_INFO,
    CONF_PERMITIR,
    DOMAIN,
)

sys.path.insert(0, str(Path(__file__).parent.parent / "tvbox"))
import agente
import casa as caixa

SEGREDO = bytes(range(16))


@pytest.fixture(autouse=True)
def _integracao(enable_custom_integrations, socket_enabled):
    """Libera integrações próprias e a conexão com o próprio Home Assistant de teste."""


@pytest.fixture(autouse=True)
def _memoria_descartavel(tmp_path, monkeypatch):
    """A pasta do Home Assistant de teste é uma só para todos."""
    monkeypatch.setattr("custom_components.guara.memoria.ARQUIVO", str(tmp_path / "memoria.db"))


@pytest.fixture
def relogio_de_verdade() -> None:
    """Pedido por quem testa o próprio horário da noite."""


@pytest.fixture(autouse=True)
def _de_dia(request, monkeypatch):
    """Sem isto, o volume e as respostas mudariam conforme a hora em que os testes rodam."""
    if "relogio_de_verdade" not in request.fixturenames:
        monkeypatch.setattr("custom_components.guara.modos.e_noite", lambda agora: False)


@pytest.fixture
def expected_lingering_timers() -> bool:
    """O aiohttp reagenda o batimento ao receber a resposta do fechamento; ele expira sozinho."""
    return True


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    """As pastas da TV box, em um lugar descartável."""
    for nome in ("fila", "guarda", "run"):
        (tmp_path / nome).mkdir()
    (tmp_path / "modelos.json").write_text(json.dumps({"modelos": ["um", "dois"]}))
    (tmp_path / "eventos.jsonl").write_text('{"t": "espera", "v": "", "h": 1}\n')
    (tmp_path / "guarda" / "segredo").write_text(SEGREDO.hex())
    monkeypatch.setattr(caixa, "FILA", tmp_path / "fila")
    monkeypatch.setattr(caixa, "LISTA", tmp_path / "modelos.json")
    monkeypatch.setattr(caixa, "EVENTOS", tmp_path / "eventos.jsonl")
    monkeypatch.setattr(caixa, "GUARDA", tmp_path / "guarda")
    monkeypatch.setattr(caixa, "RUN", tmp_path / "run")
    monkeypatch.setattr(agente, "ESCOLHIDO", tmp_path / "modelo")
    monkeypatch.setattr(agente, "MODELO", "um")
    return tmp_path


@pytest.fixture
async def endereco(hass, hass_client_no_auth):
    """Onde o Home Assistant de teste atende."""
    for parte in ("http", "homeassistant", "conversation"):
        assert await async_setup_component(hass, parte, {})
    cliente = await hass_client_no_auth()
    return f"127.0.0.1:{cliente.server.port}"


@pytest.fixture
def central(endereco, pastas, monkeypatch):
    """O programa da TV box, ainda parado."""
    monkeypatch.setattr(caixa, "HA", endereco)
    return caixa.Central()


@pytest.fixture
def casa_de_teste(hass):
    """Aparelhos comuns e, junto, tudo o que o Guará nunca pode alcançar."""
    registro, aparelhos = er.async_get(hass), dr.async_get(hass)
    dona = MockConfigEntry(domain="hue")
    dona.add_to_hass(hass)
    camera = aparelhos.async_get_or_create(
        config_entry_id=dona.entry_id, identifiers={("hue", "camera")}
    )

    def cria(entidade, plataforma, estado="off", atributos=None, **extra):
        dominio, nome = entidade.split(".")
        registro.async_get_or_create(
            dominio, plataforma, nome, suggested_object_id=nome, config_entry=dona, **extra
        )
        hass.states.async_set(entidade, estado, atributos or {})

    luz = {"supported_color_modes": ["hs", "color_temp"], "brightness": 128}
    cria("light.varanda", "hue", "on", luz | {"friendly_name": "Varanda"})
    cria("light.luminaria", "hue", "off", {"supported_color_modes": ["onoff"]})
    cria(
        "media_player.tv",
        "samsungtv",
        "on",
        {
            "supported_features": 4 | 8 | 128 | 256,
            "volume_level": 0.2,
            "device_class": "tv",
            "friendly_name": "TV Quarto",
            "media_title": "TITULO SECRETO",
        },
    )
    cria("switch.tv_da_sala", "template", "off", {"friendly_name": "TV da sala"})
    cria("camera.porta", "hue", device_id=camera.id)
    cria("light.luz_da_camera", "hue", device_id=camera.id)
    cria("light.oculta", "hue", hidden_by=er.RegistryEntryHider.USER)
    cria("light.ajuste", "hue", entity_category=EntityCategory.CONFIG)
    cria("light.disfarce", "switch_as_x")
    cria("light.grupo", "group")
    cria("switch.servidor", "hue", "on")
    cria("switch.conteiner", "portainer", "on")
    cria("switch.mudo_do_pc", "pc_windows")
    cria("siren.camera", "hue")
    cria("lock.porta", "hue")
    cria("script.apaga_tudo", "script")
    hass.states.async_set("weather.casa", "partlycloudy", {"temperature": 24.4})


LIBERADOS = ["light.varanda", "light.luminaria", "media_player.tv", "switch.tv_da_sala"]
PROIBIDOS = [
    "light.luz_da_camera",
    "light.oculta",
    "light.ajuste",
    "light.disfarce",
    "light.grupo",
    "switch.servidor",
    "switch.conteiner",
    "switch.mudo_do_pc",
    "camera.porta",
    "siren.camera",
    "lock.porta",
    "script.apaga_tudo",
    "light.nao_existe",
]


@pytest.fixture
async def entrada(hass, endereco, casa_de_teste):
    """Guará já pareado; a escolha guardada inclui, de propósito, os proibidos."""
    info = {"guara": caixa.identidade(), "placa": "", "versao": "", "modelos": []}
    item = MockConfigEntry(
        domain=DOMAIN,
        title="Guará",
        unique_id=info["guara"],
        data={CONF_CHAVE: caixa.chave_de(SEGREDO).hex(), CONF_INFO: info},
        options={CONF_APARELHOS: LIBERADOS + PROIBIDOS, CONF_PERMITIR: True},
    )
    item.add_to_hass(hass)
    assert await hass.config_entries.async_setup(item.entry_id)
    await hass.async_block_till_done()
    return item


async def liga(hass, central):
    """Põe a TV box para conversar em outra linha de execução; devolve o que a encerra."""
    fim = {}

    def roda():
        try:
            central.conecta()
        except BaseException as erro:
            fim["erro"] = erro

    linha = threading.Thread(target=roda, daemon=True)
    linha.start()
    return linha, fim


@pytest.fixture
async def tv(hass, entrada, central):
    """TV box conectada, com a primeira leitura entregue."""
    linha, fim = await liga(hass, central)
    await ate(hass, lambda: central.lig or fim)
    assert not fim, fim
    central.lig.manda(central.estado())
    await ate(hass, lambda: entrada.runtime_data.conectado)
    yield central
    if central.lig:
        central.lig.ws.solta()
    await ate(hass, lambda: not linha.is_alive())
    await ate(hass, lambda: not entrada.runtime_data.conectado)


async def ate(hass, condicao) -> None:
    """Espera a condição valer; o limite do pytest encerra se ela não vier."""
    while not condicao():
        await asyncio.sleep(0.01)
    await hass.async_block_till_done()
