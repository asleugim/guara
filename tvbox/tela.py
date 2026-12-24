#!/usr/bin/env python3
"""Tela do Guará: desenha direto no framebuffer, sem ambiente gráfico."""
import fcntl, json, math, mmap, os, re, signal, socket, struct, sys, time
from collections import deque
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).parent))
from lobo import Lobo, cenario, desenha
from controle import Entrada
from paineis import LISTA as MODELOS, Paineis, pendrives

EVENTOS = Path("/run/guara/eventos.jsonl")
BUFFER, SAIDA = Path("/dev/fb0"), Path("/sys/class/graphics/fb0")
VT = "tty7"
KDSETMODE, KD_TEXT, KD_GRAPHICS = 0x4B3A, 0, 1

NOITE, PAINEL, LINHA = (9, 17, 20), (14, 25, 29), (36, 54, 59)
LUAR, NEVOA, SOMBRA = (226, 233, 224), (150, 170, 171), (104, 127, 131)
AMBAR, MUSGO, BRASA, CEU = (244, 180, 64), (138, 188, 140), (236, 92, 84), (124, 184, 200)

P = "/usr/share/fonts/truetype/ibm-plex/IBMPlex"
def fonte(nome, tam): return ImageFont.truetype(f"{P}{nome}.ttf", tam)
MARCA, ESTADO, TITULO = fonte("SansCondensed-Bold", 88), fonte("SansCondensed-SemiBold", 32), fonte("SansCondensed-SemiBold", 34)
CORPO, ROTULO, RELOGIO = fonte("SansCondensed-Regular", 25), fonte("SansCondensed-Regular", 23), fonte("SansCondensed-SemiBold", 250)
HORA, DATA = fonte("SansCondensed-Medium", 34), fonte("SansCondensed-Regular", 40)
CODIGO, GRAUS, SITUACAO = fonte("Mono-SemiBold", 44), fonte("SansCondensed-SemiBold", 110), fonte("SansCondensed-Regular", 30)
MONO, MONOI, MONOB = fonte("Mono-Regular", 21), fonte("Mono-Italic", 21), fonte("Mono-SemiBold", 21)

L, A = 1600, 900
ESQ = (72, 48, 440, 852)
DIR = (500, 48, 1528, 852)
ALT, LARG_COL = 29, MONO.getlength("0")
COLUNAS = int((DIR[2] - DIR[0]) / LARG_COL)
TOPO_FLUXO = DIR[1] + 124
LINHAS = (DIR[3] - TOPO_FLUXO) // ALT
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
REALCE = re.compile(r"(?P<c>//.*$|/\*.*?(?:\*/|$)|<!--.*?(?:-->|$)|^\s*#(?![0-9a-fA-F]{3}).*$)|(?P<s>\"[^\"]*\"?|'[^']*'?)|(?P<k></?[a-zA-Z][\w-]*|\b(?:const|let|var|function|return|if|else|for|while|def|class|import|from|new|async|await|true|false|None|True|False)\b)|(?P<n>#[0-9a-fA-F]{3,8}\b|\b\d[\d.]*\w*)")
COR_REALCE = {"c": SOMBRA, "s": AMBAR, "k": CEU, "n": MUSGO}

def limpa(s): return "".join(c if c.isprintable() else " " for c in s.replace("\t", "  "))

def endereco(iface):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: return socket.inet_ntoa(fcntl.ioctl(s, 0x8915, struct.pack("256s", iface.encode()[:15]))[20:24])
    except OSError: return "–"
    finally: s.close()

def quebra(texto, fnt, larg, maximo):
    linhas, atual = [], ""
    for p in limpa(texto).split():
        while fnt.getlength(p) > larg:
            n = len(p)
            while n > 1 and fnt.getlength(p[:n]) > larg: n -= 1
            if atual: linhas.append(atual); atual = ""
            linhas.append(p[:n]); p = p[n:]
        t = (atual + " " + p).strip()
        if fnt.getlength(t) <= larg: atual = t
        else: linhas.append(atual); atual = p
    if atual: linhas.append(atual)
    if len(linhas) > maximo:
        u = linhas[maximo - 1]
        while u and fnt.getlength(u + "…") > larg: u = u[:-1]
        linhas = linhas[:maximo - 1] + [u.rstrip() + "…"]
    return linhas

