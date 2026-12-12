"""Gemeinsame Hilfen: Attrappen laden, Beispieldaten der FRITZ!Box bauen.

Die Beispieldaten sind im Aufbau den echten Antworten der FRITZ!Box nachgebildet (Anrufliste calllist.lua,
Telefonbuch, X_AVM-DE_GetNumbers, Anrufmonitor); alle Namen und Nummern sind frei erfunden.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ha_attrappe  # noqa: E402

ha_attrappe.installieren()

PAKET = Path(__file__).resolve().parents[1] / "custom_components" / "pebs_fritzbox"
ZONE = ZoneInfo("Europe/Berlin")

# Frei erfundene Nummern
FESTNETZ_A = "0711999001"  # eigene Nummer, gehört Person A
FESTNETZ_B = "0711999002"  # eigene Nummer, gehört Person B
HAUPT = "0711999000"  # gemeinsame Nummer
MAX = "01701110001"  # Anrufer im Telefonbuch „Arbeit B“
OMA = "0711555123"  # Anrufer im Telefonbuch, als Ortsnummer gespeichert
FREMD = "01529998877"  # unbekannter Anrufer


def anruf(kennung: int, typ: int, datum: str, *, gegen: str = "", eigene: str = HAUPT, name: str = "",
          geraet: str = "", port: int = -1, dauer: str = "0:00", pfad: str = "") -> str:
    if typ == 3:
        nummern = f"<Called>{gegen}</Called><Caller>{eigene}</Caller><CallerNumber>{eigene}</CallerNumber>"
    else:
        nummern = f"<Caller>{gegen}</Caller><Called>{eigene}</Called><CalledNumber>{eigene}</CalledNumber>"
    return (f"<Call><Id>{kennung}</Id><Type>{typ}</Type>{nummern}<Name>{name}</Name><Numbertype>sip</Numbertype>"
            f"<Device>{geraet}</Device><Port>{port}</Port><Date>{datum}</Date><Duration>{dauer}</Duration>"
            f"<Count></Count><Path>{pfad}</Path></Call>")


def anrufliste(*anrufe: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<root><timestamp>1765000000</timestamp>'
            + "".join(anrufe) + "</root>")


def telefonbuch(name: str, kontakte: list[tuple[str, list[str]]]) -> str:
    teile = []
    for i, (kname, nummern) in enumerate(kontakte):
        nr = "".join(f'<number type="home" prio="1" id="{j}">{n}</number>' for j, n in enumerate(nummern))
        teile.append(f"<contact><category>0</category><person><realName>{kname}</realName></person>"
                     f"<uniqueid>{i}</uniqueid><telephony nid=\"{len(nummern)}\">{nr}</telephony></contact>")
    return f'<?xml version="1.0" encoding="utf-8"?><phonebooks><phonebook name="{name}">{"".join(teile)}</phonebook></phonebooks>'


def nummernliste(*nummern: tuple[str, str]) -> str:
    items = "".join(f"<Item><Number>{n}</Number><Type>eVoIP</Type><Index>{i}</Index><Name>{name}</Name></Item>"
                    for i, (n, name) in enumerate(nummern))
    return f'<?xml version="1.0"?><List>{items}</List>'


def zeit(tag: int, stunde: int, minute: int) -> datetime:
    return datetime(2026, 12, tag, stunde, minute, tzinfo=ZONE)


def datum(tag: int, stunde: int, minute: int) -> str:
    return f"{tag:02d}.12.26 {stunde:02d}:{minute:02d}"


def personen() -> list[dict[str, Any]]:
    return [
        {"id": "anna", "name": "Anna", "person": "person.anna", "app": ["mobile_app_handy_anna"],
         "whatsapp": "491701230001", "whatsapp_an": False, "mail": "anna@example.org", "mail_an": False,
         "assistent": True, "rueckfall": True, "woerter": ["Anna"], "aktiv": True},
        {"id": "bert", "name": "Bert", "person": "person.bert", "app": ["mobile_app_handy_bert"],
         "whatsapp": "491701230002", "whatsapp_an": True, "mail": "bert@example.org", "mail_an": True,
         "assistent": True, "rueckfall": True, "woerter": ["Bert"], "aktiv": True},
    ]


# ---------------------------------------------------------------- Home Assistant und asynchrone Tests ohne Zusatzpaket

import pytest  # noqa: E402


@pytest.fixture
def hass(tmp_path: Path) -> Any:
    ha_attrappe.UHR.stellen(zeit(12, 11, 0))
    ha_attrappe.REGISTER.entitaeten.clear()
    ha_attrappe.REGISTER.geraete.clear()
    return ha_attrappe.FakeHass(str(tmp_path))


def pytest_configure(config: Any) -> None:
    config.addinivalue_line("markers", "asyncio: Test läuft in einer eigenen Ereignisschleife")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: Any) -> bool | None:
    import asyncio  # noqa: PLC0415
    import inspect  # noqa: PLC0415

    if not inspect.iscoroutinefunction(pyfuncitem.obj):
        return None
    argumente = {name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames}  # noqa: SLF001
    asyncio.run(pyfuncitem.obj(**argumente))
    return True
