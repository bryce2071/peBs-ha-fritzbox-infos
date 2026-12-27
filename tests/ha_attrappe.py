"""Attrappen der benötigten Home-Assistant-Schnittstellen für Tests ohne Home Assistant.

Nachgebildet ist nur, was die Integration nutzt – so lassen sich Ablauf, Fehlerfälle und Einrichtungsseiten
durchspielen. Ob die echte Home-Assistant-API genau so aussieht, prüfen diese Tests nicht.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import copy
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import Enum, IntFlag, StrEnum
import inspect
import os
import sys
import types
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

ZEITZONE = ZoneInfo("Europe/Berlin")


class Uhr:
    def __init__(self) -> None:
        self.jetzt = datetime(2026, 12, 12, 12, 0, tzinfo=ZEITZONE)

    def utcnow(self) -> datetime:
        return self.jetzt.astimezone(UTC)

    def now(self) -> datetime:
        return self.jetzt.astimezone(ZEITZONE)

    def stellen(self, wert: datetime) -> None:
        self.jetzt = wert

    def vor(self, **dauer: float) -> None:
        self.jetzt += timedelta(**dauer)


UHR = Uhr()


def _modul(name: str, **inhalt: Any) -> types.ModuleType:
    modul = sys.modules.get(name) or types.ModuleType(name)
    for schluessel, wert in inhalt.items():
        setattr(modul, schluessel, wert)
    sys.modules[name] = modul
    if "." in name:
        eltern, _, kurz = name.rpartition(".")
        setattr(_modul(eltern), kurz, modul)
    else:
        modul.__path__ = []  # type: ignore[attr-defined]
    return modul


# ---------------------------------------------------------------- voluptuous


class Marker:
    def __init__(self, schema: str, default: Any = None, description: Any = None) -> None:
        self.schema = schema
        self.default = default
        self.description = description

    def __hash__(self) -> int:
        return hash(self.schema)

    def __eq__(self, anderes: object) -> bool:
        return str(anderes) == self.schema if not isinstance(anderes, Marker) else anderes.schema == self.schema

    def __str__(self) -> str:
        return self.schema


class Required(Marker):
    pass


class Optional(Marker):
    pass


class Schema:
    def __init__(self, schema: dict[Any, Any], extra: Any = None) -> None:
        self.schema = schema
        self.extra = extra

    def __call__(self, daten: Any) -> Any:
        return daten


# ---------------------------------------------------------------- aiohttp (nur, was importiert wird)


class ClientError(Exception):
    pass


@dataclass
class ClientTimeout:
    total: float | None = None


class Antwort:
    def __init__(self, status: int, text: str) -> None:
        self.status = status
        self._text = text

    async def text(self, errors: str = "strict") -> str:
        return self._text

    async def json(self, content_type: Any = None) -> Any:
        import json as _json  # noqa: PLC0415

        return _json.loads(self._text)

    async def __aenter__(self) -> Antwort:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None


class Sitzung:
    """aiohttp-Sitzung: merkt sich Aufrufe und liefert vorgegebene Antworten. GET: Antworten je Teil der Adresse
    (``seiten``: Textstück → (Status, Text) oder Ausnahme)."""

    def __init__(self) -> None:
        self.aufrufe: list[dict[str, Any]] = []
        self.antworten: list[Any] = []
        self.seiten: dict[str, Any] = {}
        self.abrufe: list[str] = []

    def get(self, url: str, *, headers: dict[str, str] | None = None, timeout: Any = None) -> Antwort:
        self.abrufe.append(url)
        for teil, antwort in self.seiten.items():
            if teil in url:
                if isinstance(antwort, Exception):
                    raise antwort
                return Antwort(*antwort)
        return Antwort(404, "nicht gefunden")

    def post(self, url: str, *, data: bytes, headers: dict[str, str], timeout: Any) -> Antwort:
        self.aufrufe.append({"url": url, "data": data.decode("utf-8"), "headers": dict(headers)})
        antwort = self.antworten.pop(0) if self.antworten else (
            200, '{"claude_code_session_id": "s1", "claude_code_session_url": "https://claude.ai/code/s1"}')
        if isinstance(antwort, Exception):
            raise antwort
        return Antwort(*antwort)


SITZUNG = Sitzung()


class _Web:
    class Response:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    class FileResponse(Response):
        def __init__(self, pfad: str, **kwargs: Any) -> None:
            super().__init__(pfad=pfad, **kwargs)

    StreamResponse = Response
    Request = dict


# ---------------------------------------------------------------- core


def callback(funktion: Callable[..., Any]) -> Callable[..., Any]:
    return funktion


class SupportsResponse(StrEnum):
    NONE = "none"
    OPTIONAL = "optional"
    ONLY = "only"


class HomeAssistantError(Exception):
    pass


class ServiceValidationError(HomeAssistantError):
    pass


class Unauthorized(HomeAssistantError):
    def __init__(self, context: Any = None) -> None:
        super().__init__("unauthorized")


@dataclass
class State:
    entity_id: str
    state: str
    attributes: dict[str, Any] = field(default_factory=dict)


class Zustaende:
    def __init__(self) -> None:
        self._werte: dict[str, State] = {}

    def get(self, entity_id: str) -> State | None:
        return self._werte.get(entity_id)

    def setzen(self, entity_id: str, wert: Any, attribute: dict[str, Any] | None = None) -> None:
        self._werte[entity_id] = State(entity_id, str(wert), dict(attribute or {}))

    def async_all(self, domain: str | None = None) -> list[State]:
        return [s for e, s in self._werte.items() if domain is None or e.startswith(domain + ".")]


@dataclass
class Kontext:
    user_id: str | None = None


@dataclass
class ServiceCall:
    domain: str
    service: str
    data: dict[str, Any]
    context: Kontext = field(default_factory=Kontext)


class Dienste:
    def __init__(self) -> None:
        self.registriert: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.aufrufe: list[tuple[str, str, dict[str, Any]]] = []
        self.fehler: dict[tuple[str, str], Exception] = {}

    def has_service(self, domain: str, dienst: str) -> bool:
        return (domain, dienst) in self.registriert

    def async_services_for_domain(self, domain: str) -> dict[str, Any]:
        return {d: h for (dom, d), h in self.registriert.items() if dom == domain}

    def anmelden(self, domain: str, dienst: str) -> None:
        """Fremden Dienst (z. B. notify.mobile_app_…) anmelden – Aufrufe werden nur aufgezeichnet."""

        async def aufzeichnen(call: ServiceCall) -> None:
            return None

        self.registriert[(domain, dienst)] = (aufzeichnen, None)

    def von(self, domain: str, dienst: str | None = None) -> list[dict[str, Any]]:
        return [d for (dom, s, d) in self.aufrufe if dom == domain and (dienst is None or s == dienst)]

    def async_register(self, domain: str, dienst: str, handler: Callable[..., Any], schema: Any = None,
                       supports_response: Any = None) -> None:
        self.registriert[(domain, dienst)] = (handler, supports_response)

    async def async_call(self, domain: str, dienst: str, daten: dict[str, Any], blocking: bool = False,
                         return_response: bool = False, user_id: str | None = None) -> Any:
        handler, _ = self.registriert[(domain, dienst)]
        self.aufrufe.append((domain, dienst, copy.deepcopy(dict(daten))))
        if (domain, dienst) in self.fehler:
            raise self.fehler[(domain, dienst)]
        return await handler(ServiceCall(domain, dienst, dict(daten), Kontext(user_id)))


class Bus:
    """Ereignisse (hass.bus): anmelden und auslösen."""

    def __init__(self) -> None:
        self.hoerer: dict[str, list[Callable[..., Any]]] = {}
        self.gefeuert: list[tuple[str, dict[str, Any]]] = []

    def async_listen(self, art: str, hoerer: Callable[..., Any]) -> Callable[[], None]:
        self.hoerer.setdefault(art, []).append(hoerer)

        def abmelden() -> None:
            if hoerer in self.hoerer.get(art, []):
                self.hoerer[art].remove(hoerer)

        return abmelden

    def async_fire(self, art: str, daten: dict[str, Any] | None = None) -> None:
        self.gefeuert.append((art, dict(daten or {})))
        for hoerer in list(self.hoerer.get(art, [])):
            hoerer(SimpleNamespace(event_type=art, data=dict(daten or {})))


class Konfiguration:
    def __init__(self, ordner: str) -> None:
        self.config_dir = ordner

    def path(self, *teile: str) -> str:
        return os.path.join(self.config_dir, *teile)


class ConfigEntryState(Enum):
    LOADED = "loaded"
    NOT_LOADED = "not_loaded"


class ConfigEntry:
    def __init__(self, hass: FakeHass, options: dict[str, Any], *, domain: str = "pebs_fritzbox",
                 entry_id: str = "eintrag1", data: dict[str, Any] | None = None, title: str = "",
                 source: str = "user") -> None:
        self.hass = hass
        self.domain = domain
        self.entry_id = entry_id
        self.title = title or domain
        self.options = options
        self.data = data or {}
        self.runtime_data: Any = None
        self.state = ConfigEntryState.LOADED if domain != "pebs_fritzbox" else ConfigEntryState.NOT_LOADED
        self.source = source
        self.disabled_by = None
        self.beim_entladen: list[Callable[[], Any]] = []
        self.aufgaben: list[asyncio.Task[Any]] = []

    def __class_getitem__(cls, _: Any) -> type[ConfigEntry]:
        return cls

    def async_on_unload(self, funktion: Callable[[], Any]) -> None:
        self.beim_entladen.append(funktion)

    def add_update_listener(self, zuhoerer: Any) -> Callable[[], None]:
        return lambda: None

    def async_create_background_task(self, hass: Any, ziel: Any, name: str) -> asyncio.Task[Any]:
        aufgabe = asyncio.get_event_loop().create_task(ziel)
        self.aufgaben.append(aufgabe)
        return aufgabe


class Eintraege:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self.liste: list[ConfigEntry] = []
        self.aktualisiert: list[dict[str, Any]] = []

    def async_entries(self, domain: str | None = None) -> list[ConfigEntry]:
        return [e for e in self.liste if domain is None or e.domain == domain]

    def async_get_entry(self, entry_id: str) -> ConfigEntry | None:
        return next((e for e in self.liste if e.entry_id == entry_id), None)

    def async_update_entry(self, entry: ConfigEntry, *, options: dict[str, Any]) -> None:
        entry.options = options
        self.aktualisiert.append(options)

    async def async_forward_entry_setups(self, entry: ConfigEntry, plattformen: list[Any]) -> None:
        for plattform in plattformen:
            modul = __import__(f"custom_components.pebs_fritzbox.{plattform}", fromlist=["x"])
            neue: list[Any] = []
            await modul.async_setup_entry(self._hass, entry, lambda e, neue=neue: neue.extend(e))
            for entitaet in neue:
                entitaet.hass = self._hass
                await entitaet.async_added_to_hass()
                entitaet.async_write_ha_state()
                self._hass.entitaeten[entitaet.entity_id] = entitaet

    async def async_unload_platforms(self, entry: ConfigEntry, plattformen: list[Any]) -> bool:
        return True

    async def async_reload(self, entry_id: str) -> None:
        pass


class Http:
    def __init__(self) -> None:
        self.pfade: list[Any] = []
        self.ansichten: list[Any] = []

    async def async_register_static_paths(self, pfade: list[Any]) -> None:
        self.pfade.extend(pfade)

    def register_view(self, ansicht: Any) -> None:
        self.ansichten.append(ansicht)


@dataclass
class Benutzer:
    name: str
    is_admin: bool


class Auth:
    def __init__(self) -> None:
        self.benutzer = {"admin": Benutzer("Peter", True), "kind": Benutzer("Kind", False)}

    async def async_get_user(self, user_id: str) -> Benutzer | None:
        return self.benutzer.get(user_id)


class FakeHass:
    def __init__(self, ordner: str) -> None:
        self.states = Zustaende()
        self.services = Dienste()
        self.bus = Bus()
        self.config = Konfiguration(ordner)
        self.config_entries = Eintraege(self)
        self.http = Http()
        self.auth = Auth()
        self.data: dict[str, Any] = {}
        self.intervalle: list[Callable[..., Any]] = []
        self.spaeter: list[tuple[float, Callable[..., Any]]] = []
        self.signale: dict[str, list[Callable[[], None]]] = {}
        self.entitaeten: dict[str, Any] = {}
        self.extra_js: list[str] = []
        self.ws_befehle: list[Any] = []
        self.speicher: dict[str, Any] = {}

    async def async_add_executor_job(self, funktion: Callable[..., Any], *args: Any) -> Any:
        return funktion(*args)

    def async_create_task(self, koroutine: Any, *_: Any, **__: Any) -> Any:
        self.aufgaben = getattr(self, "aufgaben", [])
        self.aufgaben.append(koroutine)
        return koroutine

    async def spaeter_ausloesen(self, *, nur_bis: float | None = None) -> int:
        """Alle mit async_call_later geplanten Aufrufe ausführen (Uhr vorstellen). Gibt die Anzahl zurück."""
        anzahl = 0
        while self.spaeter:
            verzoegerung, aktion = self.spaeter.pop(0)
            if nur_bis is not None and verzoegerung > nur_bis:
                continue
            UHR.vor(seconds=verzoegerung)
            ergebnis = aktion(UHR.now())
            if inspect.iscoroutine(ergebnis):
                await ergebnis
            anzahl += 1
        return anzahl


def async_track_time_interval(hass: FakeHass, aktion: Callable[..., Any], intervall: Any) -> Callable[[], None]:
    hass.intervalle.append(aktion)
    return lambda: hass.intervalle.remove(aktion) if aktion in hass.intervalle else None


def async_call_later(hass: FakeHass, verzoegerung: float, aktion: Callable[..., Any]) -> Callable[[], None]:
    eintrag = (verzoegerung, aktion)
    hass.spaeter.append(eintrag)

    def abbrechen() -> None:
        if eintrag in hass.spaeter:
            hass.spaeter.remove(eintrag)

    return abbrechen


def async_dispatcher_send(hass: FakeHass, signal: str) -> None:
    for rueckruf in list(hass.signale.get(signal, [])):
        rueckruf()


def async_dispatcher_connect(hass: FakeHass, signal: str, rueckruf: Callable[[], None]) -> Callable[[], None]:
    hass.signale.setdefault(signal, []).append(rueckruf)
    return lambda: hass.signale[signal].remove(rueckruf)


def async_get_clientsession(hass: FakeHass, verify_ssl: bool = True) -> Sitzung:
    return SITZUNG


class Store:
    def __init__(self, hass: FakeHass, version: int, schluessel: str) -> None:
        self.hass = hass
        self.schluessel = schluessel

    async def async_load(self) -> Any:
        return copy.deepcopy(self.hass.speicher.get(self.schluessel))

    def async_delay_save(self, funktion: Callable[[], Any], verzoegerung: float = 0) -> None:
        self.hass.speicher[self.schluessel] = copy.deepcopy(funktion())

    async def async_save(self, daten: Any) -> None:
        self.hass.speicher[self.schluessel] = copy.deepcopy(daten)

    async def async_remove(self) -> None:
        self.hass.speicher.pop(self.schluessel, None)


def add_extra_js_url(hass: FakeHass, url: str) -> None:
    hass.extra_js.append(url)


def remove_extra_js_url(hass: FakeHass, url: str) -> None:
    hass.extra_js.remove(url)


@dataclass
class StaticPathConfig:
    url_path: str
    path: str
    cache_headers: bool = True


class HomeAssistantView:
    url = ""
    name = ""
    requires_auth = True

    def json(self, daten: Any, status_code: int = 200) -> dict[str, Any]:
        return {"json": daten, "status": status_code}


# ---------------------------------------------------------------- Flows


class FlowHandler:
    hass: FakeHass

    def async_show_form(self, *, step_id: str, data_schema: Any = None, errors: dict[str, str] | None = None,
                        description_placeholders: dict[str, str] | None = None, **_: Any) -> dict[str, Any]:
        return {"type": "form", "step_id": step_id, "data_schema": data_schema, "errors": errors or {},
                "description_placeholders": description_placeholders}

    def async_show_menu(self, *, step_id: str, menu_options: list[str]) -> dict[str, Any]:
        return {"type": "menu", "step_id": step_id, "menu_options": menu_options}

    def async_create_entry(self, *, data: Any, title: str | None = None, options: Any = None,
                           **_: Any) -> dict[str, Any]:
        return {"type": "create_entry", "title": title, "data": data, "options": options}

    def async_abort(self, *, reason: str) -> dict[str, Any]:
        return {"type": "abort", "reason": reason}


class ConfigFlow(FlowHandler):
    def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.domain = domain

    def _async_current_entries(self) -> list[ConfigEntry]:
        return self.hass.config_entries.async_entries(self.domain or "")

    async def async_set_unique_id(self, unique_id: str) -> None:
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self) -> None:
        if self._async_current_entries():
            raise AbbruchFlow("already_configured")


class AbbruchFlow(Exception):
    """Wie AbortFlow in Home Assistant."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class OptionsFlow(FlowHandler):
    config_entry: ConfigEntry


