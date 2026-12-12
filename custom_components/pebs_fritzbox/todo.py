"""To-do-Liste „Rückrufe“: offene Rückrufe abhaken (= erledigt), wieder öffnen oder löschen (= kein Rückruf nötig)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import logik
from .const import DOMAIN, SIGNAL_NEU
from .sensor import geraet


async def async_setup_entry(hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([RueckrufListe(entry.runtime_data, entry.entry_id)])


class RueckrufListe(TodoListEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_icon = "mdi:phone-return"
    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM

    def __init__(self, kern: Any, entry_id: str) -> None:
        self._kern = kern
        self._attr_unique_id = f"{entry_id}_rueckrufe"
        self._attr_translation_key = "rueckrufe"
        self._attr_device_info = geraet(entry_id)
        self.entity_id = f"todo.{DOMAIN}_rueckrufe"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()

    @property
    def todo_items(self) -> list[TodoItem]:
        a = self._kern.ansicht
        aus = []
        for r in a.get("offen") or []:
            aus.append(self._eintrag(r, TodoItemStatus.NEEDS_ACTION))
        for r in (a.get("erledigt") or [])[:10]:
            aus.append(self._eintrag(r, TodoItemStatus.COMPLETED))
        return aus

    @staticmethod
    def _eintrag(r: dict[str, Any], status: TodoItemStatus) -> TodoItem:
        teile = [f"{logik.ARTEN.get(r.get('art') or '', 'Anruf')} {(r.get('letzte') or '')[11:16]} Uhr"]
        if int(r.get("anzahl") or 1) > 1:
            teile.append(f"{r['anzahl']} Anrufe")
        if r.get("fuer_namen"):
            teile.append("für " + logik.namen_text(r["fuer_namen"]))
        if r.get("notiz"):
            teile.append(r["notiz"])
        if status == TodoItemStatus.COMPLETED and r.get("erledigt_text"):
            teile.append(r["erledigt_text"])
        zeit = logik.zeit(r.get("letzte"))
        return TodoItem(summary=f"Rückruf: {r.get('wer')}", uid=r["id"], status=status,
                        due=zeit.date() if zeit else None, description=" · ".join(teile))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if not item.uid:
            raise ServiceValidationError("Eintrag ohne Kennung.")
        aktion = "erledigt" if item.status == TodoItemStatus.COMPLETED else "wieder_oeffnen"
        await self._kern.rueckruf_aktion(item.uid, aktion, quelle="todo")

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        for uid in uids:
            r = next((x for x in self._kern.daten["rueckrufe"] if x.get("id") == uid), None)
            if r and r.get("status") == "offen":
                await self._kern.rueckruf_aktion(uid, "ignorieren", quelle="todo")
