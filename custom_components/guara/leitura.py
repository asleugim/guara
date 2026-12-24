"""O que a TV box conta, conferido campo a campo antes de virar entidade."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import re
from typing import Any

from .const import FINS, SITUACOES
from .protocolo import ErroProtocolo


def texto(valor: Any, limite: int) -> str:
    """Texto de uma linha, sem caracteres de controle e com tamanho limitado."""
    if not isinstance(valor, str):
        return ""
    return " ".join("".join(c if c.isprintable() else " " for c in valor).split())[:limite]


def paragrafos(valor: Any, limite: int) -> str:
    """Como `texto`, mas mantém as quebras de linha."""
    if not isinstance(valor, str):
        return ""
    return "\n".join(texto(linha, limite) for linha in valor[:limite].split("\n")).strip()


def numero(valor: Any, minimo: float, maximo: float) -> float | None:
    """Número dentro da faixa, ou `None`."""
    if isinstance(valor, bool) or not isinstance(valor, int | float) or not math.isfinite(valor):
        return None
    return valor if minimo <= valor <= maximo else None


@dataclass(frozen=True, slots=True)
class Info:
    """O que quase nunca muda."""

    guara: str
    placa: str
    versao: str
    modelos: tuple[str, ...]

    @classmethod
    def le(cls, dado: Any) -> Info:
        """Lê a apresentação; levanta ErroProtocolo se faltar a identidade."""
        if not isinstance(dado, dict) or not re.fullmatch(
            r"[0-9a-f]{16}", str(dado.get("guara", ""))
        ):
            raise ErroProtocolo("apresentação inválida")
        modelos = dado.get("modelos")
        nomes = [texto(m, 120) for m in modelos[:300]] if isinstance(modelos, list | tuple) else []
        return cls(
            dado["guara"],
            texto(dado.get("placa"), 80),
            texto(dado.get("versao"), 20),
            tuple(dict.fromkeys(n for n in nomes if n)),
        )

    def guarda(self) -> dict[str, Any]:
        """Formato para salvar na configuração; a lista de modelos vem a cada conexão."""
        return asdict(self) | {"modelos": []}


@dataclass(frozen=True, slots=True)
class Estado:
    """A leitura mais recente."""

    situacao: str
    tarefa: str
    modelo: str
    temperatura: float | None
    tela: bool
    rede: str
    disco: float | None
    parados: tuple[str, ...]

    @classmethod
    def le(cls, dado: dict[str, Any]) -> Estado:
        """Lê uma mensagem de estado, descartando o que não faz sentido."""
        situacao, rede, parados = (dado.get(c) for c in ("situacao", "rede", "parados"))
        lista = parados if isinstance(parados, list) else []
        return cls(
            situacao if situacao in SITUACOES[:-1] else "aguardando",
            texto(dado.get("tarefa"), 250),
            texto(dado.get("modelo"), 120),
            numero(dado.get("temperatura"), -20, 130),
            dado.get("tela") is not False,
            rede if rede in ("cabo", "wifi") else "",
            numero(dado.get("disco"), 0, 100),
            tuple(n for n in ("agente", "tela") if n in lista),
        )


@dataclass(frozen=True, slots=True)
class Fim:
    """Uma tarefa que terminou."""

    fim: str
    tarefa: str
    resposta: str
    segundos: float | None
    tokens: float | None

    @classmethod
    def le(cls, dado: dict[str, Any]) -> Fim:
        """Lê o aviso de fim de tarefa."""
        fim = dado.get("fim")
        return cls(
            fim if fim in FINS else "erro",
            texto(dado.get("tarefa"), 250),
            paragrafos(dado.get("resposta"), 1000),
            numero(dado.get("segundos"), 0, 10**6),
            numero(dado.get("tokens"), 0, 10**9),
        )
