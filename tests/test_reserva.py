"""O modelo reserva, na conversa e nas tarefas: entra quando o escolhido não começa a responder."""

from __future__ import annotations

from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

import pytest

from custom_components.guara.const import ESPERA_IA

from .conftest import agente, caixa


def _linha(**delta) -> bytes:
    return b"data: " + json.dumps({"choices": [{"delta": delta}]}).encode() + b"\n\n"


class _Servico(ThreadingHTTPServer):
    """Um serviço de IA falso: cada modelo tem um jeito de se comportar."""

    daemon_threads = False

    def __init__(self) -> None:
        self.jeitos: dict[str, str] = {}
        self.pedidos: list[str] = []
        self.solta = threading.Event()
        self.ao_pedir = lambda: None
        super().__init__(("127.0.0.1", 0), _Atende)


class _Atende(BaseHTTPRequestHandler):
    def log_message(self, *_) -> None:
        pass

    def do_POST(self) -> None:
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        modelo = corpo["model"]
        self.server.pedidos.append(modelo)
        self.server.ao_pedir()
        jeito = self.server.jeitos.get(modelo, "fala")
        if jeito == "calado":
            self.server.solta.wait(5)
            return
        self.send_response(500 if jeito == "recusa" else 200)
        self.end_headers()
        if jeito == "so_batimento":
            while not self.server.solta.wait(0.05):
                self.wfile.write(b": espera\n\n")
        elif jeito == "pensa":
            for _ in range(6):
                self.wfile.write(_linha(reasoning_content="hum"))
                time.sleep(0.1)
            self.wfile.write(_linha(content=f"Oi do {modelo}."))
        elif jeito == "para_no_meio":
            self.wfile.write(_linha(content="Come"))
            self.server.solta.wait(5)
        elif jeito == "usa_ferramenta":
            self.server.jeitos[modelo] = "fala"
            chamada = {"id": "c1", "function": {"name": "listar_arquivos", "arguments": "{}"}}
            self.wfile.write(_linha(tool_calls=[chamada]) + b"data: [DONE]\n\n")
        elif jeito == "fala":
            self.wfile.write(_linha(content=f"Oi do {modelo}.") + b"data: [DONE]\n\n")


@pytest.fixture
def servico(pastas, monkeypatch):
    servidor = _Servico()
    monkeypatch.setattr(agente, "HOST", f"127.0.0.1:{servidor.server_port}")
    monkeypatch.setattr(agente, "RESERVA", "dois")
    monkeypatch.setattr(agente, "chave", lambda: "chave-de-teste")
    monkeypatch.setattr(caixa, "SEM_SINAL", 0.3)
    monkeypatch.setattr(caixa, "SILENCIO_IA", 0.8)
    monkeypatch.setattr(caixa, "FORA", {})
    monkeypatch.setattr(
        caixa.http.client,
        "HTTPSConnection",
        lambda host, timeout, context: HTTPConnection(host, timeout=timeout),
    )
    linha = threading.Thread(target=servidor.serve_forever)
    linha.start()
    yield servidor
    servidor.solta.set()
    servidor.shutdown()
    servidor.server_close()
    linha.join()


def _pergunta(parado: threading.Event | None = None) -> str:
    trechos: list[str] = []
    caixa.pensa({"mensagens": []}, parado or threading.Event(), trechos.append)
    return "".join(trechos)


def test_escolhido_bom_nao_chama_o_reserva(servico):
    assert _pergunta() == "Oi do um."
    assert servico.pedidos == ["um"]


@pytest.mark.parametrize("jeito", ["calado", "recusa", "so_batimento"])
def test_reserva_entra_quando_o_escolhido_nao_responde(servico, jeito):
    servico.jeitos["um"] = jeito
    assert _pergunta() == "Oi do dois."
    assert servico.pedidos == ["um", "dois"]


def test_quem_ja_esta_pensando_nao_e_trocado(servico):
    servico.jeitos["um"] = "pensa"
    assert _pergunta() == "Oi do um."
    assert servico.pedidos == ["um"]


def test_resposta_pela_metade_nao_recomeca_com_outro_modelo(servico):
    """Trocar no meio faria o Guará falar duas respostas emendadas."""
    servico.jeitos["um"] = "para_no_meio"
    with pytest.raises(caixa.NaoDeu):
        _pergunta()
    assert servico.pedidos == ["um"]


def test_os_dois_fora_dizem_que_e_o_servico(servico):
    servico.jeitos |= {"um": "calado", "dois": "calado"}
    with pytest.raises(caixa.NaoDeu, match="nem o modelo escolhido nem o reserva"):
        _pergunta()
    assert servico.pedidos == ["um", "dois"]


def test_nao_espera_de_novo_a_cada_pergunta(servico, monkeypatch):
    servico.jeitos["um"] = "calado"
    _pergunta()
    assert _pergunta() == "Oi do dois."
    assert servico.pedidos == ["um", "dois", "dois"]
    servico.jeitos["um"] = "fala"
    monkeypatch.setattr(caixa, "FORA", dict.fromkeys(caixa.FORA, 0))
    assert _pergunta() == "Oi do um."


