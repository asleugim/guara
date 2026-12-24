"""Mostra o Guará na TV pelo cabo HDMI (CEC), falando direto com o /dev/cec0 do Linux.

Só sabe fazer uma coisa: ligar a TV e pôr na entrada da TV box. Não desliga nem ouve nada.
"""
import fcntl, os, struct, threading, time

APARELHO, NOME = "/dev/cec0", b"Guara"
TV, TODOS = 0, 15
UM_POR_VEZ = threading.Lock()

class SemTv(Exception): pass

def _pedido(direcao, numero, tamanho): return direcao << 30 | tamanho << 16 | ord("a") << 8 | numero
ENDERECO, ANUNCIA, MANDA = _pedido(2, 1, 2), _pedido(3, 4, 92), _pedido(3, 5, 56)

class Cabo:
    """O adaptador aberto e anunciado como aparelho de vídeo; ao sair, some da lista da TV."""
    def __enter__(self):
        self.fd = os.open(APARELHO, os.O_RDWR | os.O_CLOEXEC)
        try:
            b = bytearray(2); fcntl.ioctl(self.fd, ENDERECO, b); self.fisico = struct.unpack("H", b)[0]
            if self.fisico == 0xFFFF: raise SemTv("não há TV no cabo HDMI")
            self.eu = self._anuncia(1)[0]
        except BaseException: os.close(self.fd); raise
        return self
    def __exit__(self, *_):
        try: self._anuncia(0)
        except OSError: pass
        finally: os.close(self.fd)
    def _anuncia(self, quantos):
        b = bytearray(92); b[6], b[7] = 5, quantos; struct.pack_into("I", b, 8, 0xFFFFFFFF); b[16:16 + len(NOME)] = NOME
        if quantos: b[31], b[35], b[39] = 4, 3, 0x10
        fcntl.ioctl(self.fd, ANUNCIA, b); return b
    def manda(self, destino, corpo, resposta=0):
        """Envia; devolve a resposta (vazia se não pediu nenhuma) ou None se a TV não confirmou."""
        b, dado = bytearray(56), bytes([self.eu << 4 | destino]) + corpo
        struct.pack_into("IIII", b, 16, len(dado), 1000 if resposta else 0, 0, 0); b[32:32 + len(dado)] = dado; b[48] = resposta
        fcntl.ioctl(self.fd, MANDA, b)
        if not b[50] & 1 or (resposta and not b[49] & 1): return None
        return bytes(b[32:32 + struct.unpack_from("I", b, 16)[0]]) if resposta else b""

def mostra(cabo=None, pausa=1, vezes=10):
    """Liga a TV e troca para a entrada da TV box; levanta SemTv com o motivo."""
    with UM_POR_VEZ:
        try:
            with cabo or Cabo() as c:
                if c.manda(TV, b"\x04") is None: raise SemTv("a TV não respondeu pelo cabo HDMI")
                # Enquanto acorda, a TV ignora a troca de entrada.
                for _ in range(vezes):
                    r = c.manda(TV, b"\x8f", 0x90)
                    if r and len(r) > 2 and r[2] == 0: break
                    time.sleep(pausa)
                else: raise SemTv("a TV não ligou pelo cabo HDMI")
                c.manda(TODOS, b"\x82" + struct.pack(">H", c.fisico))
        except OSError as e: raise SemTv(f"o HDMI-CEC não está disponível ({type(e).__name__})") from None
