#!/usr/bin/env python3
"""Leva pedidos do plugin Guará ao servidor MCP do OpenBot, sem abrir porta na rede.

O plugin escreve uma linha JSON em um soquete Unix que só esta conta e o Home Assistant alcançam. A
chave do OpenBot nunca passa por aqui: quem a lê é o comando oficial, dentro do contêiner dele.
"""

import asyncio
import json
import os
from pathlib import Path
import sys

SOQUETE = Path(os.environ.get("GUARA_SOQUETE", "openbot.sock"))
COMANDO = json.loads(os.environ.get("GUARA_COMANDO", "null")) or [
    "docker", "exec", "-i", "openbot", "node", "/opt/OpenBot/app/resources/cli/openbot-mcp.mjs", "serve", "guara",
]
# Só tarefas. Uma chave criada com permissões demais continua sem alcançar o resto por aqui.
FERRAMENTAS = {
    "list_agents": {},
    "start_task": {"agentId": str, "text": str, "requestId": str},
    "wait_for_task": {"receipt": str, "seconds": int},
    "stop_task": {"taskRef": str},
}
MAX_PEDIDO, MAX_RESPOSTA, ESPERA, JUNTOS = 32 * 1024, 2 * 1024 * 1024, 45, 4


class Recusado(Exception):
    """Pedido que não deu certo, com um código curto e sem dados."""


def confere(linha: bytes) -> tuple[str, dict]:
    try:
        pedido = json.loads(linha)
        nome, args = pedido["ferramenta"], pedido["args"]
        tipos = FERRAMENTAS[nome]
    except (ValueError, KeyError, TypeError) as erro:
        raise Recusado("pedido_invalido") from erro
    if not isinstance(args, dict) or args.keys() != tipos.keys() or any(type(args[c]) is not t for c, t in tipos.items()):
        raise Recusado("pedido_invalido")
    return nome, args


async def chama(nome: str, args: dict) -> dict:
    mensagens = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "guara", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": nome, "arguments": args}},
    ]
    processo = await asyncio.create_subprocess_exec(
        *COMANDO, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=MAX_RESPOSTA)
    try:
        processo.stdin.write(b"".join(json.dumps(m).encode() + b"\n" for m in mensagens))
        await processo.stdin.drain()
        while linha := await processo.stdout.readline():
            resposta = json.loads(linha)
            if resposta.get("id") == 2:
                break
            if "error" in resposta:
                raise Recusado("sem_acesso")
        else:
            raise Recusado("openbot_fora")
    except (ConnectionError, ValueError) as erro:
        raise Recusado("openbot_fora") from erro
    finally:
        processo.stdin.close()
        if processo.returncode is None:
            try:
                async with asyncio.timeout(3):
                    await processo.wait()
            except TimeoutError:
                processo.kill()
                await processo.wait()
    resultado = resposta.get("result")
    if not isinstance(resultado, dict):
        raise Recusado("sem_acesso")
    if resultado.get("isError"):
        partes = resultado.get("content") or [{}]
        raise Recusado(str(partes[0].get("text", ""))[:60] or "recusado")
    valor = resultado.get("structuredContent")
    if not isinstance(valor, dict):
        raise Recusado("resposta_invalida")
    return valor


async def atende(leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter, vagas: asyncio.Semaphore) -> None:
    nome = "?"
    try:
        async with asyncio.timeout(ESPERA), vagas:
            try:
                linha = await leitor.readline()
            except ValueError as erro:
                raise Recusado("pedido_invalido") from erro
            nome, args = confere(linha)
            saida = {"ok": True, "valor": await chama(nome, args)}
    except Recusado as erro:
        saida = {"ok": False, "erro": str(erro)}
    except TimeoutError:
        saida = {"ok": False, "erro": "demorou"}
    except (OSError, ValueError):
        saida = {"ok": False, "erro": "openbot_fora"}
    # O registro guarda só o nome da ferramenta e o resultado, nunca o texto do pedido.
    if nome != "wait_for_task" or not saida["ok"]:
        print(nome, saida.get("erro", "ok"), flush=True)
    try:
        escritor.write(json.dumps(saida).encode() + b"\n")
        await escritor.drain()
    except ConnectionError:
        pass
    finally:
        escritor.close()


async def principal() -> None:
    os.umask(0o077)
    SOQUETE.parent.mkdir(mode=0o700, exist_ok=True)
    SOQUETE.unlink(missing_ok=True)
    vagas = asyncio.Semaphore(JUNTOS)
    servidor = await asyncio.start_unix_server(lambda l, e: atende(l, e, vagas), SOQUETE, limit=MAX_PEDIDO)
    print("pronta", flush=True)
    async with servidor:
        await servidor.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(principal())
    except KeyboardInterrupt:
        sys.exit(0)
