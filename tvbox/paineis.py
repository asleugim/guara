"""O que o controle e o teclado fazem na tela: escolher, abrir, repetir, cancelar e salvar no pendrive."""
import json, os, shutil, threading, time
from pathlib import Path
from casa_tv import Casa
from lobo import NUMEROS

BASE = Path("/var/lib/guara"); FILA, TRABALHOS, HISTORICO = BASE / "fila", BASE / "trabalhos", BASE / "historico.jsonl"
LISTA, ESCOLHIDO = BASE / "modelos.json", BASE / "modelo"
PADRAO = os.environ.get("GUARA_MODELO", "")

def modelo():
    try: return ESCOLHIDO.read_text(encoding="utf-8").strip() or PADRAO
    except OSError: return PADRAO

def historico():
    try: linhas = HISTORICO.read_text(encoding="utf-8").splitlines()[-4:]
    except OSError: return []
    out = []
    for l in linhas[::-1]:
        try: out.append(json.loads(l))
        except ValueError: pass
    return out

def pendrives():
    """Pastas de pendrive montadas: (pasta, bytes livres, aceita gravação)."""
    out = []
    for l in Path("/proc/self/mounts").read_text().splitlines():
        p, op = l.split()[1], l.split()[3].split(",")
        if p.startswith("/media/usb-"):
            try: s = os.statvfs(p); out.append((Path(p), s.f_bavail * s.f_frsize, "ro" not in op and os.access(p, os.W_OK)))
            except OSError: pass
    return out

def copia(ident, texto, destino):
    nome = "".join(c for c in texto[:40] if c.isalnum() or c in " -").strip() or "tarefa"
    pasta = destino / "Guara" / f"{ident[:8]}-{ident[8:14]} {nome}"; pasta.mkdir(parents=True, exist_ok=True); n = 0
    for f in sorted((TRABALHOS / ident).iterdir()):
        if not f.is_file() or f.is_symlink(): continue
        with open(f, "rb") as a, open(pasta / f.name, "wb") as b: shutil.copyfileobj(a, b); b.flush(); os.fsync(b.fileno())
        n += 1
    os.sync(); return n

