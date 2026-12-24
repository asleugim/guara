"""Uma olhada só na casa inteira, para quem vai dormir, sai ou chega. Não aciona nada."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util

from . import memoria, sistemas, tempo
from .const import CONF_LEITURAS
from .guara import Guara

HORAS = 12


async def confere(hass: HomeAssistant, guara: Guara, contexto: Context) -> dict[str, Any]:
    """O que está ligado, o que foge do normal, o tempo que vem, os lembretes e as rotinas."""
    escolhidas = guara.entry.options.get(CONF_LEITURAS, [])
    amanha = dt_util.start_of_local_day() + timedelta(days=2)
    guardadas = [i for i in guara.memoria.itens if not i.feita]
    resposta: dict[str, Any] = {
        "atencao": sistemas.alertas(hass, escolhidas),
        "ar": sistemas.ambiente(hass, escolhidas),
        "tempo": await tempo.proximas(hass, contexto, HORAS) or "sem leitura",
        "lembretes": [
            {"texto": i.texto, "quando": memoria.data(i)}
            for i in guardadas
            if i.tipo == "lembrete" and i.quando and i.quando < amanha
        ],
        "rotinas": [i.texto for i in guardadas if i.tipo == "rotina"],
    }
    if not guara.permitido:
        return resposta | {"aparelhos": "o controle da casa está desligado: não dá para ver"}
    aparelhos = guara.liberados()
    resposta["ligados"] = [
        {"nome": a.nome, "comodo": a.comodo, "situacao": a.situacao}
        for a in aparelhos
        # Caixa de som parada não está ligada para quem pergunta; TV parada está com a tela acesa.
        if a.ligado and not (a.tipo == "som" and a.situacao == "parada")
    ]
    resposta["sem_contato"] = [a.nome for a in aparelhos if not a.acoes]
    return resposta
