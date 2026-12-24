"""Os dois lados do protocolo, com o código verdadeiro de cada um."""

import os

import casa as caixa
import pytest

from custom_components.guara import protocolo
from custom_components.guara.leitura import Estado, Fim, Info

SEGREDO = bytes(range(16))
CODIGO = protocolo.codigo_de(SEGREDO)


def _canais():
    chave = protocolo.chave_de(CODIGO)
    lado_tv = caixa.Canal(caixa.Aperto(chave, b"t" * 16, b"h" * 16))
    return protocolo.Aperto(chave, b"t" * 16, b"h" * 16).canal(), lado_tv


def test_codigo_chave_e_provas_iguais_nos_dois_lados():
    segredo = os.urandom(16)
    codigo = caixa.codigo_de(segredo)
    assert codigo == protocolo.codigo_de(segredo)
    chave = protocolo.chave_de(codigo.lower().replace("-", " "))
    assert chave == caixa.chave_de(segredo)
    ha, tv = (
        protocolo.Aperto(chave, b"t" * 16, b"h" * 16),
        caixa.Aperto(chave, b"t" * 16, b"h" * 16),
    )
    assert tv.id == protocolo.id_da_chave(chave)
    for rotulo in ("ha", "tv", "cifra-tv", "selo-tv", "cifra-ha", "selo-ha"):
        assert ha.deriva(rotulo) == tv.deriva(rotulo)


@pytest.mark.parametrize("tamanho", [0, 1, 15, 16, 17, 5000, 200_000])
def test_conversa_nos_dois_sentidos(tamanho):
    ha, tv = _canais()
    for n in range(3):
        mensagem = {"n": n, "texto": "ç" * tamanho}
        assert ha.abre(tv.fecha(mensagem)) == mensagem
        assert tv.abre(ha.fecha(mensagem)) == mensagem


def test_mensagem_alterada_repetida_devolvida_ou_fora_de_ordem():
    ha, tv = _canais()
    for envia, recebe, erro in (
        (ha, tv, caixa.ErroProtocolo),
        (tv, ha, protocolo.ErroProtocolo),
    ):
        quadro = envia.fecha({"t": "x"})
        for posicao in (0, 7, 8, 24, len(quadro) - 1):
            torto = bytearray(quadro)
            torto[posicao] ^= 1
            with pytest.raises(erro):
                recebe.abre(bytes(torto))
        with pytest.raises(erro):
            recebe.abre(b"curta")
        assert recebe.abre(quadro) == {"t": "x"}
        with pytest.raises(erro):
            recebe.abre(quadro)
        envia.fecha({"perdida": 1})
        with pytest.raises(erro):
            recebe.abre(envia.fecha({"t": "x"}))
    with pytest.raises(caixa.ErroProtocolo):
        tv.abre(tv.fecha({"t": "devolvida"}))


@pytest.mark.parametrize("ruim", ["", "AAAA", CODIGO[:-1], CODIGO + "A", CODIGO[:-2] + "22"])
def test_codigo_errado_e_recusado(ruim):
    with pytest.raises(protocolo.CodigoInvalido):
        protocolo.chave_de(ruim)


def test_leitura_descarta_o_que_nao_faz_sentido():
    estado = Estado.le({"situacao": "invadido", "tarefa": "a\n\x1b" * 200, "temperatura": 900})
    assert (estado.situacao, estado.temperatura, estado.modelo) == ("aguardando", None, "")
    assert len(estado.tarefa) <= 250 and "\n" not in estado.tarefa
    fim = Fim.le({"fim": "?", "resposta": "um\ndois\x00", "tokens": True})
    assert (fim.fim, fim.resposta, fim.tokens) == ("erro", "um\ndois", None)
    for ruim in (None, [], {}, {"guara": "curto"}, {"guara": "Z" * 16}):
        with pytest.raises(protocolo.ErroProtocolo):
            Info.le(ruim)
    assert Info.le({"guara": "a" * 16, "modelos": ["x", "x", 5, ""]}).modelos == ("x",)