class Paineis:
    """Estado da navegação. A Tela desenha a partir daqui."""
    def __init__(self, tela):
        self.t, self.vista, self.apagada = tela, None, False
        self.aviso_txt, self.aviso_ate, self.aberta, self.aba, self.rolo, self.op = "", 0, None, 0, 0, 0
        self.filtro, self.mi, self.pedido = "", 0, None
        self.casa, self.recado = Casa(), None
    def aviso(self, s, seg=6): self.aviso_txt, self.aviso_ate = s, time.time() + seg; self.t.sujo = True
    def pede(self, nome, texto=""):
        try: tmp = FILA / (nome + ".novo"); tmp.write_text(texto, encoding="utf-8"); os.chmod(tmp, 0o660); os.replace(tmp, FILA / nome); return True
        except OSError as e: self.aviso(f"Não consegui: {e.strerror}"); return False
    def lista(self):
        """(modelos que passam no filtro, erro ou None)."""
        try: d = json.loads(LISTA.read_text(encoding="utf-8"))
        except (OSError, ValueError): return [], None
        return [m for m in d.get("modelos", []) if self.filtro.lower() in m.lower()], d.get("erro")
    def abre_modelos(self):
        self.vista, self.filtro = "modelos", ""; l, erro = self.lista(); atual = self.pedido or modelo()
        self.mi = l.index(atual) if atual in l else 0
        if not l: self.pede("listar-modelos")
    def modelo_atual(self):
        """Mostra a escolha na hora, mesmo antes de o agente gravá-la."""
        m = modelo()
        if self.pedido == m: self.pedido = None
        return self.pedido or m
    def trata_modelos(self, acao, letras):
        l, _ = self.lista(); self.mi = min(self.mi, max(0, len(l) - 1)); pag = self.t.LINHAS_MODELOS
        if acao in ("cima", "baixo", "esquerda", "direita", "sobe", "desce"):
            passo = {"cima": -1, "baixo": 1, "esquerda": -pag, "sobe": -pag, "direita": pag, "desce": pag}[acao]
            self.mi = min(max(0, len(l) - 1), max(0, self.mi + passo))
        elif acao == "letras": self.filtro = (self.filtro + letras.strip())[:40]; self.mi = 0
        elif acao == "apaga": self.filtro, self.mi = self.filtro[:-1], 0
        elif acao == "menu": self.pede("listar-modelos") and self.aviso("Atualizando a lista…", 4)
        elif acao in ("voltar", "inicio"): self.vista = None
        elif acao == "ok" and l:
            m = l[self.mi]
            if self.pede("modelo", m):
                self.pedido, self.vista = m, None
                self.aviso("Vale a partir da próxima tarefa" if self.rodando() else f"Modelo escolhido: {m}")
    def trata_casa(self, acao):
        c = self.casa; n = len(c.itens())
        if acao in ("cima", "baixo"): c.sel = min(max(0, n - 1), max(0, c.sel + (1 if acao == "baixo" else -1)))
        elif acao == "ok" and n:
            if c.ok(): self.t.lobo.reage("piscadela", time.time())
            else: self.aviso("Sem contato com o Home Assistant")
        elif acao in ("esquerda", "direita"):
            if not c.muda_nivel(5 if acao == "direita" else -5) and acao == "esquerda": self.vista = None
        elif acao in ("voltar", "inicio"): self.vista = None
    def rodando(self): return bool(self.t.tarefa) and not self.t.fim_h
    def envia(self, texto):
        if self.t.estado == "sem_chave": return self.aviso("Falta guardar a chave do modelo")
        ident = time.strftime("%Y%m%d%H%M%S") + f"{time.time_ns() // 1_000_000 % 1000:03d}"; tmp = FILA / (ident + ".tmp")
        espera = self.rodando()
        try: tmp.write_text(json.dumps({"id": ident, "texto": texto}, ensure_ascii=False), encoding="utf-8"); os.chmod(tmp, 0o660); os.replace(tmp, FILA / (ident + ".json"))
        except OSError as e: return self.aviso(f"Não consegui enviar: {e.strerror}")
        self.vista = None; self.aviso("Na fila: começa quando a atual terminar" if espera else "Tarefa enviada")
    def abre(self, h):
        self.aberta, self.vista, self.aba, self.rolo, self.op = h, "detalhe", 0, 0, 0
        try: arqs = sorted(f.name for f in (TRABALHOS / h["id"]).iterdir() if f.is_file() and f.name != "resposta.txt")
        except OSError: arqs = []
        self.abas = ["Resposta"] + arqs[:6]; self.carrega()
    def texto_puro(self): return self.aba == 0 or self.abas[self.aba].lower().endswith((".txt", ".md"))
    def carrega(self):
        self.rolo = 0
        if self.aba == 0: self.linhas = self.t.linhas_texto(self.aberta.get("resposta") or "Sem resposta.")
        else:
            try: bruto = (TRABALHOS / self.aberta["id"] / self.abas[self.aba]).read_text(encoding="utf-8", errors="replace")
            except OSError: bruto = "Não consegui abrir este arquivo."
            self.linhas = (self.t.linhas_texto if self.texto_puro() else self.t.linhas_codigo)(bruto[:100_000])
    def opcoes(self):
        o = [("repetir", "Repetir esta tarefa")]
        p = [x for x in pendrives() if x[2]]
        if p: o.append(("salvar", "Salvar no pendrive"))
        return o + [("modelos", "Trocar o modelo"), ("fechar", "Voltar")]
    def salva(self):
        p = [x for x in pendrives() if x[2]]
        if not p: return self.aviso("O pendrive não está mais conectado")
        ident, texto = self.aberta["id"], self.aberta["texto"]; self.aviso("Salvando no pendrive…", 120)
        def faz():
            try: n = copia(ident, texto, p[0][0]); self.aviso(f"{n} {'arquivo salvo' if n == 1 else 'arquivos salvos'} na pasta Guara. Já pode retirar o pendrive", 12)
            except OSError as e: self.aviso(f"Não consegui salvar: {e.strerror}", 12)
        threading.Thread(target=faz, daemon=True).start()

    def brinca(self, letras):
        lobo, agora = self.t.lobo, time.time()
        if letras in NUMEROS: lobo.reage(NUMEROS[letras], agora)
        elif letras == "0": lobo.reacao, lobo.dormindo = None, not lobo.dormindo

    def atalho(self, acao):
        """Botões que valem em qualquer página."""
        c, sem = self.casa, "Sem contato com o Home Assistant"
        if acao in ("vol+", "vol-"):
            tv, v = c.tv(), c.volume(1 if acao == "vol+" else -1)
            if v != "": self.aviso("A TV está desligada ou fora do alcance" if v is None else f"{tv['n']}: volume {v}", 3)
        elif acao == "mudo":
            voz = c.d.get("voz")
            if voz is None: self.aviso("A voz não está disponível agora")
            elif not c.manda(c="voz"): self.aviso(sem)
            else: self.aviso("Voz desligada" if voz else "Voz ligada: respondo também na caixa de som"); self.t.lobo.reage("orelha" if voz else "aulido", time.time())
        elif time.time() - getattr(self, "apagou", 0) > 3:
            self.apagou = time.time(); n = c.apaga_luzes()
            self.aviso(sem if n is None else "Nenhuma luz acesa" if not n else "Apagando a luz" if n == 1 else f"Apagando {n} luzes")
            if n: self.t.lobo.reage("piscadela", time.time())

    def trata(self, acao, letras=""):
        t = self.t; t.sujo = True; t.lobo.acorda(time.time())
        if self.recado: self.recado = None; t.tudo_de_novo(); return
        if self.apagada: self.apagada = False; t.tudo_de_novo(); return
        if acao == "liga": self.apagada = True; return
        if acao == "desconhecido": return self.aviso(f"Botão ainda sem função ({letras})")
        if acao in ("vol+", "vol-", "mudo") or (acao == "apaga" and self.vista != "modelos"): return self.atalho(acao)
        if self.vista == "modelos": return self.trata_modelos(acao, letras)
        if self.vista == "casa": return self.trata_casa(acao)
        if self.vista == "cancela":
            if acao == "ok" and self.rodando():
                try: (FILA / "cancelar").touch(); self.aviso("Cancelamento pedido")
                except OSError as e: self.aviso(f"Não consegui cancelar: {e.strerror}")
            if acao in ("ok", "voltar", "inicio"): self.vista = None
            return
        if self.vista == "opcoes":
            o = self.opcoes(); self.op = min(self.op, len(o) - 1)
            if acao == "cima": self.op = max(0, self.op - 1)
            elif acao == "baixo": self.op = min(len(o) - 1, self.op + 1)
            elif acao in ("voltar", "menu"): self.vista = "detalhe"
            elif acao == "inicio": self.vista = None
            elif acao == "ok":
                qual = o[self.op][0]; self.vista = "detalhe"
                if qual == "repetir": self.envia(self.aberta["texto"])
                elif qual == "salvar": self.salva()
                elif qual == "modelos": self.abre_modelos()
            return
        if self.vista == "detalhe":
            pag = t.LINHAS_DETALHE; fim = max(0, len(self.linhas) - pag)
            if acao in ("cima", "baixo", "sobe", "desce"):
                self.rolo = min(fim, max(0, self.rolo + {"cima": -3, "baixo": 3, "sobe": -pag, "desce": pag}[acao]))
            elif acao in ("esquerda", "direita"):
                nova = min(len(self.abas) - 1, max(0, self.aba + (1 if acao == "direita" else -1)))
                if nova != self.aba: self.aba = nova; self.carrega()
            elif acao in ("ok", "menu"): self.vista, self.op = "opcoes", 0
            elif acao in ("voltar", "inicio"): self.vista = None; t.dispensa()
            return
        if acao == "menu": return self.abre_modelos()
        if acao == "roupa": return t.lobo.troca_roupa(t.roupa, time.time())
        if acao == "letras": return self.brinca(letras)
        if t.modo == "trabalho":
            if self.rodando():
                if acao in ("voltar", "ok"): self.vista = "cancela"
            elif acao == "ok":
                h = historico(); h and self.abre(h[0])
            elif acao in ("voltar", "inicio"): t.dispensa()
            return
        if acao in ("direita", "ok"): self.vista = "casa"