# ---------------------------------------------------------------- Entitäten


class Entity:
    hass: Any = None
    entity_id: str | None = None
    _attr_has_entity_name = False
    _attr_should_poll = True
    _attr_unique_id: str | None = None
    _attr_device_info: Any = None
    _attr_icon: str | None = None
    extra_state_attributes: Any = None

    async def async_added_to_hass(self) -> None:
        pass

    def async_on_remove(self, funktion: Callable[[], None]) -> None:
        self.__dict__.setdefault("_beim_entfernen", []).append(funktion)

    def async_write_ha_state(self) -> None:
        wert = getattr(self, "native_value", None)
        if hasattr(self, "todo_items"):
            wert = len([i for i in self.todo_items if i.status == TodoItemStatus.NEEDS_ACTION])
        self.hass.states.setzen(self.entity_id, wert, dict(self.extra_state_attributes or {}))


class SensorEntity(Entity):
    native_value: Any = None


class SensorDeviceClass(StrEnum):
    TIMESTAMP = "timestamp"
    ENUM = "enum"


class TodoItemStatus(StrEnum):
    NEEDS_ACTION = "needs_action"
    COMPLETED = "completed"


@dataclass
class TodoItem:
    summary: str | None = None
    uid: str | None = None
    status: TodoItemStatus | None = None
    due: date | datetime | None = None
    description: str | None = None


