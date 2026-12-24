"""O que muda de uma TV box para outra: serviço de IA, imagem, TV do volume e controle."""

from __future__ import annotations

from http.client import HTTPConnection, HTTPSConnection
import importlib

from PIL import ImageFont
import pytest

from .conftest import agente, caixa


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://ia.exemplo.com/v1", ("ia.exemplo.com", "/v1", True)),
        ("https://ia.exemplo.com/api/v1/", ("ia.exemplo.com", "/api/v1", True)),
        ("http://192.168.1.30:11434/v1", ("192.168.1.30:11434", "/v1", False)),
        ("http://localhost:11434/v1", ("localhost:11434", "/v1", False)),
    ],
)
def test_endereco_do_servico_de_ia(url, esperado):
    assert agente.servico(url) == esperado


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ia.exemplo.com/v1",
        "ftp://192.168.1.30/v1",
        "https://alguem:senha@ia.exemplo.com/v1",
        "http://ia.exemplo.com/v1",
        "http://8.8.8.8/v1",
    ],
)
def test_sem_https_so_dentro_de_casa(url):
    """Em HTTP, a chave e a conversa passariam abertas pela internet."""
    with pytest.raises(ValueError):
        agente.servico(url)


def test_conexao_segue_o_endereco(monkeypatch):
    monkeypatch.setattr(agente, "HOST", "192.168.1.30:11434")
    monkeypatch.setattr(agente, "SEGURO", False)
    assert type(agente.liga(5)) is HTTPConnection
    monkeypatch.setattr(agente, "SEGURO", True)
    assert type(agente.liga(5)) is HTTPSConnection


@pytest.fixture
def tela(monkeypatch, tmp_path):
    """O programa da tela com uma TV de mentira; as fontes do sistema não existem no teste."""
    padrao = ImageFont.load_default(20)
    monkeypatch.setattr(ImageFont, "truetype", lambda _, tam: padrao.font_variant(size=tam))
    modulo = importlib.import_module("tela")
    monkeypatch.setattr(modulo, "SAIDA", tmp_path)
    monkeypatch.setattr(modulo, "BUFFER", tmp_path / "fb0")

    def cria(larg, alt, sobra=0, bits=32):
        passo = larg * 4 + sobra
        (tmp_path / "stride").write_text(f"{passo}\n")
        (tmp_path / "virtual_size").write_text(f"{larg},{alt}\n")
        (tmp_path / "bits_per_pixel").write_text(f"{bits}\n")
        (tmp_path / "fb0").write_bytes(b"\xff" * passo * alt)
        return modulo.Tela()

    return cria


def _ponto(t, x, y):
    inicio = y * t.passo + x * 4
    return tuple(t.mm[inicio : inicio + 3])


@pytest.mark.parametrize(
    ("larg", "alt", "sobra", "canto"),
    [(1600, 900, 0, (0, 0)), (1920, 1080, 0, (160, 90)), (1920, 1080, 64, (160, 90))],
)
def test_imagem_fica_no_centro(tela, larg, alt, sobra, canto):
    t = tela(larg, alt, sobra)
    t.tudo_de_novo()
    fundo = _ponto(t, 0, 0)
    assert _ponto(t, larg - 1, alt - 1) == fundo != (255, 255, 255)
    t.d.rectangle((100, 100, 109, 109), fill=(10, 20, 30))
    t.mostra((100, 100, 110, 110))
    x, y = canto[0] + 100, canto[1] + 100
    assert _ponto(t, x, y) == _ponto(t, x + 9, y + 9) == (30, 20, 10)
    assert _ponto(t, x - 1, y) == _ponto(t, x + 10, y) == _ponto(t, x, y - 1) == fundo


@pytest.mark.parametrize(("larg", "alt", "bits"), [(1280, 720, 32), (1920, 1080, 16)])
def test_imagem_que_nao_serve_diz_o_motivo(tela, larg, alt, bits):
    with pytest.raises(SystemExit, match=f"{larg}x{alt}"):
        tela(larg, alt, bits=bits)


def _item(entidade, nome, ligado=True, nivel=20, comodo=""):
    return {"e": entidade, "n": nome, "a": comodo, "l": ligado, "v": nivel}


@pytest.fixture
def casa_na_tv(monkeypatch):
    modulo = importlib.import_module("casa_tv")
    casa, mandados = modulo.Casa(), []
    monkeypatch.setattr(casa, "manda", lambda **d: mandados.append(d) or True)
    casa.d = {
        "itens": [
            _item("light.sala", "Luz da TV"),
            _item("media_player.a", "TV Sala", ligado=False),
            _item("media_player.b", "TV Cozinha"),
            _item("media_player.c", "Televisor", comodo="Quarto"),
        ]
    }
    return modulo, casa, mandados


def test_volume_vai_para_a_primeira_tv_ligada(casa_na_tv):
    _, casa, mandados = casa_na_tv
    assert casa.tv()["n"] == "TV Cozinha"
    assert casa.volume(1) == 21
    assert mandados == [{"e": "media_player.b", "c": "nivel", "v": 21}]


def test_volume_vai_para_a_tv_escolhida(casa_na_tv, monkeypatch):
    modulo, casa, mandados = casa_na_tv
    monkeypatch.setattr(modulo, "TV_DO_VOLUME", "quarto")
    assert casa.volume(-1) == 19 and mandados[0]["e"] == "media_player.c"
    monkeypatch.setattr(modulo, "TV_DO_VOLUME", "tv sala")
    assert casa.tv() is None and casa.volume(1) is None


def test_parte_que_nao_foi_instalada_nao_esta_parada(monkeypatch, tmp_path):
    """Sem TV, o instalador não liga a tela; avisar que ela parou seria um alarme falso."""
    grupos, ligadas = tmp_path / "grupos", tmp_path / "ligadas"
    grupos.mkdir()
    ligadas.mkdir()
    monkeypatch.setattr(caixa, "GRUPOS", grupos)
    monkeypatch.setattr(caixa, "LIGADAS", ligadas)
    (ligadas / "guara-agente.service").touch()
    assert caixa.parados() == []
    (grupos / "guara-casa.service").mkdir()
    assert caixa.parados() == ["agente"]
    (ligadas / "guara-tela.service").touch()
    assert caixa.parados() == ["agente", "tela"]


def test_mapa_do_controle_e_opcional():
    controle = importlib.import_module("controle")
    quadro = controle.EVENTO.pack(0, 0, 4, 4, 0x1FE) + controle.EVENTO.pack(0, 0, 0, 0, 0)
    entrada = controle.Entrada.__new__(controle.Entrada)
    entrada.scan, entrada.mapa = None, {}
    assert entrada.do_controle(quadro) == []
    entrada.mapa = controle.CONTROLES["xplus"]
    assert entrada.do_controle(quadro) == [("desconhecido", "1fe")]
