"""Einrichtung: nichts einzugeben – der Zugang zur FRITZ!Box kommt aus „FRITZ!Box Tools“, alle Einstellungen
(Personen, Kanäle, Zuordnung) stehen in der Karte."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN, FRITZ_DOMAIN, NAME


class FritzInfosConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if not any((x.data or {}).get("host") for x in self.hass.config_entries.async_entries(FRITZ_DOMAIN)):
            return self.async_abort(reason="keine_fritzbox")
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
