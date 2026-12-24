"""O arquivo de memórias: guardar, achar, trocar e o que ele se recusa a guardar."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.guara.memoria import MAX_ITENS, Banco, ErroMemoria

AMANHA = datetime.now(UTC) + timedelta(days=1)


@pytest.fixture
def banco(tmp_path):
    aberto = Banco(tmp_path / "m.db")
    yield aberto
    aberto.fecha()


def _textos(itens):
    return [i.texto for i in itens]


def test_acha_sem_acento_no_plural_e_no_meio_de_uma_pergunta(banco):
    banco.grava("fato", "A lâmpada da cozinha é da Marca Um")
    banco.grava("fato", "O aniversário da Fulana é em maio")
    assert _textos(banco.busca("de que marca são as lampadas?")) == [
        "A lâmpada da cozinha é da Marca Um"
    ]


def test_a_mais_parecida_vem_primeiro(banco):
    banco.grava("fato", "O quarto tem uma TV")
    banco.grava("preferencia", "Prefiro o quarto a 20 graus para dormir")
    assert _textos(banco.busca("quantos graus no quarto para dormir"))[0].startswith("Prefiro")


@pytest.mark.parametrize("busca", ["", "o que é de um", '" OR * NEAR( texto:', "🙂", "a" * 5000])
def test_busca_vazia_ou_estranha_nao_quebra(banco, busca):
    banco.grava("fato", "Tenho um gato")
    assert banco.busca(busca) == []


def test_trocar_substitui_a_antiga(banco):
    numero = banco.grava("preferencia", "Prefiro o quarto a 20 graus")
    assert banco.grava("preferencia", "Prefiro o quarto a 21 graus", troca=numero) == numero
    assert _textos(banco.todos()) == ["Prefiro o quarto a 21 graus"]


def test_repetir_nao_duplica(banco):
    assert banco.grava("fato", "Tenho um gato") == banco.grava("fato", " tenho um  gato ")
    assert len(banco.todos()) == 1


def test_apagar_e_mexer_no_que_nao_existe(banco):
    numero = banco.grava("fato", "Tenho um gato")
    banco.apaga(numero)
    assert banco.todos() == [] and banco.busca("gato") == []
    with pytest.raises(ErroMemoria):
        banco.apaga(numero)
    with pytest.raises(ErroMemoria):
        banco.grava("fato", "x", troca=numero)


def test_concluida_sai_da_busca(banco):
    numero = banco.grava("fato", "Tenho um gato")
    banco.conclui(numero, True)
    assert banco.busca("gato") == [] and banco.todos()[0].feita
    banco.conclui(numero, False)
    assert len(banco.busca("gato")) == 1


@pytest.mark.parametrize(
    "texto",
    [
        "A senha do wifi é banana123",
        "senha do cofre: 4321",
        "O PIN do alarme = 9988",
        "meu token é abc",
        "Meu cartão 4111 1111 1111 1111",
        "CPF 529.982.247-25",
        "anote 52998224725",
        "use chave-de-exemplo-0000-1111",
    ],
)
def test_recusa_segredos(banco, texto):
    with pytest.raises(ErroMemoria, match="segredo"):
        banco.grava("fato", texto)
    assert banco.todos() == []


@pytest.mark.parametrize(
    "texto",
    [
        "Trocar a senha do banco",
        "O roteador usa o canal 36",
        "Nasci em 01/01/1990",
        "O telefone da portaria é 11 5555-0000",
        "Gosto de otorrinolaringologista paciente",
    ],
)
def test_aceita_o_que_so_parece_segredo(banco, texto):
    assert banco.grava("fato", texto)


def test_lembrete_precisa_de_data_futura(banco):
    with pytest.raises(ErroMemoria, match="data"):
        banco.grava("lembrete", "Tirar o lixo")
    with pytest.raises(ErroMemoria, match="passou"):
        banco.grava("lembrete", "Tirar o lixo", datetime.now(UTC) - timedelta(minutes=5))
    banco.grava("lembrete", "Tirar o lixo", AMANHA)
    assert banco.todos()[0].quando == AMANHA.replace(microsecond=0)


def test_tipo_texto_e_quantidade_tem_limite(banco, monkeypatch):
    for tipo, texto in (("outro", "x"), ("fato", "  "), ("fato", "x y " * 300)):
        with pytest.raises(ErroMemoria):
            banco.grava(tipo, texto)
    assert MAX_ITENS >= 1000
    monkeypatch.setattr("custom_components.guara.memoria.MAX_ITENS", 2)
    banco.grava("fato", "um")
    banco.grava("fato", "dois")
    with pytest.raises(ErroMemoria, match="cheia"):
        banco.grava("fato", "três")


def test_fica_no_arquivo_e_so_o_dono_le(tmp_path):
    caminho = tmp_path / "m.db"
    um = Banco(caminho)
    um.grava("fato", "Tenho um gato")
    um.fecha()
    assert caminho.stat().st_mode & 0o777 == 0o600
    dois = Banco(caminho)
    assert _textos(dois.todos()) == ["Tenho um gato"]
    dois.fecha()
