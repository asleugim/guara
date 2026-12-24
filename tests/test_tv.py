"""Trocar de aplicativo pela rede e mostrar o Guará na TV pelo cabo HDMI."""

import json

import casa as caixa
import cec
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.guara.const import CONF_PERMITIR
from custom_components.guara.guara import ErroGuara

from .test_integracao import Roteiro, _fala, _id


@pytest.fixture
def com_fontes(hass, casa_de_teste):
    atual = hass.states.get("media_player.tv")
    recursos = atual.attributes["supported_features"] | 2048
    hass.states.async_set(
        "media_player.tv",
        "on",
        {
            **atual.attributes,
            "supported_features": recursos,
            "source_list": ["HDMI", "Netflix", "x" * 90, 7],
        },
    )


async def _pede(hass, monkeypatch, *pedido):
    roteiro = Roteiro([pedido], "Pronto.")
    monkeypatch.setattr(caixa, "pensa", roteiro)
    await _fala(hass, "faça")
    return roteiro.pedidos[1]["mensagens"][-1]["content"], roteiro


async def test_abre_um_aplicativo_da_lista(hass, com_fontes, tv, monkeypatch):
    troca = async_mock_service(hass, "media_player", "select_source")
    pedido = {"aparelho": "TV Quarto", "acao": "fonte", "valor": "netflix"}
    lido, roteiro = await _pede(hass, monkeypatch, "controlar_aparelho", pedido)
    assert json.loads(lido)["feito"] is True
    assert troca[0].data["source"] == "Netflix"
    sistema = roteiro.pedidos[0]["mensagens"][0]["content"]
    assert "HDMI, Netflix" in sistema and "x" * 60 not in sistema


async def test_aplicativo_que_nao_existe_e_recusado(hass, com_fontes, tv, monkeypatch):
    troca = async_mock_service(hass, "media_player", "select_source")
    pedido = {"aparelho": "TV Quarto", "acao": "fonte", "valor": "Loja"}
    lido, _ = await _pede(hass, monkeypatch, "controlar_aparelho", pedido)
    assert not troca and "Netflix" in lido


async def test_mostra_o_guara_na_tv(hass, tv, entrada, monkeypatch):
    feitos = []
    monkeypatch.setattr(caixa.cec, "mostra", lambda: feitos.append(1))
    lido, _ = await _pede(hass, monkeypatch, "mostrar_guara_na_tv", {})
    assert json.loads(lido)["feito"] is True and feitos == [1]
    botao = {"entity_id": _id(hass, "button", "mostrar")}
    await hass.services.async_call("button", "press", botao, True)
    assert feitos == [1, 1]


async def test_acende_a_propria_tela_antes_de_mostrar(hass, tv, entrada, monkeypatch):
    """Com a tela do Guará apagada, a TV ligaria em uma imagem preta."""
    guara, pedidos = entrada.runtime_data, []

    async def pede(comando, dado=None, espera=0):
        pedidos.append((comando, dado))

    monkeypatch.setattr(guara, "pede", pede)
    guara._recebe({"t": "estado", "situacao": "aguardando", "tela": False})
    await guara.mostra()
    assert pedidos == [("tela", True), ("tv", "mostrar")]


async def test_sem_permissao_a_conversa_nao_liga_a_tv(hass, tv, entrada, monkeypatch):
    feitos = []
    monkeypatch.setattr(caixa.cec, "mostra", lambda: feitos.append(1))
    hass.config_entries.async_update_entry(
        entrada, options={**entrada.options, CONF_PERMITIR: False}
    )
    lido, roteiro = await _pede(hass, monkeypatch, "mostrar_guara_na_tv", {})
    assert "error" in lido and not feitos
    assert "mostrar_guara_na_tv" not in roteiro.ferramentas(0)


async def test_tv_muda_no_hdmi_vira_motivo_claro(hass, tv, entrada, monkeypatch):
    def falha():
        raise cec.SemTv("a TV não respondeu pelo cabo HDMI")

    monkeypatch.setattr(caixa.cec, "mostra", falha)
    with pytest.raises(ErroGuara, match="não respondeu pelo cabo HDMI"):
        await entrada.runtime_data.mostra()


class _Cabo:
    """Uma TV de mentira: acorda depois de algumas perguntas."""

    def __init__(self, acorda=2, responde=True):
        self.fisico, self.acorda, self.responde = 0x2000, acorda, responde
        self.mandadas, self.fechado = [], False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechado = True

    def manda(self, destino, corpo, resposta=0):
        self.mandadas.append((destino, corpo))
        if not self.responde:
            return None
        if corpo == b"\x8f":
            self.acorda -= 1
            return bytes([0x04, 0x90, 1 if self.acorda > 0 else 0])
        return b""


def test_liga_a_tv_e_so_depois_troca_a_entrada():
    cabo = _Cabo(acorda=3)
    cec.mostra(cabo, pausa=0)
    corpos = [c for _, c in cabo.mandadas]
    assert corpos[0] == b"\x04"
    assert cabo.mandadas[-1] == (15, b"\x82\x20\x00")
    assert corpos.count(b"\x8f") == 3 and cabo.fechado


def test_tv_que_nao_responde():
    cabo = _Cabo(responde=False)
    with pytest.raises(cec.SemTv):
        cec.mostra(cabo, pausa=0)
    assert cabo.fechado


def test_sem_o_aparelho_cec(monkeypatch, tmp_path):
    monkeypatch.setattr(cec, "APARELHO", str(tmp_path / "nada"))
    with pytest.raises(cec.SemTv):
        cec.mostra()
