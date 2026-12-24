"""A ida ao serviço de IA, com um servidor de mentira no lugar dele."""

from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading

import agente
import casa as caixa
import pytest


@pytest.fixture
def servico(pastas, monkeypatch):
    """Responde o que `linhas` mandar e guarda o pedido."""

    class Atende(BaseHTTPRequestHandler):
        linhas, codigo, pedido = [], 200, None

        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["Content-Length"]))
            Atende.pedido = (json.loads(corpo), self.headers["Authorization"])
            self.send_response(Atende.codigo)
            self.end_headers()
            for linha in Atende.linhas:
                texto = linha if isinstance(linha, str) else json.dumps(linha)
                self.wfile.write(f"data: {texto}\n\n".encode())

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Atende)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setattr(agente, "HOST", f"127.0.0.1:{servidor.server_port}")
    monkeypatch.setattr(agente, "chave", lambda: "segredinho")
    monkeypatch.setattr(
        caixa.http.client, "HTTPSConnection", lambda h, timeout, context: HTTPConnection(h)
    )
    yield Atende
    servidor.shutdown()
    servidor.server_close()


def _delta(**delta):
    return {"choices": [{"delta": delta}]}


def _pensa(pedido=None):
    trechos = []
    fim = caixa.pensa(
        pedido or {"mensagens": [{"role": "user", "content": "oi"}]},
        threading.Event(),
        trechos.append,
    )
    return "".join(trechos), fim["chamadas"]


def test_texto_e_ferramentas_em_pedacos(servico):
    servico.linhas = [
        _delta(role="assistant", reasoning_content="pensando"),
        _delta(content="Olá"),
        _delta(content=" você"),
        _delta(tool_calls=[{"index": 0, "function": {"name": "ver", "arguments": '{"a"'}}]),
        "lixo",
        _delta(tool_calls=[{"index": 0, "function": {"arguments": ": 1}"}}]),
        "[DONE]",
    ]
    assert _pensa() == ("Olá você", [{"nome": "ver", "args": '{"a": 1}'}])
    pedido, autorizacao = servico.pedido
    assert autorizacao == "Bearer segredinho" and "tools" not in pedido


def test_erros_nao_vazam_a_chave(servico, monkeypatch):
    for codigo, linhas in ((401, ["segredinho"]), (200, [{"error": "segredinho"}]), (200, [])):
        servico.codigo, servico.linhas = codigo, linhas
        with pytest.raises(caixa.NaoDeu) as erro:
            _pensa()
        assert "segredinho" not in str(erro.value)


def test_limite_por_dia(servico, monkeypatch):
    servico.linhas = [_delta(content="oi")]
    monkeypatch.setattr(caixa, "MAX_CONVERSAS_DIA", 2)
    _pensa(), _pensa()
    with pytest.raises(caixa.NaoDeu, match="limite"):
        _pensa()
