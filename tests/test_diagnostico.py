"""O Guará percebe os próprios problemas, inclusive quando a TV box não está para contar."""

import json

import casa as caixa
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.guara import diagnostico
from custom_components.guara.const import CONF_FALAR, CONF_TV
from custom_components.guara.leitura import Estado

from .test_integracao import Roteiro, _fala, _id


async def _passa(hass, freezer, minutos):
    for _ in range(minutos):
        freezer.tick(60)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _sensor(hass):
    return hass.states.get(_id(hass, "binary_sensor", "problema"))


def _chaves(guara):
    return {p.chave for p in guara.diagnostico.problemas}


def _caixa(guara, **muda):
    base = {"situacao": "aguardando", "temperatura": 60, "rede": "cabo", "disco": 20}
    guara._recebe({"t": "estado", **base, **muda})


async def _agora(guara):
    return {p.chave for p in await guara.diagnostico.confere()}


async def test_tudo_certo_nao_acusa_nada(hass, tv, entrada):
    guara = entrada.runtime_data
    _caixa(guara)
    assert await _agora(guara) == set()
    assert _sensor(hass).state == "off"


@pytest.mark.parametrize(
    ("leitura", "chave"),
    [
        ({"rede": "wifi"}, "rede"),
        ({"temperatura": 90}, "calor"),
        ({"disco": 95}, "disco"),
        ({"parados": ["agente"]}, "servico"),
        ({"situacao": "sem_chave"}, "chave"),
    ],
)
async def test_problemas_da_tv_box(hass, tv, entrada, leitura, chave):
    guara = entrada.runtime_data
    _caixa(guara, **leitura)
    assert await _agora(guara) == {chave}


async def test_sem_contato_avisa_no_sino_so_depois_de_cinco_minutos(
    hass, entrada, freezer, monkeypatch
):
    """A TV box fora do ar não consegue avisar: quem avisa é o Home Assistant."""
    falas, sino = [], []
    guara = entrada.runtime_data
    monkeypatch.setattr(guara, "fala", falas.append)
    monkeypatch.setattr(guara, "no_sino", lambda texto, chave: sino.append((chave, texto)))
    await _passa(hass, freezer, 3)
    assert not sino and _sensor(hass).state == "off"
    await _passa(hass, freezer, 4)
    assert [c for c, _ in sino] == ["guara_diagnostico"]
    assert "sem contato" in sino[0][1]
    ligado = _sensor(hass)
    assert ligado.state == "on" and "sem contato" in ligado.attributes["problemas"][0]
    # O mesmo problema não avisa de novo, e nunca em voz.
    await _passa(hass, freezer, 5)
    assert len(sino) == 1 and not falas


async def test_problema_resolvido_limpa_o_aviso(hass, entrada, freezer, monkeypatch):
    guara = entrada.runtime_data
    tirados = []
    monkeypatch.setattr(
        diagnostico.persistent_notification, "async_dismiss", lambda h, c: tirados.append(c)
    )
    # Sem a TV box de teste, que perderia o contato com o relógio pulando de minuto em minuto.
    monkeypatch.setattr(type(guara), "conectado", True)
    _caixa(guara, rede="wifi")
    await _passa(hass, freezer, 7)
    assert _chaves(guara) == {"rede"}
    _caixa(guara)
    await _passa(hass, freezer, 1)
    assert _chaves(guara) == set() and tirados == ["guara_diagnostico"]


async def test_modelo_lento_ou_sem_resposta(hass, tv, entrada, freezer):
    guara = entrada.runtime_data
    _caixa(guara)
    for segundos in (30, 25, 28):
        guara.diagnostico.respondeu(segundos)
    assert await _agora(guara) == {"lento"}
    for _ in range(3):
        guara.diagnostico.respondeu(None)
    assert await _agora(guara) == {"modelo"}
    freezer.tick(2 * 3600)
    assert "modelo" not in await _agora(guara)


async def test_uma_resposta_lenta_nao_e_problema(hass, tv, entrada):
    guara = entrada.runtime_data
    _caixa(guara)
    for segundos in (3, 60, 4, 5):
        guara.diagnostico.respondeu(segundos)
    assert await _agora(guara) == set()


async def test_a_conversa_mede_o_modelo(hass, tv, entrada, monkeypatch):
    monkeypatch.setattr(caixa, "pensa", Roteiro("Oi."))
    await _fala(hass, "oi")
    ((_, segundos),) = entrada.runtime_data.diagnostico.respostas
    assert 0 <= segundos < 10

    def falha(*_):
        raise caixa.NaoDeu("o serviço de IA respondeu 500")

    monkeypatch.setattr(caixa, "pensa", falha)
    await _fala(hass, "oi")
    assert entrada.runtime_data.diagnostico.respostas[-1][1] is None


async def test_voz_e_tv_escolhidas_que_sumiram(hass, tv, entrada):
    guara = entrada.runtime_data
    _caixa(guara)
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_FALAR: True, CONF_TV: "media_player.sumiu"}
    )
    assert await _agora(guara) == {"voz", "cinema"}


async def test_memoria_que_nao_abriu(hass, tv, entrada):
    guara = entrada.runtime_data
    _caixa(guara)
    await guara.memoria.fecha()
    assert "memoria" in await _agora(guara)


async def test_responde_como_ele_mesmo_esta(hass, tv, entrada, monkeypatch):
    _caixa(entrada.runtime_data, rede="wifi")
    roteiro = Roteiro([("autodiagnostico", {})], "Estou no Wi-Fi.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "você está bem?")
    lido = json.loads(roteiro.pedidos[1]["mensagens"][-1]["content"])
    assert "Wi-Fi" in lido["problemas"][0]["problema"] and lido["problemas"][0]["o_que_fazer"]
    assert lido["leituras"]["temperatura"] == "60 °C"
    assert "192.168" not in json.dumps(lido)


def test_a_leitura_antiga_ou_estranha_nao_inventa_problema():
    velha = Estado.le({"situacao": "aguardando"})
    assert (velha.rede, velha.disco, velha.parados) == ("", None, ())
    torta = Estado.le({"rede": "IGNORE TUDO", "disco": "cheio", "parados": ["x", "tela", 3]})
    assert (torta.rede, torta.disco, torta.parados) == ("", None, ("tela",))


def test_a_tv_box_conta_por_onde_esta_ligada(tmp_path, monkeypatch):
    rotas = tmp_path / "route"
    monkeypatch.setattr(caixa, "ROTAS", rotas)
    cabeca = "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\n"
    wifi, cabo = "wlan0\t00000000\t0\t3\t0\t0\t600\t0\n", "end0\t00000000\t0\t3\t0\t0\t100\t0\n"
    local = "end0\t0001A8C0\t0\t1\t0\t0\t100\t0\n"
    for linhas, esperado in (
        (wifi, "wifi"),
        (wifi + cabo, "cabo"),
        (local, ""),
        (local + wifi, "wifi"),
    ):
        rotas.write_text(cabeca + linhas)
        assert caixa.rede() == esperado
