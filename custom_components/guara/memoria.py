"""O que o Guará lembra: um arquivo SQLite com busca textual, no próprio Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import os
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any
import unicodedata

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .leitura import texto as uma_linha

_LOGGER = logging.getLogger(__name__)

LEMBRETE = "lembrete"
PREFERENCIA = "preferencia"
TIPOS = (PREFERENCIA, "fato", "rotina", LEMBRETE)
ARQUIVO = ".storage/guara.memoria.db"
MAX_ITENS = 2000
MAX_TEXTO = 500
POR_PERGUNTA = 8
ATRASO = timedelta(minutes=10)

_VAZIAS = frozenset(
    [
        "agora",
        "algo",
        "aquela",
        "aquele",
        "aqui",
        "bem",
        "com",
        "como",
        "das",
        "dela",
        "dele",
        "depois",
        "dos",
        "ela",
        "ele",
        "era",
        "essa",
        "esse",
        "esta",
        "este",
        "eu",
        "foi",
        "isso",
        "mais",
        "mas",
        "meu",
        "meus",
        "minha",
        "minhas",
        "muito",
        "nao",
        "nas",
        "nos",
        "onde",
        "para",
        "pela",
        "pelo",
        "por",
        "porque",
        "quais",
        "qual",
        "quando",
        "quanto",
        "quantos",
        "que",
        "quem",
        "sao",
        "sem",
        "ser",
        "seu",
        "seus",
        "sobre",
        "sou",
        "sua",
        "suas",
        "tem",
        "tenho",
        "uma",
        "umas",
        "uns",
        "voce",
    ]
)
_SEGREDOS = (
    re.compile(
        r"\b(senha|password|pin|token|chave (?:da|de|do) (?:api|acesso)|c[oó]digo de "
        r"(?:acesso|seguran[cç]a|recupera[cç][aã]o))\b[^.\n]{0,40}?(?:\s[ée]\s|[:=])\s*\S",
        re.IGNORECASE,
    ),
    # Chave de serviço: sequência longa, sem espaço, com letras e números misturados.
    re.compile(r"(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{20,}"),
)
_NUMERO_LONGO = re.compile(r"\d(?:[ .-]?\d){10,18}")


class ErroMemoria(HomeAssistantError):
    """Recusa com um motivo pronto para mostrar."""


@dataclass(frozen=True, slots=True)
class Item:
    """Uma memória."""

    numero: int
    tipo: str
    texto: str
    quando: datetime | None
    feita: bool


class Banco:
    """O arquivo. Bloqueia: no Home Assistant, só é usado fora do laço principal."""

    def __init__(self, caminho: Path) -> None:
        caminho.parent.mkdir(exist_ok=True)
        os.close(os.open(caminho, os.O_CREAT | os.O_RDWR, 0o600))
        self._trava = threading.Lock()
        self._db = sqlite3.connect(caminho, check_same_thread=False)
        try:
            self._db.execute("PRAGMA secure_delete = ON")
            with self._db:
                self._db.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS memoria USING fts5("
                    "texto, tipo UNINDEXED, quando UNINDEXED, feita UNINDEXED, "
                    "tokenize = 'unicode61 remove_diacritics 2', prefix = '4 5')"
                )
                # Sem isto, o texto apagado continuaria no índice de busca por um tempo.
                self._db.execute("INSERT INTO memoria(memoria, rank) VALUES ('secure-delete', 1)")
        except sqlite3.Error:
            self._db.close()
            raise

    def fecha(self) -> None:
        """Solta o arquivo."""
        with self._trava:
            self._db.close()

    def todos(self) -> list[Item]:
        """Tudo, na ordem em que entrou."""
        return self._le("SELECT rowid, tipo, texto, quando, feita FROM memoria ORDER BY rowid")

    def busca(self, pergunta: str, limite: int = POR_PERGUNTA) -> list[Item]:
        """As memórias em uso mais parecidas com a pergunta."""
        if not (termos := _termos(pergunta)):
            return []
        return self._le(
            "SELECT rowid, tipo, texto, quando, feita FROM memoria "
            "WHERE memoria MATCH ? AND feita = 0 ORDER BY rank, rowid DESC LIMIT ?",
            " OR ".join(f'"{t}"*' for t in termos),
            limite,
        )

    def grava(
        self, tipo: str, texto: str, quando: datetime | None = None, troca: int | None = None
    ) -> int:
        """Guarda e devolve o número; com `troca`, a nova ocupa o lugar da antiga."""
        texto = _confere(tipo, texto)
        if tipo != LEMBRETE:
            quando = None
        elif quando is None:
            raise ErroMemoria("Um lembrete precisa de data e hora.")
        elif quando < datetime.now(UTC):
            raise ErroMemoria("Essa data já passou.")
        guardado = quando and quando.astimezone(UTC).replace(microsecond=0).isoformat()
        existentes = self.todos()
        with self._trava, self._db:
            if troca is not None:
                mudou = self._db.execute(
                    "UPDATE memoria SET tipo = ?, texto = ?, quando = ?, feita = 0 WHERE rowid = ?",
                    (tipo, texto, guardado, troca),
                )
                if not mudou.rowcount:
                    raise ErroMemoria("Não achei essa memória.")
                return troca
            novo = quando and quando.replace(microsecond=0)
            for item in existentes:
                if (item.tipo, item.texto.casefold(), item.quando, item.feita) == (
                    tipo,
                    texto.casefold(),
                    novo,
                    False,
                ):
                    return item.numero
            if len(existentes) >= MAX_ITENS:
                raise ErroMemoria("A memória está cheia. Apague algo antes.")
            numero = self._db.execute(
                "INSERT INTO memoria(tipo, texto, quando, feita) VALUES (?, ?, ?, 0)",
                (tipo, texto, guardado),
            ).lastrowid
        return int(numero or 0)

    def conclui(self, numero: int, feita: bool) -> None:
        """Marca como concluída: fica na lista, mas sai de uso."""
        self._mexe("UPDATE memoria SET feita = ? WHERE rowid = ?", int(feita), numero)

    def apaga(self, numero: int) -> None:
        """Apaga de vez."""
        self._mexe("DELETE FROM memoria WHERE rowid = ?", numero)

    def _mexe(self, comando: str, *valores: Any) -> None:
        with self._trava, self._db:
            if not self._db.execute(comando, valores).rowcount:
                raise ErroMemoria("Não achei essa memória.")

    def _le(self, comando: str, *valores: Any) -> list[Item]:
        with self._trava:
            linhas = self._db.execute(comando, valores).fetchall()
        return [
            Item(n, tipo, texto, datetime.fromisoformat(quando) if quando else None, bool(feita))
            for n, tipo, texto, quando, feita in linhas
        ]


class Memoria:
    """O arquivo dentro do Home Assistant, com os lembretes na hora certa."""

    def __init__(
        self,
        hass: HomeAssistant,
        mudou: Callable[[], None],
        avisa: Callable[[Item, bool], None],
    ) -> None:
        self._hass = hass
        self._mudou = mudou
        self._avisa = avisa
        self._banco: Banco | None = None
        self._solta: Callable[[], None] | None = None
        # Se gravar "já avisei" falhar, o mesmo lembrete não pode tocar sem parar.
        self._avisados: set[tuple[int, datetime | None]] = set()
        self.caminho = Path(hass.config.path(ARQUIVO))
        self.itens: list[Item] = []

    @property
    def pronta(self) -> bool:
        """O arquivo abriu."""
        return self._banco is not None

    async def carrega(self) -> None:
        """Abre o arquivo; estragado, fica como está e o Guará segue sem memória."""
        try:
            self._banco = await self._hass.async_add_executor_job(Banco, self.caminho)
            await self._recarrega()
        except (sqlite3.Error, OSError) as erro:
            self._banco = None
            _LOGGER.error("A memória não abriu: %s", type(erro).__name__)

    async def fecha(self) -> None:
        """Cancela o próximo lembrete e solta o arquivo."""
        self._cancela()
        if banco := self._banco:
            self._banco = None
            await self._hass.async_add_executor_job(banco.fecha)

    async def grava(
        self, tipo: str, texto: str, quando: datetime | None = None, troca: int | None = None
    ) -> int:
        """Guarda ou troca; levanta ErroMemoria com o motivo da recusa."""
        numero = await self._faz(Banco.grava, tipo, texto, quando, troca)
        await self._recarrega()
        return numero

    async def conclui(self, numero: int, feita: bool) -> None:
        """Tira de uso, ou volta a usar."""
        await self._faz(Banco.conclui, numero, feita)
        await self._recarrega()

    async def apaga(self, numero: int) -> None:
        """Apaga de vez."""
        await self._faz(Banco.apaga, numero)
        await self._recarrega()

    async def busca(self, pergunta: str) -> list[Item]:
        """As mais parecidas com a pergunta."""
        return await self._faz(Banco.busca, pergunta)

    async def lembradas(self, pergunta: str) -> list[Item]:
        """O que vai junto com a pergunta: o parecido e, no que sobrar, as preferências novas."""
        try:
            achadas = await self.busca(pergunta)
        except ErroMemoria:
            # Sem memória, a conversa continua.
            return []
        gostos = [
            i
            for i in reversed(self.itens)
            if i.tipo == PREFERENCIA and not i.feita and i not in achadas
        ]
        return [*achadas, *gostos][:POR_PERGUNTA]

    async def _faz(self, funcao: Callable[..., Any], *args: Any) -> Any:
        if self._banco is None:
            raise ErroMemoria("A memória está indisponível.")
        try:
            return await self._hass.async_add_executor_job(funcao, self._banco, *args)
        except sqlite3.Error as erro:
            raise ErroMemoria("Não consegui usar a memória agora.") from erro

    async def _recarrega(self) -> None:
        self.itens = await self._faz(Banco.todos)
        self._agenda()
        self._mudou()

    @callback
    def _cancela(self) -> None:
        if self._solta:
            self._solta()
            self._solta = None

    def _pendentes(self) -> list[Item]:
        return [
            i
            for i in self.itens
            if i.quando and not i.feita and (i.numero, i.quando) not in self._avisados
        ]

    @callback
    def _agenda(self) -> None:
        self._cancela()
        if proximo := min((i.quando for i in self._pendentes() if i.quando), default=None):
            self._solta = async_track_point_in_utc_time(self._hass, self._vence, proximo)

    async def _vence(self, _: datetime) -> None:
        self._solta = None
        agora = dt_util.utcnow()
        vencidos = [(i, i.quando) for i in self._pendentes() if i.quando and i.quando <= agora]
        # Concluir um reagenda os outros, que já venceram: sem marcar todos antes, sairiam em dobro.
        self._avisados.update((item.numero, quando) for item, quando in vencidos)
        for item, quando in vencidos:
            self._avisa(item, agora - quando > ATRASO)
            try:
                await self.conclui(item.numero, True)
            except ErroMemoria as erro:
                _LOGGER.warning("O lembrete avisou, mas não foi marcado: %s", erro)
        self._agenda()


def data(item: Item) -> str:
    """A data do lembrete, no relógio daqui."""
    return f"{dt_util.as_local(item.quando):%d/%m/%Y %H:%M}" if item.quando else ""


def _confere(tipo: str, texto: str) -> str:
    if tipo not in TIPOS:
        raise ErroMemoria("Tipo de memória desconhecido.")
    limpo = uma_linha(texto, MAX_TEXTO + 1)
    if not limpo:
        raise ErroMemoria("Diga o que guardar.")
    if len(limpo) > MAX_TEXTO:
        raise ErroMemoria(f"É longo demais: o limite é de {MAX_TEXTO} letras.")
    if any(regra.search(limpo) for regra in _SEGREDOS) or any(
        _documento(re.sub(r"\D", "", achado.group())) for achado in _NUMERO_LONGO.finditer(limpo)
    ):
        raise ErroMemoria(
            "Isso parece um segredo (senha, chave, cartão ou CPF) e não será guardado."
        )
    return limpo


def _documento(digitos: str) -> bool:
    """CPF ou cartão, pelos dígitos de conferência."""
    if len(set(digitos)) == 1:
        return False
    numeros = [int(d) for d in digitos]
    if len(numeros) == 11:
        return all(
            numeros[n] == sum(d * (n + 1 - i) for i, d in enumerate(numeros[:n])) * 10 % 11 % 10
            for n in (9, 10)
        )
    dobrados = (d * (1 + i % 2) for i, d in enumerate(reversed(numeros)))
    return len(numeros) >= 13 and sum(d - 9 if d > 9 else d for d in dobrados) % 10 == 0


def _termos(pergunta: str) -> list[str]:
    """As palavras que dizem algo, sem acento nem plural; das longas, sai também a última letra."""
    letras = unicodedata.normalize("NFKD", pergunta[:1000].casefold())
    limpa = "".join(c for c in letras if not unicodedata.combining(c))
    termos: dict[str, None] = {}
    for palavra in re.findall(r"[a-z0-9]{3,30}", limpa):
        if palavra in _VAZIAS:
            continue
        raiz = palavra.removesuffix("s") if len(palavra) > 3 else palavra
        termos[raiz[:-1] if len(raiz) > 6 else raiz] = None
    return list(termos)[:12]
