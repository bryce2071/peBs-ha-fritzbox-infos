"""Diagnose für peBs FRITZ!Box-Infos (Geräte & Dienste → peBs FRITZ!Box-Infos → ⋮ → Diagnose herunterladen).

Ohne Namen, Rufnummern und Adressen. Dazu ein Ladeversuch einer schon abgehörten Aufnahme des Anrufbeantworters – sie
wird dabei weder verändert noch gespeichert.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import VERSION


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    kern = getattr(entry, "runtime_data", None)
    if kern is None:
        return {"version": VERSION, "geladen": False}
    return await kern.async_diagnose()
