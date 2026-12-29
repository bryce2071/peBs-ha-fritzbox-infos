"""peBs FRITZ!Box-Infos – Anrufe der FRITZ!Box in Home Assistant, mit Rückruf-Erinnerung an die passende Person.

Holt die Anrufliste der FRITZ!Box (mit dem Zugang der Integration „FRITZ!Box Tools“; sofort nach dem Auflegen über
den Anrufmonitor, sonst regelmäßig), ordnet jeden verpassten Anruf der passenden Person zu (festgelegt, angerufene
Nummer, Telefonbuch, frühere Gespräche, Name – sonst an alle) und meldet ihn per Home-Assistant-App (mit Knöpfen
Zurückrufen, Erledigt, Mache ich), WhatsApp und E-Mail. Offene Rückrufe stehen in der Karte
``custom:pebs-fritzbox-karte`` (wird automatisch auf allen Dashboards geladen), in einer To-do-Liste und im peBs
Assistent unter „Zu entscheiden“. Wer über die FRITZ!Box zurückruft, muss nichts abhaken.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aiohttp import web
import voluptuous as vol
from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.typing import ConfigType

from .const import (
    AB_URL,
    DIENST_AB,
    DIENST_AKTUALISIEREN,
    DIENST_ASSISTENT_ENTSCHEIDEN,
    DIENST_ASSISTENT_OFFEN,
    DIENST_DATEN,
    DIENST_EINSTELLUNGEN,
    DIENST_REGEL,
    DIENST_RUECKRUF,
    DIENST_SPERRLISTE,
    DIENST_EINTRAG_ERLEDIGT,
    DIENST_TEST,
    DIENST_WAEHLEN,
    DOMAIN,
    KARTE_URL,
    NAME,
    NUR_ADMIN,
    NUR_ANTWORT,
    SIGNAL_NEU,
    SPEICHER_SCHLUESSEL,
    SPEICHER_VERSION,
    STATIC_URL,
    WS_ABO,
    WS_DATEN,
)
from .kern import FritzKern

PLATFORMS = [Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
DIENSTE = (DIENST_AKTUALISIEREN, DIENST_DATEN, DIENST_EINSTELLUNGEN, DIENST_RUECKRUF, DIENST_REGEL, DIENST_TEST,
           DIENST_WAEHLEN, DIENST_ASSISTENT_OFFEN, DIENST_ASSISTENT_ENTSCHEIDEN, DIENST_AB, DIENST_EINTRAG_ERLEDIGT,
           DIENST_SPERRLISTE)
# Geprüft wird im Kern selbst (Einstellungen sind ein verschachteltes Objekt).
_DIENST_SCHEMA = vol.Schema({}, extra=vol.ALLOW_EXTRA)

type FritzConfigEntry = ConfigEntry[FritzKern]


def _geladen(hass: HomeAssistant) -> FritzKern | None:
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED:
            return eintrag.runtime_data
    return None


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste und Websocket-Befehle einmalig anmelden (sie greifen auf den geladenen Eintrag zu)."""

    async def _ausfuehren(call: ServiceCall) -> ServiceResponse:
        kern = _geladen(hass)
        if kern is None:
            raise ServiceValidationError(f"{NAME} ist nicht eingerichtet oder noch nicht geladen.")
        if call.service in NUR_ADMIN and call.context.user_id:
            benutzer = await hass.auth.async_get_user(call.context.user_id)
            if not (benutzer and benutzer.is_admin):
                raise Unauthorized(context=call.context)
        return await kern.async_dienst(call.service, dict(call.data))

    for name in DIENSTE:
        hass.services.async_register(
            DOMAIN, name, _ausfuehren, schema=_DIENST_SCHEMA,
            supports_response=SupportsResponse.ONLY if name in NUR_ANTWORT else SupportsResponse.OPTIONAL,
        )
    websocket_api.async_register_command(hass, ws_daten)
    websocket_api.async_register_command(hass, ws_abonnieren)
    hass.http.register_view(AbAufnahme(hass))
    return True


class AbAufnahme(HomeAssistantView):
    """Aufnahme einer Nachricht des Anrufbeantworters als WAV – mit Anmeldung oder signierter Adresse
    (auth/sign_path), damit ein <audio>-Element sie abspielen kann."""

    url = AB_URL + "/{tam}/{nachricht}"
    name = "api:pebs_fritzbox:ab"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, tam: str, nachricht: str) -> web.StreamResponse:
        kern = _geladen(self.hass)
        if kern is None or not tam.isdigit() or not nachricht.isdigit():
            return web.Response(status=404, text="Nicht gefunden")
        try:
            daten = await kern.async_ab_audio(int(tam), int(nachricht))
        except Exception as err:  # noqa: BLE001 – Fehler der Box als Text zurück
            return web.Response(status=502, text=str(err)[:300])
        return web.Response(body=daten, content_type="audio/wav", headers={"Cache-Control": "no-store"})


@websocket_api.websocket_command({vol.Required("type"): WS_DATEN})
@callback
def ws_daten(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    kern = _geladen(hass)
    if kern is None:
        connection.send_error(msg["id"], "nicht_geladen", f"{NAME} ist nicht eingerichtet oder noch nicht geladen.")
        return
    connection.send_result(msg["id"], kern.ansicht)


@websocket_api.websocket_command({vol.Required("type"): WS_ABO})
@callback
def ws_abonnieren(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Meldet der Karte jede Änderung (die Karte holt dann die Daten neu)."""

    @callback
    def neu() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"neu": True}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_NEU, neu)
    connection.send_result(msg["id"])


async def async_setup_entry(hass: HomeAssistant, entry: FritzConfigEntry) -> bool:
    kern = FritzKern(hass, entry)
    await kern.async_laden()
    entry.runtime_data = kern
    entry.async_on_unload(kern.async_stop)
    await _karte_anmelden(hass)
    entry.async_on_unload(lambda: _karte_abmelden(hass))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await kern.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FritzConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FritzConfigEntry) -> None:
    from homeassistant.helpers.storage import Store  # noqa: PLC0415

    await Store(hass, SPEICHER_VERSION, SPEICHER_SCHLUESSEL).async_remove()


async def _karte_anmelden(hass: HomeAssistant) -> None:
    """Karte ausliefern und auf allen Dashboards laden (keine Dashboard-Ressource nötig)."""
    merker = hass.data.setdefault(DOMAIN, {})
    if not merker.get("statisch"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
        )
        merker["statisch"] = True
    frontend.add_extra_js_url(hass, KARTE_URL)
    merker["karte"] = True


def _karte_abmelden(hass: HomeAssistant) -> None:
    merker = hass.data.setdefault(DOMAIN, {})
    if merker.pop("karte", False):
        frontend.remove_extra_js_url(hass, KARTE_URL)
