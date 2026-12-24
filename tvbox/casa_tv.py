"""A página Casa na TV: lê o que o Home Assistant liberou e manda os toques do controle."""
import json, os, socket, time
from pathlib import Path

RUN = Path("/run/guara-casa")
# Pedaço do nome ou do cômodo da TV que os botões de volume mudam; vazio vale a primeira TV ligada.
TV_DO_VOLUME = os.environ.get("GUARA_TV", "").strip().lower()

class Casa:
    def __init__(self): self.h, self.d, self.sel, self.alvo, self.visto = None, {}, 0, {}, {}; self.inicio = time.time()
    def mudou(self):
        """Relê o arquivo se ele mudou; diz se há algo novo para desenhar."""
        try: h = (RUN / "casa.json").stat().st_mtime_ns
        except OSError: h = None
        vencidos = [e for e, (_, ate) in self.alvo.items() if time.time() > ate]
        for e in vencidos: del self.alvo[e]
        if h == self.h: return bool(vencidos)
        self.h = h
        try: self.d = json.loads((RUN / "casa.json").read_text(encoding="utf-8"))
        except (OSError, ValueError): self.d = {}
        self.sel = min(self.sel, max(0, len(self.itens()) - 1)); return True
    def itens(self): return self.d.get("itens") or []
    def nivel(self, i):
        """Mostra o nível pedido na hora, mesmo antes de o aparelho confirmar."""
        return self.alvo[i["e"]][0] if i["e"] in self.alvo else i.get("v")
    def manda(self, **d):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK)
        try: s.sendto(json.dumps(d).encode(), str(RUN / "tela.sock")); return True
        except OSError: return False
        finally: s.close()
    def ok(self):
        l = self.itens(); return bool(l) and self.manda(e=l[self.sel]["e"], c="ok")
    def muda_nivel(self, passo):
        l = self.itens()
        if not l or l[self.sel].get("v") is None: return False
        i = l[self.sel]; v = min(100, max(0, round((self.nivel(i) + passo) / 5) * 5)); self.alvo[i["e"]] = (v, time.time() + 4)
        self.manda(e=i["e"], c="nivel", v=v); return True
    def tv(self):
        """A TV ligada que os botões de volume mudam, ou None."""
        def serve(i): return TV_DO_VOLUME in f"{i['n']} {i['a']}".lower() if TV_DO_VOLUME else "tv" in i["n"].lower().split()
        return next((i for i in self.itens() if i["e"].startswith("media_player.") and serve(i) and i.get("v") is not None and i["l"]), None)
    def volume(self, passo):
        """Muda o volume da TV de 1 em 1; devolve o novo volume, "" se foi rápido demais ou None se não dá."""
        i = self.tv()
        if not i: return None
        # Botão segurado repete várias vezes por segundo, e o Home Assistant aceita 90 toques por minuto.
        if time.monotonic() - getattr(self, "volume_h", 0) < 0.2: return ""
        self.volume_h = time.monotonic(); v = min(100, max(0, self.nivel(i) + passo))
        # A TV demora a contar o volume novo; até lá vale o pedido.
        self.alvo[i["e"]] = (v, time.time() + 12); return v if self.manda(e=i["e"], c="nivel", v=v) else None
    def apaga_luzes(self):
        """Pede para desligar as luzes acesas; devolve quantas, ou None sem contato."""
        acesas = [i["e"] for i in self.itens() if i["e"].startswith("light.") and i["l"]]
        return len(acesas) if all([self.manda(e=e, c="apagar") for e in acesas]) else None
    def novidade(self, nome, validade):
        """Um pedido novo do Home Assistant para a tela, entregue uma vez só; os antigos são ignorados."""
        try:
            arq = RUN / (nome + ".json"); h = arq.stat().st_mtime_ns
            if self.visto.get(nome) == h: return None
            self.visto[nome] = h; d = json.loads(arq.read_text(encoding="utf-8"))
            return d if d["h"] >= self.inicio and time.time() - d["h"] < validade else None
        except (OSError, ValueError, KeyError, TypeError): return None
