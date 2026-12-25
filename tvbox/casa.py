#!/usr/bin/env python3
"""Ligação do Guará com o Home Assistant.

A TV box conecta de dentro para fora e não abre porta nenhuma. O Home Assistant conduz: pede para levar uma
conversa ao modelo, ler uma página ou mandar uma tarefa. Daqui para lá, só vão a situação, as respostas e os
toques do controle remoto. O outro lado é o plugin custom_components/guara (protocolo.py).
"""
import base64, ctypes, hashlib, hmac, http.client, json, os, re, socket, ssl, struct, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import agente, cec

VERSAO = "1.0.1"
HA = os.environ.get("GUARA_HA") or "127.0.0.1:8123"
CAMINHO = "/api/guara/ws"
FILA, LISTA, EVENTOS = agente.FILA, agente.LISTA, agente.EVENTOS
GUARDA = Path(os.environ.get("STATE_DIRECTORY", "/var/lib/guara-casa"))
RUN = Path(os.environ.get("GUARA_CASA_RUN", "/run/guara-casa"))
MAX_CONVERSAS_DIA, MAX_TOKENS, MAX_SEG_IA, MAX_JUNTOS = 400, 4000, 90, 3
# Há serviço que leva mais de 20 s para começar, em qualquer modelo: trocar antes disso só recomeçaria a espera. A soma dos dois prazos tem de caber nos 75 s de silêncio que o Home Assistant tolera.
SEM_SINAL, SILENCIO_IA, DESCANSO = 30, 40, 600
FORA = {}  # modelo que não respondeu -> até quando o reserva vai na frente
FECHA_DESCONHECIDO, FECHA_PAREADO = 4404, 4409
TEXTO_MODELO = agente.NOME_MODELO

class ErroProtocolo(Exception): pass
class Fechada(Exception):
    def __init__(self, codigo): super().__init__(codigo); self.codigo = codigo
class Recusada(Exception): pass

# --- cifra: a biblioteca OpenSSL do próprio sistema, para não instalar nada a mais ---

_ssl = ctypes.CDLL("libcrypto.so.3")
_P, _I, _B = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
for _nome, _volta, _args in (("EVP_CIPHER_CTX_new", _P, []), ("EVP_CIPHER_CTX_free", None, [_P]), ("EVP_aes_256_cbc", _P, []),
                             ("EVP_CipherInit_ex", _I, [_P, _P, _P, _B, _B, _I]), ("EVP_CipherUpdate", _I, [_P, _P, ctypes.POINTER(_I), _B, _I]),
                             ("EVP_CipherFinal_ex", _I, [_P, _P, ctypes.POINTER(_I)])):
    _f = getattr(_ssl, _nome); _f.restype, _f.argtypes = _volta, _args

def aes(chave, iv, dado, cifrar):
    """AES-256-CBC com enchimento PKCS7; levanta ErroProtocolo se não fechar."""
    if len(chave) != 32 or len(iv) != 16: raise ValueError("tamanho de chave")
    ctx = _ssl.EVP_CIPHER_CTX_new()
    if not ctx: raise MemoryError
    try:
        saida, n, m = ctypes.create_string_buffer(len(dado) + 32), _I(0), _I(0)
        if _ssl.EVP_CipherInit_ex(ctx, _ssl.EVP_aes_256_cbc(), None, chave, iv, int(cifrar)) != 1: raise ErroProtocolo("cifra")
        if _ssl.EVP_CipherUpdate(ctx, saida, ctypes.byref(n), dado, len(dado)) != 1: raise ErroProtocolo("cifra")
        if _ssl.EVP_CipherFinal_ex(ctx, ctypes.addressof(saida) + n.value, ctypes.byref(m)) != 1: raise ErroProtocolo("conteúdo inválido")
        return saida.raw[:n.value + m.value]
    finally: _ssl.EVP_CIPHER_CTX_free(ctx)

def _hmac(chave, *partes): return hmac.digest(chave, b"".join(partes), "sha256")
def b64(v): return base64.b64encode(v).decode()
def de_b64(v, tam):
    try: lido = base64.b64decode(v, validate=True)
    except (TypeError, ValueError): raise ErroProtocolo("campo inválido") from None
    if len(lido) != tam: raise ErroProtocolo("campo com tamanho errado")
    return lido