class TodoListEntityFeature(IntFlag):
    CREATE_TODO_ITEM = 1
    DELETE_TODO_ITEM = 2
    UPDATE_TODO_ITEM = 4
    MOVE_TODO_ITEM = 8
    SET_DUE_DATE_ON_ITEM = 16


class TodoListEntity(Entity):
    _attr_supported_features = 0


class Platform(StrEnum):
    SENSOR = "sensor"
    TODO = "todo"


class DeviceEntryType(StrEnum):
    SERVICE = "service"


@dataclass(kw_only=True)
class DeviceInfo:
    identifiers: set[tuple[str, str]]
    name: str
    manufacturer: str | None = None
    model: str | None = None
    entry_type: DeviceEntryType | None = None
    sw_version: str | None = None


class _Selektor:
    def __init__(self, konfig: Any = None) -> None:
        self.konfig = konfig or {}


class TextSelectorType(StrEnum):
    PASSWORD = "password"


class SelectSelectorMode(StrEnum):
    DROPDOWN = "dropdown"
    LIST = "list"


def _konfig(**werte: Any) -> dict[str, Any]:
    return dict(werte)


def _ws_befehl(schema: Any) -> Callable[[Any], Any]:
    def merken(funktion: Any) -> Any:
        funktion.ws_schema = schema  # für den Test: „id“ ist in Home Assistant die Nummer der Nachricht
        return funktion
    return merken


