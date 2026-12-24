"""Controle remoto (infravermelho) e teclado da TV box, traduzidos para ações da tela."""
import codecs, fcntl, os, re, select, struct, termios, tty
from pathlib import Path

EVIOCSKEYCODE_V2 = 0x40284504
EVIOCGRAB, EV_KEY, EV_MSC, MSC_SCAN = 0x40044590, 1, 4, 4
EVENTO = struct.Struct("@LLHHi")
TECLAS = {103: "cima", 108: "baixo", 105: "esquerda", 106: "direita", 28: "ok", 96: "ok", 352: "ok", 353: "ok", 158: "voltar", 1: "voltar",
          102: "inicio", 172: "inicio", 139: "menu", 127: "menu", 116: "liga", 142: "liga", 14: "apaga", 115: "vol+", 114: "vol-", 113: "mudo",
          388: "roupa", 104: "sobe", 402: "sobe", 163: "sobe", 109: "desce", 403: "desce", 165: "desce"}
NUMEROS = {cod: str((cod - 1) % 10) for cod in range(2, 12)}
REPETE = {"cima", "baixo", "sobe", "desce", "apaga", "vol+", "vol-"}
SEQ = {"[A": "cima", "[B": "baixo", "[C": "direita", "[D": "esquerda", "[5~": "sobe", "[6~": "desce", "[1~": "inicio", "[H": "inicio"}
# Mapas de controles que o Linux não conhece, escolhidos por GUARA_CONTROLE. O xplus é a tabela "0xfe01" do Android
# original dessa caixa, porque o mapa do Armbian é de outro modelo.
CONTROLES = {"xplus": {0x13: 28, 0x19: 158, 0x16: 103, 0x1a: 108, 0x51: 105, 0x50: 106, 0x18: 102, 0x11: 115, 0x4c: 114, 0x40: 116, 0x41: 113, 0x10: 139,
         0x4d: 150, 0x00: 388, 0x4e: 2, 0x0d: 3, 0x0c: 4, 0x4a: 5, 0x09: 6, 0x08: 7, 0x46: 8, 0x05: 9, 0x04: 10, 0x01: 11, 0x42: 14}}
PARTES = re.compile(r"\x1b(\[\[?[0-9;]*[A-Za-z~])|(\x1b)|([\r\n])|([\x7f\x08])|(\t)|([^\x00-\x1f\x7f]+)|[\x00-\x1f]")

def do_teclado(texto):
    """Texto cru do terminal -> lista de (ação, letras)."""
    out = []
    for m in PARTES.finditer(texto):
        seq, esc, enter, apaga, tab, letras = m.groups()
        if seq: out += [(SEQ[seq], "")] if seq in SEQ else []
        elif esc: out.append(("voltar", ""))
        elif enter: out.append(("ok", ""))
        elif tab: out.append(("menu", ""))
        elif apaga: out.append(("apaga", ""))
        elif letras: out.append(("letras", letras))
    return out

class Entrada:
    def __init__(self, vt):
        self.vt, self.ir, self.scan, self.resto = vt, None, None, b""
        self.mapa = CONTROLES.get(os.environ.get("GUARA_CONTROLE", ""), {})
        tty.setraw(vt.fileno()); os.set_blocking(vt.fileno(), False)
        self.dec = codecs.getincrementaldecoder("utf-8")("ignore")
        self.abre_ir()
    def abre_ir(self):
        for n in Path("/sys/class/input").glob("event*/device/name"):
            if n.read_text().strip() != "gpio_ir_recv": continue
            try:
                fd = os.open(f"/dev/input/{n.parts[4]}", os.O_RDONLY | os.O_NONBLOCK)
                # Exclusivo: sem isto cada botão também viraria tecla no console de texto.
                fcntl.ioctl(fd, EVIOCGRAB, 1); self.ir = fd
                for cmd, tecla in self.mapa.items(): fcntl.ioctl(fd, EVIOCSKEYCODE_V2, struct.pack("BBHI32s", 0, 4, 0, tecla, (0x100 | cmd).to_bytes(4, "little")))
                print("controle: receptor pronto", flush=True)
            except OSError as e: print("controle: sem acesso ao receptor:", e.strerror, flush=True)
            return
        print("controle: receptor não encontrado", flush=True)
    def espera(self, seg):
        """Dorme até chegar algo ou acabar o tempo; devolve as ações."""
        fds = [self.vt.fileno()] + ([self.ir] if self.ir is not None else [])
        prontos, _, _ = select.select(fds, [], [], max(0, seg)); out = []
        if self.vt.fileno() in prontos:
            try: out += do_teclado(self.dec.decode(os.read(self.vt.fileno(), 1024)))
            except OSError: pass
        if self.ir in prontos:
            try: dado = os.read(self.ir, EVENTO.size * 64)
            except OSError: os.close(self.ir); self.ir = None; return out
            out += self.do_controle(dado)
        return out
    def do_controle(self, dado):
        out = []
        for _, _, tipo, cod, val in EVENTO.iter_unpack(dado[:len(dado) // EVENTO.size * EVENTO.size]):
            if tipo == EV_MSC and cod == MSC_SCAN: self.scan = val & 0xffffffff; tecla = False
            elif tipo == EV_KEY and val:
                a = TECLAS.get(cod) or ("letras" if cod in NUMEROS else None); tecla = True
                if val == 1: print(f"controle: 0x{self.scan or 0:x} tecla {cod} {a or 'sem função'}", flush=True)
                if a and (val == 1 or a in REPETE): out.append((a, NUMEROS.get(cod, "")))
                self.scan = None
            elif tipo == 0 and self.scan is not None:
                # Um botão segurado repete só o código, sem a tecla; e o receptor também ouve o controle da TV.
                if self.mapa and self.scan >> 8 == 1 and self.scan & 0xff not in self.mapa:
                    print(f"controle: 0x{self.scan:x} desconhecido", flush=True); out.append(("desconhecido", f"{self.scan:x}"))
                self.scan = None
        return out