def codigo_de(segredo):
    texto = base64.b32encode(segredo).decode().rstrip("=") + base64.b32encode(hashlib.sha256(segredo).digest())[:2].decode()
    return "-".join(texto[i:i + 4] for i in range(0, len(texto), 4))

def chave_de(segredo): return hashlib.sha256(b"guara/1" + segredo).digest()

class Aperto:
    def __init__(self, chave, n_tv, n_ha):
        self.id = _hmac(chave, b"id").hex()[:32]
        self.deriva = lambda rotulo: _hmac(chave, rotulo.encode(), self.id.encode(), n_tv, n_ha)

class Canal:
    """Cifra e sela o que sai; confere e decifra o que chega."""
    def __init__(self, aperto):
        self.cs, self.ss, self.cv, self.sv = (aperto.deriva(r) for r in ("cifra-tv", "selo-tv", "cifra-ha", "selo-ha"))
        self.enviadas = self.recebidas = 0
    def fecha(self, msg, iv=None):
        iv = iv or os.urandom(16)
        corpo = struct.pack(">Q", self.enviadas) + iv + aes(self.cs, iv, json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace"), True)
        self.enviadas += 1
        return corpo + _hmac(self.ss, corpo)
    def abre(self, q):
        if len(q) < 72: raise ErroProtocolo("mensagem curta")
        corpo, selo = q[:-32], q[-32:]
        if not hmac.compare_digest(_hmac(self.sv, corpo), selo): raise ErroProtocolo("selo não confere")
        if struct.unpack_from(">Q", corpo)[0] != self.recebidas: raise ErroProtocolo("fora de ordem")
        self.recebidas += 1
        try: d = json.loads(aes(self.cv, corpo[8:24], corpo[24:], False))
        except (ValueError, RecursionError): raise ErroProtocolo("JSON inválido") from None
        if not isinstance(d, dict): raise ErroProtocolo("JSON inesperado")
        return d

# --- WebSocket: só o que o plugin usa ---

class Ws:
    MAX = 1_000_000
    def __init__(self, endereco, caminho):
        host, _, porta = endereco.partition(":")
        self.s = socket.create_connection((host, int(porta or 80)), timeout=10); self.trava = threading.Lock()
        try:
            self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); self.f = self.s.makefile("rb")
            k = b64(os.urandom(16))
            self.s.sendall((f"GET {caminho} HTTP/1.1\r\nHost: {endereco}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                            f"Sec-WebSocket-Key: {k}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            estado = self.f.readline(1000).split(b" "); cab = {}
            for _ in range(60):
                l = self.f.readline(4000).strip()
                if not l: break
                n, _, v = l.partition(b":"); cab[n.strip().lower()] = v.strip()
            if len(estado) < 2 or estado[1] != b"101": raise Recusada(estado[1].decode("ascii", "replace") if len(estado) > 1 else "sem resposta")
            if cab.get(b"sec-websocket-accept", b"").decode() != b64(hashlib.sha1((k + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()): raise ErroProtocolo("abertura inválida")
            # O Home Assistant chama a cada 20 s; um minuto de silêncio é conexão morta.
            self.s.settimeout(60)
        except BaseException: self.solta(); raise
    def solta(self):
        for f in (lambda: self.s.shutdown(socket.SHUT_RDWR), self.s.close):
            try: f()
            except OSError: pass
    def _quadro(self, op, dado):
        n = len(dado); m = os.urandom(4)
        cab = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0xFE]) + struct.pack(">H", n) if n < 65536 else bytes([0xFF]) + struct.pack(">Q", n))
        x = (int.from_bytes(dado, "big") ^ int.from_bytes((m * (n // 4 + 1))[:n], "big")).to_bytes(n, "big")
        self.s.sendall(cab + m + x)
    def texto(self, d):
        with self.trava: self._quadro(1, json.dumps(d).encode())
    def _le(self, n):
        d = self.f.read(n)
        if d is None or len(d) != n: raise Fechada(0)
        return d
    def recebe(self):
        """Próxima mensagem inteira; levanta Fechada com o código do outro lado."""
        partes, total, tipo = [], 0, 0
        while True:
            a, b = self._le(2); op, n = a & 15, b & 127
            if n == 126: n = struct.unpack(">H", self._le(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._le(8))[0]
            total += n
            if b & 128 or a & 0x70 or total > self.MAX: raise ErroProtocolo("quadro inválido")
            dado = self._le(n)
            if op == 9:
                with self.trava: self._quadro(10, dado)
                total -= n; continue
            if op == 10: total -= n; continue
            if op == 8: raise Fechada(struct.unpack(">H", dado[:2])[0] if n >= 2 else 0)
            if op: tipo = op
            partes.append(dado)
            if a & 128: return tipo, b"".join(partes)

# --- estado guardado ---

def grava(arq, dado, modo=0o640):
    tmp = arq.with_name(arq.name + ".novo")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(dado if isinstance(dado, str) else json.dumps(dado, ensure_ascii=False))
    os.chmod(tmp, modo); os.replace(tmp, arq)

def le_json(arq, padrao):
    try: d = json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError): return padrao
    return d if isinstance(d, type(padrao)) else padrao

def segredo():
    """16 bytes sorteados na primeira vez; viram o código de pareamento."""
    arq = GUARDA / "segredo"
    try:
        s = bytes.fromhex(arq.read_text().strip())
        if len(s) == 16: return s
    except (OSError, ValueError): pass
    s = os.urandom(16); grava(arq, s.hex(), 0o600); return s

def identidade():
    """Identifica a TV box sem revelar o identificador do Linux."""
    try: m = Path("/etc/machine-id").read_text().strip()
    except OSError: m = "sem-id"
    return hashlib.sha256(b"guara" + m.encode()).hexdigest()[:16]

def placa():
    try: return Path("/proc/device-tree/model").read_text().strip("\0 \n")[:80]
    except OSError: return "TV box"

# --- a própria TV box ---

ROTAS, GRUPOS = Path("/proc/net/route"), Path("/sys/fs/cgroup/system.slice")
LIGADAS = Path("/etc/systemd/system/multi-user.target.wants")
def rede():
    """Por onde sai para a rede: "cabo", o Wi-Fi reserva ou nada."""
    try: linhas = [l.split() for l in ROTAS.read_text().splitlines()[1:]]
    except OSError: return ""
    saidas = [(int(l[6]), l[0]) for l in linhas if len(l) > 6 and l[1] == "00000000"]
    return "" if not saidas else "wifi" if min(saidas)[1].startswith("wl") else "cabo"

def disco():
    try: s = os.statvfs("/")
    except OSError: return None
    return round(100 - 100 * s.f_bavail / s.f_blocks) if s.f_blocks else None

def parados():
    """As outras partes do Guará instaladas que não estão rodando; vazio onde não há systemd."""
    if not (GRUPOS / "guara-casa.service").exists(): return []
    return [n for n in ("agente", "tela") if os.path.lexists(LIGADAS / f"guara-{n}.service") and not (GRUPOS / f"guara-{n}.service").exists()]

# --- pedidos do Home Assistant ---

class NaoDeu(Exception): pass

CONTANDO = threading.Lock()
def conta_conversa():
    # Perguntas simultâneas disputariam o mesmo arquivo provisório, e uma delas falharia.
    with CONTANDO:
        arq, hoje = GUARDA / "uso.json", time.strftime("%Y-%m-%d"); uso = le_json(arq, {})
        n = uso.get("n", 0) + 1 if uso.get("dia") == hoje else 1
        if n > MAX_CONVERSAS_DIA: raise NaoDeu(f"o limite de {MAX_CONVERSAS_DIA} respostas por dia foi atingido")
        grava(arq, {"dia": hoje, "n": n})

def pensa(pedido, parado, manda_trecho):
    """Leva a conversa ao modelo. Não executa nada: as ferramentas pedidas voltam para o Home Assistant decidir.

    Se o modelo escolhido não começa a responder, a mesma pergunta vai ao reserva. Depois da primeira palavra não há
    troca, porque o Home Assistant já pode estar falando a resposta."""
    chave = agente.chave()
    if not chave: raise NaoDeu("falta guardar a chave do modelo na TV box")
    if not isinstance(pedido, dict) or not isinstance(pedido.get("mensagens"), list): raise NaoDeu("pedido inválido")
    conta_conversa()
    escolhido, falou = agente.modelo(), []
    ordem = [m for m in dict.fromkeys((escolhido, agente.RESERVA)) if m]
    # Uma conversa faz várias idas ao modelo: sem esta memória, cada uma esperaria pelo que acabou de falhar.
    if time.monotonic() < FORA.get(escolhido, 0): ordem.reverse()
    def trecho(x): falou.append(1); manda_trecho(x)
    for m in ordem:
        ultimo = m == ordem[-1]
        try: r = pergunta(m, chave, pedido, parado, trecho, SILENCIO_IA if ultimo else SEM_SINAL)
        except NaoDeu as e:
            if falou or parado.is_set() or len(ordem) == 1: raise
            if ultimo: raise NaoDeu(f"nem o modelo escolhido nem o reserva responderam ({e})") from None
            print(f"modelo {m} não respondeu ({e}); tentando {ordem[-1]}", flush=True); continue
        if m == escolhido: FORA.pop(m, None)
        elif m != ordem[0]: FORA[escolhido] = time.monotonic() + DESCANSO
        return r

def pergunta(modelo, chave, pedido, parado, manda_trecho, sem_sinal):
    """Uma ida a um modelo. sem_sinal é quanto esperar, em segundos, até ele dar o primeiro sinal de que está respondendo."""
    corpo = {"model": modelo, "messages": pedido["mensagens"], "stream": True, "max_tokens": MAX_TOKENS}
    if pedido.get("ferramentas"): corpo["tools"] = pedido["ferramentas"]
    con = agente.liga(sem_sinal)
    chamadas, falou, vivo, comeco = {}, False, False, time.monotonic()
    try:
        con.request("POST", agente.CAMINHO, json.dumps(corpo).encode(), {"Authorization": "Bearer " + chave, "Content-Type": "application/json",
                                                                         "Accept": "text/event-stream", "User-Agent": "guara/1.0"})
        # O http.client solta a conexão quando o serviço avisa que vai fechá-la, e o prazo ainda precisa mudar.
        tomada = con.sock; r = con.getresponse()
        if r.status != 200: raise NaoDeu(f"o serviço de IA respondeu {r.status}")
        while True:
            linha = r.readline(1_000_000)
            if not linha or parado.is_set(): break
            if time.monotonic() - comeco > (MAX_SEG_IA if vivo else sem_sinal): raise NaoDeu("o modelo demorou demais")
            if not linha.startswith(b"data:"): continue
            dado = linha[5:].strip()
            if dado == b"[DONE]": break
            try: d = json.loads(dado)
            except ValueError: continue
            if d.get("error"): raise NaoDeu("o serviço de IA recusou o pedido")
            for esc in d.get("choices") or []:
                if not vivo: vivo = True; tomada.settimeout(SILENCIO_IA)
                delta = esc.get("delta") or {}
                if isinstance(delta.get("content"), str) and delta["content"]: falou = True; manda_trecho(delta["content"])
                for c in delta.get("tool_calls") or []:
                    a = chamadas.setdefault(c.get("index", 0), {"nome": "", "args": ""}); f = c.get("function") or {}
                    a["nome"] = a["nome"] or f.get("name") or ""; a["args"] += f.get("arguments") or ""
    except (OSError, http.client.HTTPException) as e: raise NaoDeu(f"falha na conexão com o serviço de IA ({type(e).__name__})") from None
    finally: con.close()
    if not falou and not chamadas and not parado.is_set(): raise NaoDeu("o modelo devolveu uma resposta vazia")
    return {"chamadas": [chamadas[i] for i in sorted(chamadas)][:10]}

def poe_na_fila(nome, texto):
    tmp = FILA / (nome + ".novo"); tmp.write_text(texto, encoding="utf-8"); os.chmod(tmp, 0o660); os.replace(tmp, FILA / nome)

def tarefa(texto):
    if not isinstance(texto, str) or not texto.strip(): raise NaoDeu("tarefa vazia")
    ident = time.strftime("%Y%m%d%H%M%S") + f"{time.time_ns() // 1_000_000 % 1000:03d}"
    poe_na_fila(ident + ".json", json.dumps({"id": ident, "texto": texto.strip()[:1000]}, ensure_ascii=False)); return ident

class Acompanha:
    """Segue os eventos do agente para saber o que ele faz e quando termina."""
    def __init__(self): self.f, self.ino, self.resto, self.situacao, self.texto, self.desde = None, None, b"", "aguardando", "", time.time()
    def olha(self):
        """Atualiza a situação e devolve as tarefas que terminaram desde a última vez."""
        fins = []
        try: ino = EVENTOS.stat().st_ino
        except OSError: return fins
        if ino != self.ino:
            if self.f: self.f.close()
            try: self.f = open(EVENTOS, "rb")
            except OSError: self.ino = None; return fins
            self.ino, self.resto = ino, b""
        *linhas, self.resto = (self.resto + self.f.read(4_000_000)).split(b"\n")
        for l in linhas:
            try: e = json.loads(l); t, h = e["t"], float(e.get("h", 0))
            except (ValueError, KeyError, TypeError): continue
            if t == "espera": self.situacao, self.texto = "sem_chave" if e.get("v") == "sem_chave" else "aguardando", ""
            elif t == "tarefa": self.situacao, self.texto = "trabalhando", str(e.get("v", ""))
            elif t == "fim":
                # Ao reiniciar, o arquivo ainda tem o fim da tarefa anterior, que já foi avisado.
                if h >= self.desde: fins.append({"t": "fim", "fim": e.get("fim"), "tarefa": self.texto[:250], "resposta": str(e.get("v", ""))[:1000], "segundos": e.get("seg"), "tokens": e.get("tokens")})
                self.situacao, self.texto = "aguardando", ""
        return fins

class Ligacao:
    """Uma conexão provada, até cair."""
    def __init__(self, central, ws, canal):
        self.c, self.ws, self.canal, self.viva = central, ws, canal, True
        self.parados, self.vagas = {}, threading.BoundedSemaphore(MAX_JUNTOS)
    def manda(self, msg):
        # Cifrar e enviar juntos, sob a trava: o contador precisa sair em ordem.
        with self.ws.trava: self.ws._quadro(2, self.canal.fecha(msg))
    def tenta(self, msg):
        try: self.manda(msg); return True
        except OSError: return False
    def atende(self):
        while True:
            tipo, dado = self.ws.recebe()
            if tipo != 2: raise ErroProtocolo("mensagem sem cifra")
            m = self.canal.abre(dado); t = m.get("t")
            if t == "casa": self.c.recebe_casa(m)
            elif t == "feito":
                if m.get("ok") is not True: self.c.avisa_erro(str(m.get("erro", ""))[:150])
            elif t == "parar":
                if p := self.parados.get(m.get("id")): p.set()
            elif t == "pedido":
                pid = m.get("id")
                if not self.vagas.acquire(blocking=False): self.tenta({"t": "resposta", "id": pid, "ok": False, "erro": "há pedidos demais ao mesmo tempo"}); continue
                p = self.parados[pid] = threading.Event()
                threading.Thread(target=self.faz, args=(pid, m.get("c"), m.get("v"), p), daemon=True).start()
    def faz(self, pid, comando, valor, parado):
        try:
            try: r = {"ok": True, "valor": self.executa(pid, comando, valor, parado)}
            except NaoDeu as e: r = {"ok": False, "erro": str(e)}
            except Exception as e:
                # Só o tipo: o texto do erro pode trazer conteúdo de fora.
                print("pedido", comando, "falhou:", type(e).__name__, flush=True); r = {"ok": False, "erro": f"erro interno ({type(e).__name__})"}
            if self.viva and not parado.is_set(): self.tenta({"t": "resposta", "id": pid, **r})
        finally: self.parados.pop(pid, None); self.vagas.release()
    def executa(self, pid, comando, v, parado):
        if comando == "ia":
            self.c.conversa(1)
            try: return pensa(v, parado, lambda x: self.manda({"t": "pedaco", "id": pid, "x": x}))
            finally: self.c.conversa(-1)
        if comando == "pagina":
            try: return agente.ler_pagina(str(v))[:12_000]
            except ValueError: raise NaoDeu("este endereço não pode ser aberto") from None
            except (OSError, http.client.HTTPException): raise NaoDeu("a página não respondeu") from None
        if comando == "tarefa": return tarefa(v)
        if comando == "cancelar":
            if self.c.eventos.situacao != "trabalhando": raise NaoDeu("não há tarefa em andamento")
            return (FILA / "cancelar").touch()
        if comando == "modelo":
            if v not in le_json(LISTA, {}).get("modelos", []): raise NaoDeu("modelo fora da lista")
            return poe_na_fila("modelo", v)
        if comando == "aviso":
            if not isinstance(v, dict): raise NaoDeu("aviso inválido")
            return grava(RUN / "aviso.json", {"h": time.time(), "titulo": str(v.get("titulo", ""))[:80], "texto": str(v.get("texto", ""))[:400]})
        if comando == "tv":
            try: return cec.mostra()
            except cec.SemTv as e: raise NaoDeu(str(e)) from None
        if comando == "tela": return grava(RUN / "tela.json", {"h": time.time(), "ligada": v is True})
        raise NaoDeu("comando desconhecido")

def ceu(c):
    """O que o cenário da tela precisa: tempo e posição do sol, com cada valor dentro da faixa."""
    num = lambda v, a, b: round(min(b, max(a, v)), 3) if type(v) in (int, float) and v == v else None
    alt = num(c.get("alt"), -90, 90)
    if alt is None: return {}
    return {"c": str(c.get("c", ""))[:20], "alt": alt, "p": num(c.get("p"), 0, 1), "sobe": c.get("sobe") is True, "sul": c.get("sul") is True}

class Central:
    def __init__(self):
        self.seg = segredo(); self.chave = chave_de(self.seg); self.pareada = (GUARDA / "pareada").exists()
        self.lig, self.eventos, self.casa, self.tela = None, Acompanha(), {"permitido": False, "itens": []}, True
        self.fins, self.pareou, self.erro, self.ultimo, self.falando = [], 0, None, None, 0; self.trava = threading.Lock()
    def publica(self, estado, motivo=""):
        """O que a tela mostra na página Casa. O código só aparece enquanto falta parear."""
        d = {"estado": estado, "motivo": motivo, **(self.casa if estado == "conectado" else {"permitido": False, "itens": []}), "erro": self.erro, "falando": self.falando > 0}
        if estado == "aguardando": d["codigo"] = codigo_de(self.seg)
        with self.trava:
            if d != self.ultimo: self.ultimo = d; grava(RUN / "casa.json", d)
    def recebe_casa(self, m):
        itens = [{"e": str(i["e"])[:120], "n": str(i.get("n", ""))[:80], "a": str(i.get("a", ""))[:40], "s": str(i.get("s", ""))[:30], "l": i.get("l") is True,
                  "v": i["v"] if type(i.get("v")) is int else None} for i in m.get("itens", [])[:60] if isinstance(i, dict) and "e" in i]
        c = m.get("clima"); clima = {"t": c["t"], "s": str(c.get("s", ""))[:30], **ceu(c)} if isinstance(c, dict) and type(c.get("t")) is int else None
        self.casa = {"permitido": m.get("permitido") is True, "itens": itens, "clima": clima, "voz": m["voz"] if isinstance(m.get("voz"), bool) else None}; self.publica("conectado")
    def conversa(self, passo):
        """Conta as conversas em andamento, para a tela mostrar que o Guará está respondendo."""
        with self.trava: self.falando += passo
        if self.lig: self.publica("conectado")
    def avisa_erro(self, texto): self.erro = {"h": time.time(), "texto": texto}; self.publica("conectado" if self.lig else "sem_contato")

    def info(self): return {"t": "info", "info": {"guara": identidade(), "placa": placa(), "versao": VERSAO, "modelos": [m for m in le_json(LISTA, {}).get("modelos", []) if isinstance(m, str)][:300]}}
    def estado(self):
        try: temp = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) // 1000
        except (OSError, ValueError): temp = None
        return {"t": "estado", "situacao": self.eventos.situacao, "tarefa": self.eventos.texto[:250], "modelo": agente.modelo(), "temperatura": temp, "tela": self.tela, "rede": rede(), "disco": disco(), "parados": parados()}
    def relata(self):
        """Manda o que mudou. A temperatura oscila sozinha, então espera o próximo envio de minuto em minuto."""
        antes, quando, info = None, 0, None
        while True:
            time.sleep(1); self.fins = (self.fins + self.eventos.olha())[-5:]; lig = self.lig
            if not lig: antes = None; continue
            novo = self.estado(); fixo = {k: v for k, v in novo.items() if k != "temperatura"}
            if (id(lig), fixo) != antes or time.monotonic() - quando > 60:
                if lig.tenta(novo): antes, quando = (id(lig), fixo), time.monotonic()
            i = self.info()
            if i != info and lig.tenta(i): info = i
            while self.fins and lig.tenta(self.fins[0]): self.fins.pop(0)
    def ouve_tela(self):
        """Toques do controle na página Casa. O endereço só existe para a tela; o agente não tem acesso."""
        arq = RUN / "tela.sock"; arq.unlink(missing_ok=True)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); s.bind(str(arq)); os.chmod(arq, 0o660)
        while True:
            try: d = json.loads(s.recv(4000))
            except (OSError, ValueError): continue
            if not isinstance(d, dict): continue
            if isinstance(d.get("tela"), bool): self.tela = d["tela"]
            if d.get("c") in ("ok", "nivel", "apagar", "voz"):
                lig = self.lig
                if not lig or not lig.tenta({"t": "acionar", "e": str(d.get("e", ""))[:120], "c": d["c"], "v": d.get("v")}): self.avisa_erro("Sem contato com o Home Assistant")

    def conecta(self):
        ws = Ws(HA, CAMINHO)
        try:
            n = os.urandom(16); ws.texto({"v": 1, "id": _hmac(self.chave, b"id").hex()[:32], "n": b64(n)})
            tipo, dado = ws.recebe()
            try: d = json.loads(dado) if tipo == 1 else None
            except ValueError: d = None
            if not isinstance(d, dict): raise ErroProtocolo("abertura inválida")
            ap = Aperto(self.chave, n, de_b64(d.get("n"), 16))
            # A TV box também confere o Home Assistant, para não obedecer a um impostor na rede.
            if not hmac.compare_digest(ap.deriva("ha"), de_b64(d.get("p"), 32)): raise ErroProtocolo("o Home Assistant não provou a chave")
            ws.texto({"p": b64(ap.deriva("tv"))}); lig = Ligacao(self, ws, Canal(ap)); lig.manda(self.info())
            try:
                tipo, dado = ws.recebe()
                # A primeira mensagem prova que o plugin aceitou; no pareamento ele fecha aqui.
                if tipo != 2: raise ErroProtocolo("mensagem sem cifra")
                m = lig.canal.abre(dado)
                if m.get("t") == "casa": self.recebe_casa(m)
                if not self.pareada: (GUARDA / "pareada").touch(); self.pareada = True
                self.lig = lig; self.erro = None; print("conectado ao Home Assistant", flush=True); self.publica("conectado")
                lig.atende()
            finally:
                self.lig, lig.viva = None, False
                for p in list(lig.parados.values()): p.set()
        finally: ws.solta()

    def roda(self):
        threading.Thread(target=self.relata, daemon=True).start(); threading.Thread(target=self.ouve_tela, daemon=True).start()
        self.publica("sem_contato" if self.pareada else "aguardando"); espera, dito = 5, None
        while True:
            inicio = time.monotonic(); estado, motivo = "sem_contato" if self.pareada else "aguardando", ""
            try: self.conecta()
            except Fechada as e:
                if e.codigo == FECHA_PAREADO: self.pareou = time.monotonic(); (GUARDA / "pareada").touch(); self.pareada = True; estado = "pareado"
                elif e.codigo == FECHA_DESCONHECIDO: estado = "pareado" if self.pareou and time.monotonic() - self.pareou < 600 else "aguardando"
                else: motivo = "o Home Assistant encerrou a conexão"
            except Recusada as e: motivo = "o plugin ainda não está no Home Assistant" if str(e) == "404" else f"o Home Assistant respondeu {e}"
            except ErroProtocolo as e: motivo = f"conexão recusada: {e}"
            except OSError: motivo = "o Home Assistant não responde"
            self.publica(estado, motivo)
            if (estado, motivo) != dito: dito = (estado, motivo); print(estado, motivo, flush=True)
            espera = 5 if estado in ("aguardando", "pareado") or time.monotonic() - inicio > 60 else min(30, espera + 5)
            time.sleep(espera)

if __name__ == "__main__":
    os.umask(0o007); Central().roda()