def test_reserva_caiu_volta_ao_escolhido(servico):
    servico.jeitos["um"] = "calado"
    _pergunta()
    servico.jeitos |= {"um": "fala", "dois": "calado"}
    assert _pergunta() == "Oi do um."
    assert _pergunta() == "Oi do um."
    assert servico.pedidos == ["um", "dois", "dois", "um", "um"]


def test_pergunta_cancelada_nao_vai_para_o_reserva(servico):
    servico.jeitos["um"] = "calado"
    parado = threading.Event()
    parado.set()
    with pytest.raises(caixa.NaoDeu):
        _pergunta(parado)
    assert servico.pedidos == ["um"]


@pytest.mark.parametrize("reserva", ["", "um"])
def test_sem_reserva_espera_o_tempo_inteiro(servico, monkeypatch, reserva):
    monkeypatch.setattr(agente, "RESERVA", reserva)
    servico.jeitos["um"] = "calado"
    comeco = time.monotonic()
    with pytest.raises(caixa.NaoDeu):
        _pergunta()
    assert time.monotonic() - comeco >= 0.8
    assert servico.pedidos == ["um"]


def test_uma_pergunta_conta_uma_vez_no_limite_do_dia(servico, pastas):
    servico.jeitos["um"] = "calado"
    _pergunta()
    assert json.loads((pastas / "guarda" / "uso.json").read_text())["n"] == 1


def test_os_dois_prazos_cabem_na_paciencia_do_home_assistant():
    assert caixa.SEM_SINAL + caixa.SILENCIO_IA < ESPERA_IA


@pytest.fixture
def tarefa(servico, pastas, monkeypatch):
    """Roda uma tarefa inteira e devolve a linha dela no histórico."""
    monkeypatch.setattr(agente, "BASE", pastas)
    monkeypatch.setattr(agente, "TRABALHOS", pastas / "trabalhos")
    monkeypatch.setattr(agente, "FILA", pastas / "fila")
    monkeypatch.setattr(agente, "EVENTOS", pastas / "tarefa.jsonl")
    monkeypatch.setattr(agente, "SEM_SINAL", 0.3, raising=False)
    monkeypatch.setattr(agente, "SILENCIO", 0.8, raising=False)

    def roda() -> dict:
        agente.roda({"id": "t1", "texto": "Escreva um poema"}, "chave-de-teste")
        return json.loads((pastas / "historico.jsonl").read_text().splitlines()[-1])

    return roda


@pytest.mark.parametrize("jeito", ["calado", "recusa", "so_batimento", "vazio"])
def test_tarefa_segue_com_o_reserva(servico, tarefa, pastas, jeito):
    servico.jeitos["um"] = jeito
    feita = tarefa()
    assert (feita["fim"], feita["resposta"], feita["modelo"]) == ("pronta", "Oi do dois.", "dois")
    assert servico.pedidos == ["um", "dois"]
    assert json.loads((pastas / "uso.json").read_text())["n"] == 1


def test_tarefa_fica_no_reserva_ate_o_fim(servico, tarefa):
    """Voltar ao escolhido a cada passo repetiria a espera por quem acabou de falhar."""
    servico.jeitos |= {"um": "calado", "dois": "usa_ferramenta"}
    assert tarefa()["fim"] == "pronta"
    assert servico.pedidos == ["um", "dois", "dois"]


def test_tarefa_com_o_escolhido_bom_nao_chama_o_reserva(servico, tarefa):
    assert tarefa()["modelo"] == "um"
    assert servico.pedidos == ["um"]


def test_tarefa_pela_metade_nao_recomeca_com_outro_modelo(servico, tarefa):
    servico.jeitos["um"] = "para_no_meio"
    assert tarefa()["fim"] == "erro"
    assert servico.pedidos == ["um"]


def test_tarefa_cancelada_na_espera_nao_vai_para_o_reserva(servico, tarefa, pastas):
    servico.jeitos["um"] = "calado"
    servico.ao_pedir = (pastas / "fila" / "cancelar").touch
    assert tarefa()["fim"] == "cancelada"
    assert servico.pedidos == ["um"]


def test_tarefa_com_os_dois_fora_diz_que_e_o_servico(servico, tarefa):
    servico.jeitos |= {"um": "recusa", "dois": "recusa"}
    feita = tarefa()
    assert feita["fim"] == "erro"
    assert "Nem o modelo escolhido nem o reserva responderam" in feita["resposta"]


@pytest.mark.parametrize("reserva", ["", "um"])
def test_tarefa_sem_reserva_espera_o_tempo_inteiro(servico, tarefa, monkeypatch, reserva):
    monkeypatch.setattr(agente, "RESERVA", reserva)
    servico.jeitos["um"] = "calado"
    comeco = time.monotonic()
    assert tarefa()["fim"] == "erro"
    assert time.monotonic() - comeco >= 0.8
    assert servico.pedidos == ["um"]