class Fluxo:
    """Linhas do lado direito. Cada linha pronta vira imagem uma vez só: a rolagem não redesenha texto."""
    def __init__(self): self.prontas, self.tipo, self.buf, self.n = deque(maxlen=LINHAS), None, "", 0
    def tira(self, tipo, texto, num=None):
        im = Image.new("RGB", (DIR[2] - DIR[0], ALT), NOITE); d = ImageDraw.Draw(im)
        if tipo == "codigo":
            if num: d.text((4 * LARG_COL, 1), str(num), font=MONO, fill=SOMBRA, anchor="ra")
            x0, i = 6 * LARG_COL, 0
            for m in REALCE.finditer(texto):
                if m.start() > i: d.text((x0 + i * LARG_COL, 1), texto[i:m.start()], font=MONO, fill=LUAR)
                d.text((x0 + m.start() * LARG_COL, 1), m.group(), font=MONO, fill=COR_REALCE[m.lastgroup]); i = m.end()
            if i < len(texto): d.text((x0 + i * LARG_COL, 1), texto[i:], font=MONO, fill=LUAR)
        elif tipo == "arquivo":
            d.rectangle((0, 0, im.width, ALT - 1), fill=PAINEL); d.text((12, 1), texto, font=MONOB, fill=AMBAR)
        elif tipo == "acao": d.rectangle((0, 8, 5, ALT - 9), fill=MUSGO); d.text((20, 1), texto, font=MONO, fill=MUSGO)
        elif tipo == "erro": d.rectangle((0, 8, 5, ALT - 9), fill=BRASA); d.text((20, 1), texto, font=MONO, fill=BRASA)
        elif tipo == "pensa": d.text((0, 1), texto, font=MONOI, fill=NEVOA)
        else: d.text((0, 1), texto, font=MONO, fill=LUAR)
        return im
    def larg(self): return COLUNAS - {"codigo": 6, "acao": 2, "erro": 2, "arquivo": 2}.get(self.tipo, 0)
    def fatias(self, s):
        lg, s = self.larg(), limpa(s)
        out = []
        while len(s) > lg:
            c = s.rfind(" ", lg // 2, lg + 1); c = c if c > 0 else lg
            out.append(s[:c]); s = s[c:].lstrip() if self.tipo != "codigo" else "    " + s[c:].lstrip()
        return out + [s]
    def fecha(self, s):
        self.n += 1
        for i, p in enumerate(self.fatias(s)): self.prontas.append(self.tira(self.tipo, p, self.n if self.tipo == "codigo" and i == 0 else None))
    def termina(self):
        if self.buf.strip(): self.fecha(self.buf)
        self.buf = ""
    def poe(self, tipo, texto):
        if tipo != self.tipo:
            self.termina()
            if self.prontas and not (tipo == "codigo" and self.tipo == "arquivo"): self.prontas.append(self.tira("fala", ""))
            self.tipo, self.n = tipo, 0
        self.buf += texto
        *cheias, self.buf = self.buf.split("\n")
        for c in cheias[-LINHAS * 2:] if tipo != "codigo" else cheias: self.fecha(c)
    def bloco(self, tipo, texto): self.poe(tipo, texto); self.termina()
    def visiveis(self):
        v = list(self.prontas)
        if self.buf:
            fs = self.fatias(self.buf)[-LINHAS:]
            v += [self.tira(self.tipo, p, self.n + 1 if self.tipo == "codigo" and i == 0 else None) for i, p in enumerate(fs)]
        return v[-LINHAS:]

class Tela:
    LINHAS_DETALHE, LINHAS_MODELOS = 20, 12
    def __init__(self):
        self.passo = int((SAIDA / "stride").read_text()); bits = int((SAIDA / "bits_per_pixel").read_text())
        self.larg, self.alt = map(int, (SAIDA / "virtual_size").read_text().split(","))
        if self.larg < L or self.alt < A or bits != 32: sys.exit(f"A imagem precisa de {L}x{A} ou mais, com 32 bits por ponto; a saída está em {self.larg}x{self.alt}, com {bits}.")
        # Em uma saída maior, o desenho fica no centro.
        self.margem = (self.larg - L) // 2, (self.alt - A) // 2
        self.fd = os.open(BUFFER, os.O_RDWR); self.mm = mmap.mmap(self.fd, self.passo * self.alt)
        self.im = Image.new("RGB", (L, A), NOITE); self.d = ImageDraw.Draw(self.im)
        self.desl, self.antes, self.eventos, self.ino, self.pose, self.dados = (0, 0), {}, None, None, None, None
        self.usb, self.modo, self.maquina, self.nome_modelo = None, None, [], ""
        self.em_uso, self.lista_h = None, 0
        self.lobo, self.roupa, self.contato, self.ritmo = Lobo(), "natural", None, 1; self.cena = self.fundo = None
        self.p = Paineis(self); self.zera()
    def zera(self):
        self.estado, self.tarefa, self.fluxo = "espera", "", Fluxo()
        self.passo_n = self.tokens = 0; self.inicio = self.fim_h = None; self.seg = 0; self.sujo = True
    def mostra(self, caixa):
        """Só copia para a TV a região que mudou de fato."""
        x0, y0, x1, y1 = caixa
        dado = self.im.crop(caixa).tobytes("raw", "BGRX")
        if self.antes.get(caixa) == dado: return
        self.antes[caixa] = dado
        n, dx, dy = (x1 - x0) * 4, self.desl[0] + self.margem[0], self.desl[1] + self.margem[1]
        for i in range(y1 - y0):
            o = (y0 + dy + i) * self.passo + (x0 + dx) * 4
            self.mm[o:o + n] = dado[i * n:(i + 1) * n]
    def tudo_de_novo(self):
        self.antes.clear(); self.mm[:] = (bytes((NOITE[2], NOITE[1], NOITE[0], 0)) * self.larg).ljust(self.passo, b"\0") * self.alt; self.sujo = True

    def le_eventos(self):
        try: st = EVENTOS.stat()
        except FileNotFoundError: return
        if st.st_ino != self.ino:
            if self.eventos: self.eventos.close()
            self.eventos, self.ino, self.resto = open(EVENTOS, "rb"), st.st_ino, b""
            self.zera()
        # Teto por ciclo: uma rajada grande não pode congelar o relógio nem os olhos.
        dado = self.resto + self.eventos.read(60_000)
        *linhas, self.resto = dado.split(b"\n")
        for l in linhas:
            try: self.evento(json.loads(l))
            except (ValueError, KeyError): pass
    def evento(self, e):
        t, v = e["t"], e.get("v", ""); self.sujo = True
        if t == "espera": self.estado = v or "espera"
        elif t == "tarefa":
            if self.p.vista != "casa": self.p.vista = None
            self.tarefa, self.inicio, self.estado, self.em_uso = v, e["h"], "pensando", e.get("modelo")
        elif t == "passo": self.passo_n, self.estado = v, "pensando"
        elif t == "tokens": self.tokens = v
        elif t == "pensa": self.estado = "pensando"; self.fluxo.poe("pensa", v)
        elif t == "fala": self.estado = "respondendo"; self.fluxo.poe("fala", v)
        elif t == "arquivo": self.estado = "escrevendo"; self.fluxo.bloco("arquivo", v)
        elif t == "codigo": self.estado = "escrevendo"; self.fluxo.poe("codigo", v)
        elif t == "acao": self.estado = "pesquisando" if v.startswith("Lendo") else self.estado; self.fluxo.bloco("acao", v); self.em_uso = e.get("modelo") or self.em_uso
        elif t == "fim":
            self.estado, self.seg, self.tokens, self.fim_h = e.get("fim", "pronta"), e.get("seg", 0), e.get("tokens", 0), e["h"]
            # Ao ligar, o arquivo ainda traz o fim da última tarefa: só os recentes merecem festa.
            if time.time() - self.fim_h < 10: self.lobo.reage({"pronta": "danca", "cancelada": "curioso"}.get(self.estado, "triste"), time.time())
            if self.estado == "pronta": self.fluxo.termina()
            else: self.fluxo.bloco("erro", v)

    def visto(self):
        """No relógio, uma tarefa que já acabou não aparece mais como estado atual."""
        parado = self.modo == "repouso" and (self.fim_h or self.estado == "espera")
        # Conversa vinda do Home Assistant: aqui só o lobinho reage, o texto fica no celular.
        return ("respondendo" if self.p.casa.d.get("falando") else "espera") if parado else self.estado
    def mascote(self, agora):
        """Desenha o lobo no cenário e devolve quanto falta para o próximo movimento."""
        q, ox, oy = 12, ESQ[0], ESQ[1] - 24; caixa = (ox, oy, ox + 30 * q, oy + 29 * q); h = time.localtime(agora); hora = h.tm_hour + h.tm_min / 60
        clima = self.p.casa.d.get("clima") or {}
        # Sem notícia do Home Assistant, o sol segue o relógio, com o dia das 6 às 18.
        z = {"c": "", "alt": 60 * math.sin((hora - 6) / 12 * math.pi), "p": (hora - 6) / 12 if 6 <= hora < 18 else None, "sobe": hora < 12, "sul": True, **{k: clima[k] for k in ("c", "alt", "p", "sobe", "sul") if "alt" in clima}, "hora": hora, "mes": h.tm_mon}
        p, ms, espera = self.lobo.quadro(agora, self.visto(), z["c"]); self.roupa = p["roupa"]
        cena = (int(agora / self.ritmo), repr({**z, "hora": int(hora * 12)})); pose = (repr(p), ms // 130 if p["solta"] else 0, cena)
        espera = min(espera, self.ritmo)
        if caixa in self.antes and self.pose == pose: return espera
        self.pose = pose
        if self.cena != cena:
            # Um ponto por célula e a ampliação no fim: bem menos trabalho para a TV box do que centenas de retângulos grandes.
            self.cena = cena; rets, _, self.ritmo = cenario(30, 29, 5, agora, z, 13); mini = Image.new("RGB", (30, 29)); pinta = ImageDraw.Draw(mini)
            for x, y, w, a, cor in rets: pinta.rectangle((x, y, x + w - 1, y + a - 1), fill=tuple(cor))
            self.fundo = mini.resize((30 * q, 29 * q), Image.NEAREST)
        self.im.paste(self.fundo, (ox, oy))
        desenha(self.d, ox + q, oy + 2 * q, q, p, ms, 29, 27); self.mostra(caixa); return espera

    def lateral(self, agora):
        x, y = ESQ[0], ESQ[1] + 336
        caixa = (x, y, ESQ[2], ESQ[3]); d = self.d
        s = 0 if not self.inicio else self.seg if self.fim_h else max(0, int(agora - self.inicio))
        dados = (self.visto(), self.passo_n, self.tokens, s, tuple(self.maquina), self.nome_modelo, self.modo)
        if caixa in self.antes and self.dados == dados: return
        self.dados = dados; d.rectangle(caixa, fill=NOITE)
        d.text((x - 3, y + 78), "Guará", font=MARCA, fill=LUAR, anchor="ls")
        nome, cor = {"espera": ("Pronto", NEVOA), "sem_chave": ("Falta a chave", BRASA), "pensando": ("Pensando", AMBAR),
                     "escrevendo": ("Escrevendo", AMBAR), "respondendo": ("Respondendo", AMBAR), "pesquisando": ("Pesquisando", AMBAR),
                     "pronta": ("Tarefa pronta", MUSGO), "erro": ("Não deu certo", BRASA), "cancelada": ("Cancelada", NEVOA)}.get(self.visto(), ("", NEVOA))
        d.text((x, y + 128), nome, font=ESTADO, fill=cor, anchor="ls")
        itens = []
        if self.inicio and self.modo == "trabalho":
            itens = [("Passo", str(self.passo_n)), ("Tempo", f"{s // 60}:{s % 60:02d}"), ("Tokens", f"{self.tokens:,}".replace(",", ".") if self.tokens else "–")]
        itens += self.maquina
        if len(itens) > 7: itens = itens[1:]
        yy = ESQ[3] - 34 * len(itens) - 40
        d.line((x, yy - 18, ESQ[2], yy - 18), fill=LINHA, width=2)
        for r, v in itens:
            d.text((x, yy + 20), r, font=ROTULO, fill=NEVOA, anchor="ls"); d.text((ESQ[2], yy + 20), v, font=ROTULO, fill=LUAR, anchor="rs"); yy += 34
        d.text((x, ESQ[3] - 8), quebra(self.nome_modelo, ROTULO, ESQ[2] - x, 1)[0], font=ROTULO, fill=NEVOA, anchor="ls")
        self.mostra(caixa)

    def mede(self):
        le = lambda a: Path(a).read_text()
        try: temp = f"{int(le('/sys/class/thermal/thermal_zone0/temp')) // 1000} °C"
        except (OSError, ValueError): temp = "–"
        m = {l.split(":")[0]: int(l.split()[1]) for l in le("/proc/meminfo").splitlines()[:5]}
        # A rede em uso é a rota padrão de menor métrica: cabo 100, Wi-Fi 600.
        rotas = sorted((int(c[6]), c[0]) for c in (l.split() for l in le("/proc/net/route").splitlines()[1:]) if c[1] == "00000000")
        self.maquina = [("Temperatura", temp), ("Memória livre", f"{m['MemAvailable'] // 1024} MB")]
        if rotas:
            iface = rotas[0][1]
            self.maquina += [("Rede", "Wi-Fi" if iface.startswith("w") else "cabo"), ("Endereço", endereco(iface))]
        else: self.maquina += [("Rede", "sem conexão")]
        usb = pendrives()
        if usb: self.maquina += [("Pendrive", f"{usb[0][1] / 1e9:.1f} GB livres".replace(".", ",") if usb[0][2] else "só leitura")]
        if self.usb is not None and len(usb) != self.usb: self.lobo.reage("curioso", time.time()); self.p.aviso("Pendrive conectado" if len(usb) > self.usb else "Pendrive retirado")
        self.usb = len(usb)

    def dispensa(self):
        """Volta ao relógio sem esperar os 15 minutos depois de uma tarefa."""
        if self.fim_h: self.fim_h = 1
    def linhas_texto(self, s):
        out = []
        for p in s.split("\n"): out += quebra(p, CORPO, DIR[2] - DIR[0], 400) or [""]
        return out
    def linhas_codigo(self, s):
        out = []
        for l in s.split("\n")[:5000]:
            l = limpa(l); out += [l[i:i + COLUNAS] for i in range(0, max(1, len(l)), COLUNAS)]
        return out
    def rodape(self, dica):
        d, (x0, y0, x1, y1) = self.d, DIR; tem = time.time() < self.p.aviso_ate
        d.text((x0, y1 - 8), self.p.aviso_txt if tem else dica, font=ROTULO, fill=AMBAR if tem else NEVOA, anchor="ls")
    def linha_escolha(self, y, texto, marcada, cor=None, direita=""):
        d, (x0, y0, x1, y1) = self.d, DIR
        if marcada: d.rectangle((x0, y - 32, x1, y + 12), fill=PAINEL); d.rectangle((x0, y - 32, x0 + 5, y + 12), fill=AMBAR)
        if cor: d.rectangle((x0 + 20, y - 17, x0 + 29, y - 8), fill=cor)
        d.text((x0 + (46 if cor else 20), y), quebra(texto, CORPO, x1 - x0 - 220, 1)[0], font=CORPO, fill=LUAR, anchor="ls")
        if direita: d.text((x1 - 12, y), direita, font=CORPO, fill=NEVOA, anchor="rs")

    def situacoes(self):
        """As linhas da tela inicial: (nome, situação, cor)."""
        c, d = self.p.casa, self.p.casa.d; estado, l = d.get("estado"), c.itens(); motivo = d.get("motivo") or ""
        if estado == "conectado": out = [("Home Assistant", "conectado", MUSGO)]
        elif estado == "aguardando": out = [("Home Assistant", "falta conectar, a seta direita mostra o código", AMBAR)]
        elif estado == "pareado": out = [("Home Assistant", "código aceito, falta escolher os aparelhos", AMBAR)]
        else: out = [("Home Assistant", "sem contato" + (f", {motivo}" if motivo else ""), BRASA)]
        if estado == "conectado":
            if not d.get("permitido"): out.append(("Controle da casa", "desligado no Home Assistant", NEVOA))
            else:
                out.append(("Controle da casa", f"{len(l)} {'aparelho liberado' if len(l) == 1 else 'aparelhos liberados'}" if l else "nenhum aparelho liberado", MUSGO if l else NEVOA))
                on = [i["n"] for i in l if i["l"]]
                out.append(("Ligados agora", ", ".join(on) if on else "nada ligado", AMBAR if on else NEVOA))
        if self.estado == "sem_chave": out.append(("Inteligência", "falta guardar a chave do modelo", BRASA))
        else:
            _, erro = self.p.lista(); out.append(("Inteligência", "o serviço não respondeu" if erro else "pronta", BRASA if erro else MUSGO))
        return out
    def repouso(self, agora):
        d, (x0, y0, x1, y1), h = self.d, DIR, time.localtime(agora)
        d.rectangle(DIR, fill=NOITE)
        hora = time.strftime("%H:%M", h)
        d.text((x0 - RELOGIO.getbbox(hora, anchor="ls")[0], y0 + 206), hora, font=RELOGIO, fill=LUAR, anchor="ls")
        d.text((x0, y0 + 278), f"{DIAS[h.tm_wday]}, {h.tm_mday} de {MESES[h.tm_mon - 1]}", font=DATA, fill=NEVOA, anchor="ls")
        clima = self.p.casa.d.get("clima")
        if clima:
            d.text((x1, y0 + 206), f"{clima['t']}°", font=GRAUS, fill=LUAR, anchor="rs"); d.text((x1, y0 + 278), clima["s"], font=DATA, fill=NEVOA, anchor="rs")
        y = y0 + 336; d.line((x0, y, x1, y), fill=LINHA, width=2); y += 58
        for nome, valor, cor in self.situacoes():
            d.rectangle((x0, y - 18, x0 + 11, y - 7), fill=cor); d.text((x0 + 32, y), nome, font=SITUACAO, fill=NEVOA, anchor="ls")
            linhas = quebra(valor, SITUACAO, x1 - x0 - 300, 3)
            for k, t in enumerate(linhas): d.text((x0 + 300, y + 38 * k), t, font=SITUACAO, fill=LUAR, anchor="ls")
            y += 38 * (len(linhas) - 1) + 60
        self.rodape("Direita mostra a casa, Menu troca o modelo, Mudo liga a voz, 1 a 9 brincam comigo"); self.mostra(DIR)

    def detalhe(self, agora):
        d, (x0, y0, x1, y1), p = self.d, DIR, self.p; h = p.aberta
        d.rectangle(DIR, fill=NOITE)
        d.text((x1, y0 + 32), time.strftime("%d/%m %H:%M", time.localtime(h["h"])), font=CORPO, fill=NEVOA, anchor="rs")
        d.text((x0, y0 + 32), quebra(h["texto"], TITULO, x1 - x0 - 190, 1)[0], font=TITULO, fill=LUAR, anchor="ls")
        x = x0
        for i, a in enumerate(p.abas):
            larg = ROTULO.getlength(a) + 32
            if x + larg > x1: break
            if i == p.aba: d.rectangle((x, y0 + 60, x + larg, y0 + 104), fill=PAINEL); d.rectangle((x, y0 + 100, x + larg, y0 + 104), fill=AMBAR)
            d.text((x + 16, y0 + 90), a, font=ROTULO, fill=LUAR if i == p.aba else NEVOA, anchor="ls"); x += larg + 8
        for i, l in enumerate(p.linhas[p.rolo:p.rolo + self.LINHAS_DETALHE]): d.text((x0, y0 + 148 + i * 31), l, font=CORPO if p.texto_puro() else MONO, fill=LUAR, anchor="ls")
        n = len(p.linhas); mais = f"  ·  {min(n, p.rolo + self.LINHAS_DETALHE)} de {n} linhas" if n > self.LINHAS_DETALHE else ""
        if p.vista == "opcoes":
            o = p.opcoes(); topo = y1 - 60 - 56 * len(o); d.rectangle((x0, topo, x1, y1), fill=NOITE); d.line((x0, topo, x1, topo), fill=LINHA, width=2)
            for i, (_, nome) in enumerate(o): self.linha_escolha(topo + 52 + 52 * i, nome, i == min(p.op, len(o) - 1))
            mais = ""
        self.rodape("Setas escolhem, OK confirma" if p.vista == "opcoes" else ("Setas rolam e trocam de arquivo, OK mostra opções" if len(p.abas) > 1 else "Setas rolam, OK mostra opções") + mais)
        self.mostra(DIR)

    def modelos(self, agora):
        d, (x0, y0, x1, y1), p = self.d, DIR, self.p; l, erro = p.lista(); atual, n = p.modelo_atual(), self.LINHAS_MODELOS
        d.rectangle(DIR, fill=NOITE); d.text((x0, y0 + 32), "Escolha o modelo", font=TITULO, fill=LUAR, anchor="ls")
        p.mi = min(p.mi, max(0, len(l) - 1)); ini = min(max(0, p.mi - n // 2), max(0, len(l) - n))
        conta = f"{p.mi + 1} de {len(l)}" if l else ""
        d.text((x1, y0 + 32), f"“{p.filtro}”  {conta}" if p.filtro else conta, font=CORPO, fill=AMBAR if p.filtro else NEVOA, anchor="rs")
        d.line((x0, y0 + 56, x1, y0 + 56), fill=LINHA, width=2)
        if not l:
            m = "Nenhum modelo com esse nome" if p.filtro else f"Não consegui a lista: {erro}" if erro else "Buscando a lista…"
            d.text((x0, y0 + 110), quebra(m, CORPO, x1 - x0, 1)[0], font=CORPO, fill=BRASA if erro and not p.filtro else NEVOA, anchor="ls")
        for i, m in enumerate(l[ini:ini + n]): self.linha_escolha(y0 + 108 + 52 * i, m, ini + i == p.mi, direita="em uso" if m == atual else "")
        self.rodape("Setas escolhem, OK confirma, Menu atualiza a lista"); self.mostra(DIR)

    def pagina_casa(self, agora):
        d, (x0, y0, x1, y1), c = self.d, DIR, self.p.casa; l, n, estado = c.itens(), self.LINHAS_MODELOS, c.d.get("estado")
        d.rectangle(DIR, fill=NOITE); d.text((x0, y0 + 32), "Casa", font=TITULO, fill=LUAR, anchor="ls")
        if len(l) > n: d.text((x1, y0 + 32), f"{c.sel + 1} de {len(l)}", font=CORPO, fill=NEVOA, anchor="rs")
        d.line((x0, y0 + 56, x1, y0 + 56), fill=LINHA, width=2)
        def diz(*ls):
            for i, t in enumerate(ls): d.text((x0, y0 + 110 + 40 * i), t, font=CORPO, fill=LUAR if i == 0 else NEVOA, anchor="ls")
        dica = "Voltar mostra o relógio"
        if estado == "aguardando" and c.d.get("codigo"):
            diz("Conecte o Guará ao Home Assistant", "1. Abra Configurações, Dispositivos e serviços", "2. Toque em Adicionar integração e escolha Guará", "3. Digite este código:")
            d.rectangle((x0, y0 + 270, x1, y0 + 370), fill=PAINEL); d.text((x0 + 28, y0 + 337), c.d["codigo"], font=CODIGO, fill=AMBAR, anchor="ls")
            if c.d.get("motivo"): d.text((x0, y0 + 420), c.d["motivo"][0].upper() + c.d["motivo"][1:], font=CORPO, fill=NEVOA, anchor="ls")
        elif estado == "pareado": diz("Código aceito", "Escolha os aparelhos no Home Assistant para terminar")
        elif estado != "conectado": diz("Sem contato com o Home Assistant", (c.d.get("motivo") or "tentando de novo").capitalize())
        elif not c.d.get("permitido"): diz("O controle da casa está desligado", "Para voltar, ligue Permitir controle no Home Assistant")
        elif not l: diz("Nenhum aparelho liberado", "Escolha os aparelhos na integração Guará, no Home Assistant")
        else:
            ini = min(max(0, c.sel - n // 2), max(0, len(l) - n))
            for k, i in enumerate(l[ini:ini + n]):
                v = c.nivel(i); lado = i["s"] + (f", {v}%" if v is not None and i["l"] else "")
                nome = i["n"] + (f" · {i['a']}" if i["a"] and i["a"].lower() not in i["n"].lower() else "")
                self.linha_escolha(y0 + 108 + 52 * k, nome, ini + k == c.sel, AMBAR if i["l"] else LINHA, lado)
            dica = "OK liga e desliga" + (", esquerda e direita mudam o nível" if l[c.sel].get("v") is not None else "") + ", Voltar mostra o relógio"
        self.rodape(dica); self.mostra(DIR)

    def recado(self, agora):
        d, (x0, y0, x1, y1), r = self.d, DIR, self.p.recado; d.rectangle(DIR, fill=NOITE)
        d.text((x1, y0 + 32), time.strftime("%H:%M", time.localtime(agora)), font=HORA, fill=NEVOA, anchor="rs")
        d.text((x0, y0 + 32), quebra(r["titulo"] or "Aviso da casa", TITULO, x1 - x0 - 130, 1)[0], font=TITULO, fill=AMBAR, anchor="ls")
        d.line((x0, y0 + 56, x1, y0 + 56), fill=LINHA, width=2)
        for i, t in enumerate(quebra(r["texto"], DATA, x1 - x0, 10)): d.text((x0, y0 + 124 + 56 * i), t, font=DATA, fill=LUAR, anchor="ls")
        self.rodape("Qualquer botão fecha o aviso"); self.mostra(DIR)

    def cancela(self, agora):
        d, (x0, y0, x1, y1) = self.d, DIR; d.rectangle(DIR, fill=NOITE)
        d.text((x0, y0 + 32), "Cancelar a tarefa em andamento?", font=TITULO, fill=LUAR, anchor="ls")
        for i, l in enumerate(quebra(self.tarefa, CORPO, x1 - x0, 3)): d.text((x0, y0 + 84 + 34 * i), l, font=CORPO, fill=NEVOA, anchor="ls")
        self.rodape("OK cancela a tarefa, Voltar deixa continuar"); self.mostra(DIR)

    def trabalho(self, agora):
        d, (x0, y0, x1, y1) = self.d, DIR
        topo = (x0, y0, x1, TOPO_FLUXO); d.rectangle(topo, fill=NOITE)
        d.text((x1, y0 + 32), time.strftime("%H:%M", time.localtime(agora)), font=HORA, fill=NEVOA, anchor="rs")
        for i, l in enumerate(quebra(self.tarefa, TITULO, x1 - x0 - 130, 2)): d.text((x0, y0 + 32 + 42 * i), l, font=TITULO, fill=LUAR, anchor="ls")
        d.line((x0, y0 + 100, x1, y0 + 100), fill=LINHA, width=2); self.mostra(topo)
        vis = self.fluxo.visiveis()
        for i in range(LINHAS):
            c = (x0, TOPO_FLUXO + i * ALT, x1, TOPO_FLUXO + (i + 1) * ALT)
            if i < len(vis): self.im.paste(vis[i], c[:2])
            else: d.rectangle(c, fill=NOITE)
            self.mostra(c)

    def quadro(self, agora):
        """Um ciclo de desenho; devolve quanto esperar pelo próximo."""
        self.le_eventos()
        if agora - self.medida > 5: self.mede(); self.medida = agora
        # Desloca tudo alguns pontos a cada 3 min para não marcar a tela da TV.
        k = int(agora // 180) % 4; desl = [(0, 0), (6, 4), (0, 8), (-6, 4)][k]
        if desl != self.desl: self.desl = desl; self.tudo_de_novo()
        self.modo = "repouso" if not self.tarefa or (self.fim_h and agora - self.fim_h > 900) else "trabalho"
        vista = "recado" if self.p.recado else self.p.vista or self.modo
        vista = {"opcoes": "detalhe", "casa": "pagina_casa"}.get(vista, vista)
        if (vista == "trabalho") != (self.vista_antes == "trabalho"): self.tudo_de_novo()
        if vista != self.vista_antes: self.vista_antes, self.sujo = vista, True
        if self.p.aviso_ate and agora >= self.p.aviso_ate: self.p.aviso_ate, self.sujo = 0, True
        # Durante a tarefa vale o modelo que está nela, não o escolhido depois.
        self.nome_modelo = self.em_uso if self.p.rodando() and self.em_uso else self.p.modelo_atual()
        if vista == "modelos":
            try: m = MODELOS.stat().st_mtime
            except OSError: m = 0
            if m != self.lista_h: self.lista_h, self.sujo = m, True
        if self.p.casa.mudou() and vista in ("pagina_casa", "repouso"): self.sujo = True
        contato = self.p.casa.d.get("estado") == "conectado"
        if self.contato not in (None, contato): self.lobo.reage("estrelas" if contato else "triste", agora)
        self.contato = contato
        gesto = self.mascote(agora); self.lateral(agora)
        if self.sujo or self.minuto != int(agora // 60):
            self.minuto, self.sujo = int(agora // 60), False
            getattr(self, vista)(agora)
        return max(0.02, min(gesto, 0.15 if self.tarefa and not self.fim_h else 0.45) - (time.time() - agora))

    def pedidos_da_casa(self, agora):
        """Avisos e o liga e desliga da imagem que vêm do Home Assistant."""
        p, c = self.p, self.p.casa
        if r := c.novidade("aviso", 60): p.recado = {"titulo": str(r.get("titulo", "")), "texto": str(r.get("texto", "")), "ate": agora + 20}; self.lobo.reage("susto", agora); self.tudo_de_novo()
        elif p.recado and agora >= p.recado["ate"]: p.recado = None; self.tudo_de_novo()
        if (r := c.novidade("tela", 60)) and p.apagada == bool(r.get("ligada")): p.apagada = not r.get("ligada"); self.tudo_de_novo()
        e = c.d.get("erro")
        if e and e.get("h", 0) > max(c.inicio, self.erro_h): self.erro_h = e["h"]; self.lobo.reage("triste", agora); p.aviso(str(e.get("texto", "")))
        if (p.apagada, int(agora // 5)) != self.contado: self.contado = (p.apagada, int(agora // 5)); c.manda(tela=not p.apagada)

    def roda(self):
        vt = open(f"/dev/{VT}", "rb+", buffering=0); fcntl.ioctl(vt, KDSETMODE, KD_GRAPHICS)
        def sai(*_): raise SystemExit(0)
        signal.signal(signal.SIGTERM, sai); signal.signal(signal.SIGINT, sai)
        entrada = Entrada(vt); visivel = False; self.minuto, self.vista_antes, self.medida = None, None, 0; self.contado, self.erro_h = None, 0
        try:
            while True:
                if Path("/sys/class/tty/tty0/active").read_text().strip() != VT:
                    visivel = False; entrada.espera(0); time.sleep(0.5); continue
                if not visivel: visivel = True; self.tudo_de_novo()
                self.pedidos_da_casa(time.time())
                if self.p.apagada and not self.p.recado: self.mm[:] = bytes(self.passo * self.alt); self.le_eventos(); espera = 1
                else: espera = self.quadro(time.time())
                for acao, letras in entrada.espera(espera): self.p.trata(acao, letras)
        finally:
            fcntl.ioctl(vt, KDSETMODE, KD_TEXT)

if __name__ == "__main__":
    Tela().roda()
