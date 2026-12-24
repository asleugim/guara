"""As memórias em listas comuns do Home Assistant, para ver, corrigir e apagar."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import EntidadeGuara
from .guara import Guara, GuaraEntry
from .memoria import LEMBRETE, TIPOS, ErroMemoria


async def async_setup_entry(
    hass: HomeAssistant, entry: GuaraEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Cria uma lista por tipo."""
    async_add_entities([Lista(entry.runtime_data, tipo) for tipo in TIPOS])


class Lista(EntidadeGuara, TodoListEntity):
    """Um tipo de memória. Marcar como concluída tira de uso sem apagar."""

    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, guara: Guara, tipo: str) -> None:
        super().__init__(guara, f"memoria_{tipo}")
        self._tipo = tipo
        if tipo == LEMBRETE:
            self._attr_supported_features |= TodoListEntityFeature.SET_DUE_DATETIME_ON_ITEM

    @property
    def available(self) -> bool:
        """Depende do arquivo, não da TV box."""
        return self.guara.memoria.pronta

    @property
    def todo_items(self) -> list[TodoItem]:
        """As memórias deste tipo."""
        return [
            TodoItem(
                uid=str(i.numero),
                summary=i.texto,
                due=dt_util.as_local(i.quando) if i.quando else None,
                status=TodoItemStatus.COMPLETED if i.feita else TodoItemStatus.NEEDS_ACTION,
            )
            for i in self.guara.memoria.itens
            if i.tipo == self._tipo
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Guarda o que foi escrito na lista."""
        await self.guara.memoria.grava(self._tipo, item.summary or "", _quando(item))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Corrige o texto ou a data, ou marca como concluída."""
        memoria = self.guara.memoria
        antiga = next((i for i in memoria.itens if str(i.numero) == item.uid), None)
        if antiga is None:
            raise ErroMemoria("Não achei essa memória.")
        texto, quando = item.summary or antiga.texto, _quando(item)
        feita = item.status == TodoItemStatus.COMPLETED
        if (texto, quando) != (antiga.texto, antiga.quando):
            await memoria.grava(self._tipo, texto, quando, troca=antiga.numero)
            if feita:
                await memoria.conclui(antiga.numero, True)
        elif feita != antiga.feita:
            await memoria.conclui(antiga.numero, feita)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Apaga de vez."""
        for uid in uids:
            await self.guara.memoria.apaga(int(uid))


def _quando(item: TodoItem) -> datetime | None:
    # A lista de lembretes só aceita data com hora; as outras não têm data.
    return dt_util.as_utc(item.due) if item.due else None
