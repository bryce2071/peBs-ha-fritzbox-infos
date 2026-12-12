"""Sensoren: offene Rückrufe (Anzahl mit Liste) und letzter Anruf – für Kacheln und Automationen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import logik
from .const import DOMAIN, NAME, SIGNAL_NEU, VERSION


def geraet(entry_id: str) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=NAME, manufacturer="peBs", model="FRITZ!Box-Infos",
                      entry_type=DeviceEntryType.SERVICE, sw_version=VERSION)


async def async_setup_entry(hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback) -> None:
    kern = entry.runtime_data
    async_add_entities([OffeneRueckrufeSensor(kern, entry.entry_id), LetzterAnrufSensor(kern, entry.entry_id)])


class _Basis(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, kern: Any, entry_id: str, schluessel: str) -> None:
        self._kern = kern
        self._attr_unique_id = f"{entry_id}_{schluessel}"
        self._attr_translation_key = schluessel
        self._attr_device_info = geraet(entry_id)
        self.entity_id = f"sensor.{DOMAIN}_{schluessel}"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()


class OffeneRueckrufeSensor(_Basis):
    _attr_icon = "mdi:phone-missed"
    _attr_native_unit_of_measurement = None

    def __init__(self, kern: Any, entry_id: str) -> None:
        super().__init__(kern, entry_id, "offene_rueckrufe")

    @property
    def native_value(self) -> int:
        return len(self._kern.ansicht.get("offen") or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"rueckrufe": [{"wer": r.get("wer"), "nummer": r.get("anzeige"), "zeit": r.get("letzte"),
                               "anzahl": r.get("anzahl"), "fuer": r.get("fuer_namen"), "art": r.get("art")}
                              for r in (self._kern.ansicht.get("offen") or [])[:20]]}


class LetzterAnrufSensor(_Basis):
    _attr_icon = "mdi:phone-log"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, kern: Any, entry_id: str) -> None:
        super().__init__(kern, entry_id, "letzter_anruf")

    @property
    def _a(self) -> dict[str, Any]:
        return (self._kern.ansicht.get("anrufe") or [{}])[0] if self._kern.ansicht.get("anrufe") else {}

    @property
    def native_value(self) -> Any:
        return logik.zeit(self._a.get("zeit"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        a = self._a
        if not a:
            return {}
        zu = a.get("zuordnung") or {}
        return {"art": a.get("art"), "nummer": a.get("anzeige"), "name": a.get("name"), "eigene": a.get("eigene_anzeige"),
                "geraet": a.get("geraet"), "dauer_min": a.get("dauer_min"), "fuer": zu.get("namen") or []}
