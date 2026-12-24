"""Pareamento e conversa cifrada com a TV box. Não depende do Home Assistant.

Os motivos de cada escolha estão em docs/desenho.md. O lado dela é guara/casa.py, e
tests/test_protocolo.py tem valores fixos que os dois precisam produzir.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import re
import struct
from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

VERSAO = 1

FECHA_VERSAO = 4400
FECHA_PROVA = 4401
FECHA_DESCONHECIDO = 4404
FECHA_PAREADO = 4409

_TAM_NUMERO = 16
_TAM_IV = 16
_TAM_SELO = 32
_TAM_CONTADOR = 8


class ErroProtocolo(Exception):
    """Mensagem inválida, alterada ou fora de ordem."""


class CodigoInvalido(ValueError):
    """Código de pareamento digitado errado."""


def _hmac(chave: bytes, *partes: bytes) -> bytes:
    return hmac.digest(chave, b"".join(partes), hashlib.sha256)


def _conferencia(segredo: bytes) -> str:
    """Dois caracteres que denunciam erro de digitação antes de procurar a TV box."""
    return base64.b32encode(hashlib.sha256(segredo).digest())[:2].decode()


def codigo_de(segredo: bytes) -> str:
    """Escreve os 16 bytes sorteados como 7 grupos de 4 caracteres."""
    texto = base64.b32encode(segredo).decode().rstrip("=") + _conferencia(segredo)
    return "-".join(texto[i : i + 4] for i in range(0, len(texto), 4))


def chave_de(codigo: str) -> bytes:
    """Transforma o código de pareamento na chave; levanta CodigoInvalido se não conferir."""
    limpo = re.sub(r"[\s-]", "", codigo).upper().translate(str.maketrans("018", "OIB"))
    if len(limpo) != 28:
        raise CodigoInvalido
    try:
        segredo = base64.b32decode(limpo[:26] + "======")
    except ValueError as erro:
        raise CodigoInvalido from erro
    if not hmac.compare_digest(codigo_de(segredo).replace("-", ""), limpo):
        raise CodigoInvalido
    return hashlib.sha256(b"guara/1" + segredo).digest()


def id_da_chave(chave: bytes) -> str:
    """Identifica a TV box na abertura da conexão sem revelar a chave."""
    return _hmac(chave, b"id").hex()[:32]


@dataclass(frozen=True, slots=True)
class Aperto:
    """As provas e as chaves de uma conexão, a partir da chave e dos dois números sorteados."""

    chave: bytes
    numero_tv: bytes
    numero_ha: bytes

    def deriva(self, rotulo: str) -> bytes:
        """Valor exclusivo deste rótulo e desta conexão."""
        return _hmac(
            self.chave,
            rotulo.encode(),
            id_da_chave(self.chave).encode(),
            self.numero_tv,
            self.numero_ha,
        )

    def confere_tv(self, prova: Any) -> bool:
        """Diz se a TV box provou conhecer a chave."""
        return hmac.compare_digest(self.deriva("tv"), le_bytes(prova, _TAM_SELO))

    def canal(self, *, lado_tv: bool = False) -> Canal:
        """Canal cifrado; `lado_tv` inverte os sentidos e só é usado nos testes."""
        tv = self.deriva("cifra-tv"), self.deriva("selo-tv")
        ha = self.deriva("cifra-ha"), self.deriva("selo-ha")
        return Canal(*tv, *ha) if lado_tv else Canal(*ha, *tv)


class Canal:
    """Cifra e sela o que sai; confere e decifra o que chega."""

    def __init__(self, cifra_sai: bytes, selo_sai: bytes, cifra_vem: bytes, selo_vem: bytes):
        self._cifra_sai, self._selo_sai = cifra_sai, selo_sai
        self._cifra_vem, self._selo_vem = cifra_vem, selo_vem
        self._enviadas = self._recebidas = 0

    def fecha(self, mensagem: dict[str, Any], iv: bytes | None = None) -> bytes:
        """Prepara uma mensagem para envio. `iv` só é informado nos testes."""
        iv = iv or os.urandom(_TAM_IV)
        enchimento = PKCS7(128).padder()
        texto = json.dumps(mensagem, ensure_ascii=False, separators=(",", ":")).encode()
        cifrador = Cipher(algorithms.AES(self._cifra_sai), modes.CBC(iv)).encryptor()
        cifrado = cifrador.update(enchimento.update(texto) + enchimento.finalize())
        corpo = struct.pack(">Q", self._enviadas) + iv + cifrado + cifrador.finalize()
        self._enviadas += 1
        return corpo + _hmac(self._selo_sai, corpo)

    def abre(self, quadro: bytes) -> dict[str, Any]:
        """Devolve a mensagem recebida; levanta ErroProtocolo se algo não conferir."""
        if len(quadro) < _TAM_CONTADOR + _TAM_IV + 16 + _TAM_SELO:
            raise ErroProtocolo("mensagem curta")
        corpo, selo = quadro[:-_TAM_SELO], quadro[-_TAM_SELO:]
        # O selo vem antes de decifrar: assim um atacante não aprende nada com erros de enchimento.
        if not hmac.compare_digest(_hmac(self._selo_vem, corpo), selo):
            raise ErroProtocolo("selo não confere")
        if struct.unpack_from(">Q", corpo)[0] != self._recebidas:
            raise ErroProtocolo("fora de ordem")
        self._recebidas += 1
        iv = corpo[_TAM_CONTADOR : _TAM_CONTADOR + _TAM_IV]
        decifrador = Cipher(algorithms.AES(self._cifra_vem), modes.CBC(iv)).decryptor()
        enchimento = PKCS7(128).unpadder()
        try:
            texto = decifrador.update(corpo[_TAM_CONTADOR + _TAM_IV :]) + decifrador.finalize()
            return le_objeto(enchimento.update(texto) + enchimento.finalize())
        except ValueError as erro:
            raise ErroProtocolo("conteúdo inválido") from erro


def le_objeto(texto: str | bytes) -> dict[str, Any]:
    """Lê um objeto JSON; qualquer outra coisa é erro de protocolo."""
    try:
        objeto = json.loads(texto)
    except (ValueError, RecursionError) as erro:
        raise ErroProtocolo("JSON inválido") from erro
    if not isinstance(objeto, dict):
        raise ErroProtocolo("JSON inesperado")
    return objeto


def le_bytes(valor: Any, tamanho: int = _TAM_NUMERO) -> bytes:
    """Lê um campo em base64 com tamanho exato."""
    try:
        lido = base64.b64decode(valor, validate=True)
    except (TypeError, ValueError) as erro:
        raise ErroProtocolo("campo inválido") from erro
    if len(lido) != tamanho:
        raise ErroProtocolo("campo com tamanho errado")
    return lido


def texto_de(valor: bytes) -> str:
    """Escreve bytes em base64."""
    return base64.b64encode(valor).decode()


def sorteia() -> bytes:
    """Número usado uma única vez, na abertura da conexão."""
    return os.urandom(_TAM_NUMERO)