@dataclass
class RegisterEintrag:
    entity_id: str
    platform: str
    config_entry_id: str | None = None


@dataclass
class GeraetEintrag:
    name: str
    name_by_user: str | None = None


class Register:
    def __init__(self) -> None:
        self.entitaeten: dict[str, RegisterEintrag] = {}
        self.geraete: dict[str, list[GeraetEintrag]] = {}

    def async_get(self, entity_id: str) -> RegisterEintrag | None:
        return self.entitaeten.get(entity_id)


REGISTER = Register()


def slugify(text_: str) -> str:
    import re as _re  # noqa: PLC0415

    t = str(text_ or "").lower()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        t = t.replace(a, b)
    return _re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def installieren() -> None:
    """Attrappen als Module registrieren."""
    _modul("voluptuous", Required=Required, Optional=Optional, Schema=Schema, Marker=Marker,
           ALLOW_EXTRA="allow_extra")
    _modul("aiohttp", ClientError=ClientError, ClientTimeout=ClientTimeout, web=_Web)
    _modul("homeassistant")
    _modul("homeassistant.const", Platform=Platform)
    _modul("homeassistant.core", callback=callback, HomeAssistant=FakeHass, ServiceCall=ServiceCall,
           ServiceResponse=dict, SupportsResponse=SupportsResponse, State=State)
    _modul("homeassistant.exceptions", HomeAssistantError=HomeAssistantError,
           ServiceValidationError=ServiceValidationError, Unauthorized=Unauthorized)
    _modul("homeassistant.config_entries", ConfigEntry=ConfigEntry, ConfigEntryState=ConfigEntryState,
           ConfigFlow=ConfigFlow, ConfigFlowResult=dict, OptionsFlow=OptionsFlow)
    _modul("homeassistant.components")
    _modul("homeassistant.components.frontend", add_extra_js_url=add_extra_js_url,
           remove_extra_js_url=remove_extra_js_url)
    _modul("homeassistant.components.websocket_api", websocket_command=_ws_befehl, async_response=lambda f: f,
           async_register_command=lambda hass, befehl: hass.ws_befehle.append(befehl), ActiveConnection=object,
           ERR_UNAUTHORIZED="unauthorized", event_message=lambda kennung, daten: {"id": kennung, "event": daten})
    _modul("homeassistant.components.http", StaticPathConfig=StaticPathConfig, HomeAssistantView=HomeAssistantView)
    _modul("homeassistant.components.sensor", SensorEntity=SensorEntity, SensorDeviceClass=SensorDeviceClass)
    _modul("homeassistant.components.todo", TodoItem=TodoItem, TodoItemStatus=TodoItemStatus,
           TodoListEntity=TodoListEntity, TodoListEntityFeature=TodoListEntityFeature)
    _modul("homeassistant.helpers")
    _modul("homeassistant.helpers.config_validation",
           config_entry_only_config_schema=lambda domain: {"nur_eintraege": domain})
    _modul("homeassistant.helpers.typing", ConfigType=dict)
    _modul("homeassistant.helpers.aiohttp_client", async_get_clientsession=async_get_clientsession)
    _modul("homeassistant.helpers.dispatcher", async_dispatcher_send=async_dispatcher_send,
           async_dispatcher_connect=async_dispatcher_connect)
    _modul("homeassistant.helpers.start", async_at_started=lambda hass, aktion: (aktion(hass), lambda: None)[1])
    _modul("homeassistant.helpers.event", async_call_later=async_call_later,
           async_track_time_interval=async_track_time_interval)
    _modul("homeassistant.helpers.storage", Store=Store)
    _modul("homeassistant.helpers.device_registry", DeviceInfo=DeviceInfo, DeviceEntryType=DeviceEntryType,
           async_get=lambda hass: REGISTER,
           async_entries_for_config_entry=lambda reg, entry_id: reg.geraete.get(entry_id, []))
    _modul("homeassistant.helpers.entity_registry", async_get=lambda hass: REGISTER)
    _modul("homeassistant.helpers.entity_platform", AddEntitiesCallback=Callable)
    _modul("homeassistant.helpers.selector", BooleanSelector=_Selektor, TextSelector=_Selektor,
           TextSelectorConfig=_konfig, TextSelectorType=TextSelectorType, SelectSelector=_Selektor,
           SelectSelectorConfig=_konfig, SelectOptionDict=_konfig, SelectSelectorMode=SelectSelectorMode)
    _modul("homeassistant.util", slugify=slugify)
    _modul("homeassistant.util.dt", utcnow=UHR.utcnow, now=UHR.now, UTC=UTC)
