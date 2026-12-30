"""Ablauf mit Home-Assistant-Attrappe: Abruf, Meldungen (App, WhatsApp, E-Mail), Knöpfe der App, Ruhezeit,
Erinnerung, Dienste, peBs Assistent, To-do-Liste, Anrufmonitor – und die Beispiel-Ansicht für den Kartentest."""

from __future__ import annotations

import asyncio
import html
import json
from pathlib import Path
from typing import Any

import ha_attrappe
from conftest import (
    FESTNETZ_A,
    ab_liste_xml,
    ab_nachricht,
    ab_nachrichten_xml,
    alaw_wav,
    FESTNETZ_B,
    FREMD,
    HAUPT,
    MAX,
    OMA,
    anruf,
    anrufliste,
    datum,
    nummernliste,
    personen,
    zeit,
)
import pytest

from custom_components import pebs_fritzbox
from custom_components.pebs_fritzbox import logik
from custom_components.pebs_fritzbox import kern as kern_modul, melden
from custom_components.pebs_fritzbox.const import DOMAIN, VERSION
from custom_components.pebs_fritzbox.fritz import FritzFehler


class Box:
    """Nachbau der FRITZ!Box (statt fritzconnection)."""

    liste = anrufliste()
    fehler: Exception | None = None
    abrufe: list[Any] = []
    gewaehlt: list[str] = []

    def __init__(self, host: str, port: Any, benutzer: str, kennwort: str, ssl: bool = False) -> None:
        self.host, self.port, self.benutzer, self.kennwort, self.ssl = host, port, benutzer, kennwort, ssl

    def gleich(self, *werte: Any) -> bool:
        return werte == (self.host, self.port, self.benutzer, self.kennwort, self.ssl)

    def anrufliste(self, anzahl: int = 60) -> str:
        Box.abrufe.append(anzahl)
        if Box.fehler:
            raise Box.fehler
        return Box.liste

    def eigene_nummern(self) -> str:
        return nummernliste((FESTNETZ_A, ""), (FESTNETZ_B, ""), (HAUPT, ""))

    def telefonbuecher(self) -> list[dict[str, Any]]:
        return [{"id": "0", "name": "Telefonbuch", "kontakte": [{"name": "Oma", "nummern": ["555123"]}]},
                {"id": "1", "name": "Arbeit B", "kontakte": [{"name": "Max Muster", "nummern": [MAX]}]}]

    sperren: list[tuple[int, str, str]] = []  # Kennung, Name, Nummer
    sperr_fehler: Exception | None = None

    def sperrliste(self) -> str:
        return "<phonebooks><phonebook>" + "".join(
            f"<contact><person><realName>{html.escape(n)}</realName></person><telephony><number>{nr}</number></telephony>"
            f"<uniqueid>{u}</uniqueid></contact>" for u, n, nr in Box.sperren) + "</phonebook></phonebooks>"

    def sperre_setzen(self, xml: str) -> None:
        import xml.etree.ElementTree as ET

        if Box.sperr_fehler:
            raise Box.sperr_fehler
        k = ET.fromstring(xml)
        uid = max([x[0] for x in Box.sperren], default=0) + 1
        Box.sperren = [*Box.sperren, (uid, k.findtext("person/realName"), k.findtext("telephony/number"))]

    def sperre_loeschen(self, uid: int) -> None:
        Box.sperren = [x for x in Box.sperren if x[0] != uid]

    def info(self) -> dict[str, str]:
        return {"modell": "FRITZ!Box Beispiel", "firmware": "8.0"}

    def waehlen(self, nummer: str) -> None:
        Box.gewaehlt.append(nummer)

    ab = ab_nachrichten_xml()
    ab_aufrufe: list[Any] = []

    def ab_liste(self) -> str:
        return ab_liste_xml()

    def ab_nachrichten(self, tam: int) -> str:
        Box.ab_aufrufe.append(("liste", tam))
        return Box.ab

    def ab_datei(self, pfad: str) -> bytes:
        Box.ab_aufrufe.append(("datei", pfad))
        return alaw_wav(bytes([0xD5, 0x55] * 4))

    def ab_loeschen(self, tam: int, nachricht: int) -> None:
        Box.ab_aufrufe.append(("loeschen", tam, nachricht))
        Box.ab = Box.ab.replace(f"<Index>{nachricht}</Index>", "<Index>x</Index>")

    def ab_markieren(self, tam: int, nachricht: int, gelesen: bool = True) -> None:
        Box.ab_aufrufe.append(("markieren", tam, nachricht, gelesen))


class Monitor:
    gestartet: list[str] = []

    def __init__(self, host: str, rueckruf: Any, zustand: Any, **_: Any) -> None:
        self.host = host
        self.rueckruf = rueckruf
        self.zustand = zustand

    def start(self, erzeugen: Any) -> None:
        Monitor.gestartet.append(self.host)

    async def stop(self) -> None:
        pass


MAILS: list[tuple[str, str, str]] = []


@pytest.fixture(autouse=True)
def nachbauten(monkeypatch: Any) -> None:
    Box.liste = anrufliste()
    Box.fehler = None
    Box.abrufe = []
    Box.gewaehlt = []
    Box.sperren = []
    Box.sperr_fehler = None
    Box.ab = ab_nachrichten_xml()
    Box.ab_aufrufe = []
    Monitor.gestartet = []
    MAILS.clear()
    monkeypatch.setattr(kern_modul, "FritzZugang", Box)
    # „Nachricht als Text“ (ab 1.11.0) in den übrigen Tests aus – sie holt im Hintergrund die Aufnahme
    monkeypatch.setitem(logik.STANDARD, "ab_text", False)
    monkeypatch.setattr(kern_modul, "Anrufmonitor", Monitor)
    monkeypatch.setattr(melden, "mail_senden", lambda zugang, an, betreff, text, name: MAILS.append((an, betreff, zugang["server"])) or "")


async def _einrichten(hass: Any) -> Any:
    E = ha_attrappe.ConfigEntry
    hass.config_entries.liste += [
        E(hass, {}, domain="fritz", entry_id="fritz1", title="fbb_tools",
          data={"host": "192.168.178.1", "port": 49000, "username": "u", "password": "p", "ssl": False}),
        E(hass, {}, domain="fritz", entry_id="fritz2", title="repeater", source="ignore", data={"host": "192.168.178.2"}),
        E(hass, {}, domain="imap", entry_id="imap1", title="anna@example.org",
          data={"server": "imap.example.org", "username": "anna@example.org", "password": "x"}),
        E(hass, {}, domain="mobile_app", entry_id="handy_a", data={"device_name": "Handy Anna", "os_name": "Android"}),
        E(hass, {}, domain="mobile_app", entry_id="handy_b", data={"device_name": "Handy Bert", "os_name": "iOS"}),
        E(hass, {"targets": [{"name": "Bert", "number": "491701230002"}]}, domain="wa_bridge", entry_id="wa1"),
    ]
    for dienst in ("mobile_app_handy_anna", "mobile_app_handy_bert"):
        hass.services.anmelden("notify", dienst)
    hass.services.anmelden("wa_bridge", "send_message")
    hass.services.anmelden("pebs_assistent", "frage")
    hass.states.setzen("person.anna", "home", {"friendly_name": "Anna", "device_trackers": ["device_tracker.handy_anna"]})
    hass.states.setzen("person.bert", "home", {"friendly_name": "Bert", "device_trackers": []})
    ha_attrappe.REGISTER.entitaeten["device_tracker.handy_anna"] = ha_attrappe.RegisterEintrag(
        "device_tracker.handy_anna", "mobile_app", "handy_a")
    ha_attrappe.REGISTER.geraete["handy_a"] = [ha_attrappe.GeraetEintrag("Handy Anna", "AnnasHandy")]
    await pebs_fritzbox.async_setup(hass, {})
    eintrag = ha_attrappe.ConfigEntry(hass, {}, domain=DOMAIN)
    hass.config_entries.liste.append(eintrag)
    await pebs_fritzbox.async_setup_entry(hass, eintrag)
    eintrag.state = ha_attrappe.ConfigEntryState.LOADED
    kern = eintrag.runtime_data
    # Der erste Takt läuft erst nach dem Start von Home Assistant (nach_start.py) – die Tests rufen _takt selbst auf
    assert not getattr(hass, "aufgaben", []) and [e[1] for e in hass.spaeter].count(kern._takt) == 1  # noqa: SLF001
    hass.spaeter[:] = [e for e in hass.spaeter if e[1] != kern._takt]  # noqa: SLF001
    hass.aufgaben = []
    await _dienst(hass, "einstellungen", {
        "personen": personen(), "nummern": {FESTNETZ_A: ["anna"], FESTNETZ_B: ["bert"]},
        "telefonbuecher": {"1": ["bert"]}, "mail_konto": "imap:imap1", "link": "/dashboard-test/anrufe",
    })
    await _aufgaben(hass)
    return kern


async def _aufgaben(hass: Any) -> None:
    while getattr(hass, "aufgaben", []):
        aufgabe = hass.aufgaben.pop(0)
        await aufgabe


async def _dienst(hass: Any, name: str, daten: dict[str, Any] | None = None, user_id: str | None = None) -> Any:
    return await hass.services.async_call(DOMAIN, name, daten or {}, blocking=True, return_response=True,
                                          user_id=user_id)


def _uhr(tag: int, stunde: int, minute: int = 0) -> None:
    ha_attrappe.UHR.stellen(zeit(tag, stunde, minute))


async def _abruf(kern: Any, liste: str, tag: int, stunde: int, minute: int = 0) -> None:
    Box.liste = liste
    _uhr(tag, stunde, minute)
    kern._naechster_abruf = None  # noqa: SLF001 – sofort abrufen
    await kern._takt()  # noqa: SLF001


def _apps(hass: Any, dienst: str | None = None) -> list[dict[str, Any]]:
    return [d for d in hass.services.von("notify") if dienst is None or d is not None] if dienst is None else \
        hass.services.von("notify", dienst)


@pytest.mark.asyncio
async def test_ablauf_meldungen_und_knoepfe(hass):
    kern = await _einrichten(hass)
    # Erster Abruf: verpasster Anruf von heute früh still übernommen, keine Meldung
    alt = anruf(1, 2, datum(12, 8, 0), gegen=OMA, name="Oma")
    await _abruf(kern, anrufliste(alt), 12, 11, 0)
    assert Monitor.gestartet == ["192.168.178.1"]
    assert kern.daten["basis"] and Box.abrufe[-1] == 60 and kern.daten["basis_zeit"] == zeit(12, 11, 0).isoformat()
    assert hass.services.von("notify") == []
    assert [r["name"] for r in kern.ansicht["offen"]] == ["Oma"]
    assert kern.ansicht["status"]["fritz"]["eintrag"] == "fbb_tools" and kern.ansicht["status"]["fritz"]["fehler"] == ""
    assert kern.ansicht["eigene_nummern"][0]["anzeige"] == FESTNETZ_A
    assert kern.ansicht["telefonbuecher"][1] == {"id": "1", "name": "Arbeit B", "anzahl": 1}

    # Neuer verpasster Anruf auf der gemeinsamen Nummer von einem Unbekannten → an beide
    neu = anruf(2, 2, datum(12, 11, 30), gegen=FREMD)
    await _abruf(kern, anrufliste(neu, alt), 12, 11, 31)
    assert Box.abrufe[-1] == 60
    a = hass.services.von("notify", "mobile_app_handy_anna")
    b = hass.services.von("notify", "mobile_app_handy_bert")
    assert len(a) == 1 and len(b) == 1
    assert a[0]["title"] == "📞 Verpasster Anruf" and "0152 9998877" in a[0]["message"]
    aktionen = a[0]["data"]["actions"]
    assert aktionen[0]["uri"].startswith("intent:01529998877#Intent;action=android.intent.action.DIAL")
    assert b[0]["data"]["actions"][0]["uri"] == "tel:01529998877"  # iPhone
    assert aktionen[2]["title"] == "Mache ich" and a[0]["data"]["clickAction"] == "/dashboard-test/anrufe"
    assert hass.services.von("wa_bridge", "send_message") == [
        {"number": "491701230002", "message": hass.services.von("wa_bridge", "send_message")[0]["message"]}]
    assert "Bitte zurückrufen" in hass.services.von("wa_bridge", "send_message")[0]["message"]
    assert MAILS == [("bert@example.org", "📞 Verpasster Anruf – 0152 9998877", "smtp.example.org")]
    ereignisse = [d for art, d in hass.bus.gefeuert if art == "pebs_fritzbox_anruf"]
    assert ereignisse[-1]["fuer"] == ["anna", "bert"] and ereignisse[-1]["rueckruf"]
    rid = ereignisse[-1]["rueckruf"]

    # Noch ein Anruf nach 5 Minuten: nur die App-Meldung wird still ersetzt, kein WhatsApp
    await _abruf(kern, anrufliste(anruf(3, 2, datum(12, 11, 35), gegen=FREMD), neu, alt), 12, 11, 36)
    a = hass.services.von("notify", "mobile_app_handy_anna")
    assert len(a) == 2 and a[1]["data"]["alert_once"] and a[1]["title"] == "📞 2 verpasste Anrufe"
    assert len(hass.services.von("wa_bridge", "send_message")) == 1

    # Anna tippt „Mache ich“: nur noch für Anna, Berts Meldung verschwindet
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"PEBS_FRITZBOX|uebernehmen|{rid}|anna"})
    await _aufgaben(hass)
    r = kern._rueckruf(rid)  # noqa: SLF001
    assert r["fuer"] == ["anna"] and r["quelle"] == "hand"
    assert hass.services.von("notify", "mobile_app_handy_bert")[-1] == {
        "message": "clear_notification", "data": {"tag": f"pebs_fritzbox_{rid}"}}
    # … und „Erledigt“
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"PEBS_FRITZBOX|erledigt|{rid}|anna"})
    await _aufgaben(hass)
    assert r["status"] == "erledigt" and r["erledigt_durch"] == "Anna"
    assert hass.states.get("sensor.pebs_fritzbox_offene_rueckrufe").state == "1"
    # fremde Knöpfe werden übergangen
    hass.bus.async_fire("mobile_app_notification_action", {"action": "ANDERE|x"})
    assert not getattr(hass, "aufgaben", [])


@pytest.mark.asyncio
async def test_zuordnung_ruhezeit_erinnerung_und_rueckruf(hass):
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 11, 0)
    # Anruf von Max (Telefonbuch „Arbeit B“) → nur Bert
    nachts = anruf(5, 2, datum(12, 23, 10), gegen=MAX, name="Max Muster")
    await _abruf(kern, anrufliste(nachts), 12, 23, 11)
    r = kern.ansicht["offen"][0]
    assert r["fuer"] == ["bert"] and r["quelle"] == "telefonbuch" and r["telefonbuch"] == ["Arbeit B"]
    assert hass.services.von("notify") == [] and r["melden_ab"] == zeit(13, 7, 0).isoformat()  # Ruhezeit
    # Morgens um 7 kommt die Meldung
    _uhr(13, 7, 0)
    await kern._takt()  # noqa: SLF001
    b = hass.services.von("notify", "mobile_app_handy_bert")
    assert len(b) == 1 and "Max Muster" in b[0]["message"] and hass.services.von("notify", "mobile_app_handy_anna") == []
    # Nach drei Stunden die Erinnerung (nur App), danach keine mehr
    _uhr(13, 10, 1)
    await kern._takt()  # noqa: SLF001
    b = hass.services.von("notify", "mobile_app_handy_bert")
    assert len(b) == 2 and b[1]["title"] == "⏰ Rückruf noch offen"
    _uhr(13, 14, 0)
    await kern._takt()  # noqa: SLF001
    assert len(hass.services.von("notify", "mobile_app_handy_bert")) == 2
    # Bert ruft über die FRITZ!Box zurück → erledigt sich von selbst, Meldung weg
    zurueck = anruf(6, 3, datum(13, 14, 30), gegen=MAX, geraet="Mobilteil Bert", dauer="0:02")
    await _abruf(kern, anrufliste(zurueck, nachts), 13, 14, 33)
    assert kern.ansicht["offen"] == []
    erledigt = kern.ansicht["erledigt"][0]
    assert erledigt["status"] == "erledigt" and "zurückgerufen" in erledigt["erledigt_text"]
    assert hass.services.von("notify", "mobile_app_handy_bert")[-1]["message"] == "clear_notification"


@pytest.mark.asyncio
async def test_dienste_assistent_todo_und_regeln(hass):
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 11, 0)
    await _abruf(kern, anrufliste(anruf(7, 2, datum(12, 11, 40), gegen=FREMD, eigene=FESTNETZ_A)), 12, 11, 41)
    rid = kern.ansicht["offen"][0]["id"]
    assert kern.ansicht["offen"][0]["fuer"] == ["anna"] and kern.ansicht["offen"][0]["quelle"] == "nummer"
    # peBs Assistent
    offen = await _dienst(hass, "assistent_offen", {"mit_verworfen": True})
    assert offen["ok"] and offen["gruppen"][0]["eintraege"][0]["id"] == rid
    assert (await _dienst(hass, "assistent_offen", {"nur_anzahl": True}))["anzahl"] == {"rueckrufe": 1, "ab": 0}
    antwort = await _dienst(hass, "assistent_entscheiden", {"gruppe": "rueckrufe", "id": rid, "aktion": "person:bert"})
    assert antwort == {"ok": True, "text": "Bert ruft zurück."}
    assert kern._rueckruf(rid)["fuer"] == ["bert"]  # noqa: SLF001
    assert len(hass.services.von("notify", "mobile_app_handy_bert")) == 1  # Bert wurde jetzt benachrichtigt
    assert (await _dienst(hass, "assistent_entscheiden", {"gruppe": "x", "id": rid, "aktion": "erledigt"}))["ok"] is False
    # peBs-Verbund (ab 1.5.0): Schlüssel des letzten Anrufs am Eintrag; erledigt → Meldung an die Zentrale
    eintrag0 = offen["gruppen"][0]["eintraege"][0]
    assert eintrag0["schluessel"] == logik.anruf_schluessel(kern._rueckruf(rid)["anrufe"][-1])  # noqa: SLF001
    hass.services.anmelden("pebs_assistent", "verbund_status")
    schon = len(getattr(hass, "aufgaben", []))
    assert (await _dienst(hass, "assistent_entscheiden", {"gruppe": "rueckrufe", "id": rid, "aktion": "erledigt"}))["ok"]
    for k in hass.aufgaben[schon:]:
        await k
    gemeldet = hass.services.von("pebs_assistent", "verbund_status")
    assert gemeldet and gemeldet[-1]["herkunft"] == "pebs_fritzbox" and gemeldet[-1]["status"] == "erledigt"
    assert gemeldet[-1]["schluessel"] == eintrag0["schluessel"]
    schon = len(hass.aufgaben)
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "wieder_oeffnen"})
    for k in hass.aufgaben[schon:]:
        await k
    assert hass.services.von("pebs_assistent", "verbund_status")[-1]["status"] == "offen"
    # To-do-Liste
    liste = hass.entitaeten["todo.pebs_fritzbox_rueckrufe"]
    assert [i.uid for i in liste.todo_items] == [rid] and liste.todo_items[0].summary == "Rückruf: 0152 9998877"
    eintrag = liste.todo_items[0]
    eintrag.status = ha_attrappe.TodoItemStatus.COMPLETED
    await liste.async_update_todo_item(eintrag)
    assert kern._rueckruf(rid)["status"] == "erledigt" and kern._rueckruf(rid)["erledigt_durch"] == "To-do-Liste"  # noqa: SLF001
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "wieder_oeffnen"})
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "notiz", "notiz": "Ist der Handwerker"})
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "spaeter", "stunden": 1})
    r = kern._rueckruf(rid)  # noqa: SLF001
    assert r["status"] == "offen" and r["notiz"] == "Ist der Handwerker" and r["spaeter_bis"] == zeit(12, 12, 41).isoformat()
    # Regel: diese Nummer nie mehr melden → offener Rückruf geschlossen, neue Anrufe ohne Meldung
    await _dienst(hass, "regel", {"nummer": "+49 152 9998877", "ignorieren": True})
    assert r["status"] == "ignoriert" and kern.ansicht["regeln"][0]["anzeige"] == "0152 9998877"
    vorher = len(hass.services.von("notify"))
    await _abruf(kern, anrufliste(anruf(8, 2, datum(12, 13, 0), gegen=FREMD)), 12, 13, 1)
    assert len(hass.services.von("notify")) == vorher and kern.ansicht["offen"] == []
    # Einstellungen: Fehler werden gemeldet, nur Admins dürfen
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await _dienst(hass, "einstellungen", {"ruhe_von": "26:00"})
    with pytest.raises(ha_attrappe.Unauthorized):
        await _dienst(hass, "einstellungen", {"ruhe_von": "21:00"}, user_id="kind")
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "wieder_oeffnen"}, user_id="kind")  # darf jeder
    # Test und Wählhilfe
    test = await _dienst(hass, "test", {"person": "bert"})
    assert test["ok"] and set(test["ergebnisse"]) == {"app:mobile_app_handy_bert", "whatsapp", "mail"}
    await _dienst(hass, "waehlen", {"nummer": "0152 9998877"})
    assert Box.gewaehlt == ["01529998877"]
    # Meldungen an den peBs-Verbund, die die Schritte oben ausgelöst haben (die Attrappe führt sie nicht selbst aus)
    for k in hass.aufgaben:
        if getattr(k, "cr_frame", None) is not None and getattr(k, "__qualname__", "").endswith("_verbund_melden"):
            await k
    stand = [m["status"] for m in hass.services.von("pebs_assistent", "verbund_status")]
    assert "ignoriert" in stand and stand[-1] == "offen"  # Regel „nie melden“, danach wieder geöffnet


@pytest.mark.asyncio
async def test_fehler_monitor_und_ansicht(hass):
    kern = await _einrichten(hass)
    Box.fehler = FritzFehler("FRITZ!Box nicht erreichbar (Zeitüberschreitung).")
    await _abruf(kern, anrufliste(), 12, 11, 0)
    assert "nicht erreichbar" in kern.ansicht["status"]["fritz"]["fehler"] and not kern.daten["basis"]
    Box.fehler = None
    await _abruf(kern, anrufliste(anruf(1, 3, datum(12, 10, 0), gegen=OMA, geraet="Mobilteil Anna", dauer="0:12")),
                 12, 11, 2)
    assert kern.ansicht["status"]["fritz"]["fehler"] == "" and kern.daten["basis"]
    # Anrufmonitor: klingeln, auflegen → Anrufliste kurz danach holen
    await kern._monitor_ereignis({"art": "RING", "verbindung": "0", "gegen": MAX, "eigene": FESTNETZ_B})  # noqa: SLF001
    assert kern.ansicht["klingelt"]["name"] == "Max Muster"
    assert ("pebs_fritzbox_klingelt", kern.ansicht["klingelt"]) in hass.bus.gefeuert
    await kern._monitor_ereignis({"art": "DISCONNECT", "verbindung": "0", "dauer_s": 0})  # noqa: SLF001
    assert kern.ansicht["klingelt"] is None and len(hass.spaeter) == 1
    Box.liste = anrufliste(anruf(2, 2, datum(12, 11, 5), gegen=MAX, eigene=FESTNETZ_B, name="Max Muster"),
                           anruf(1, 3, datum(12, 10, 0), gegen=OMA, geraet="Mobilteil Anna", dauer="0:12"))
    await hass.spaeter_ausloesen()
    assert kern.ansicht["offen"][0]["name"] == "Max Muster"
    # Die Ansicht für die Karte: Personen aus Home Assistant mit Vorschlag, Geräte der App, E-Mail-Konten
    a = kern.ansicht
    assert a["personen_ha"][0] == {"entity_id": "person.anna", "name": "Anna", "app_vorschlag": ["mobile_app_handy_anna"]}
    assert {"dienst": "mobile_app_handy_anna", "name": "AnnasHandy"} in a["app_dienste"]
    assert a["mail_konten"] == [{"wert": "imap:imap1", "name": "anna@example.org"}]
    assert a["whatsapp"] == {"weg": "wa_bridge", "ziele": [{"name": "Bert", "nummer": "491701230002"}]}
    assert [x["entry_id"] for x in a["fritz_eintraege"]] == ["fritz1"]  # ignorierte fallen weg
    assert a["anrufe"][0]["zuordnung"]["namen"] == ["Bert"] and a["anrufe"][1]["art_text"] == "Ausgehend"
    assert a["zaehler"] == {"offen": 1, "heute": 2, "verpasst_heute": 1}
    assert hass.states.get("sensor.pebs_fritzbox_letzter_anruf").attributes["name"] == "Max Muster"


@pytest.mark.asyncio
async def test_sperrliste_sperren_und_aufheben(hass):
    Box.sperren = [(4, "Werbung", "0711555*")]
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 11, 0)
    assert kern.ansicht["sperrliste"][0]["nummern"][0]["bereich"] is True
    await _abruf(kern, anrufliste(anruf(7, 2, datum(12, 11, 40), gegen=FREMD)), 12, 11, 41)
    rid = kern.ansicht["offen"][0]["id"]
    offen = await _dienst(hass, "assistent_offen", {})
    assert "box_sperren" in [a["key"] for a in offen["gruppen"][0]["eintraege"][0]["aktionen"]]
    # Fehler der Box: nichts ändert sich
    Box.sperr_fehler = FritzFehler("abgelehnt")
    antwort = await _dienst(hass, "assistent_entscheiden", {"gruppe": "rueckrufe", "id": rid, "aktion": "box_sperren"})
    assert antwort["ok"] is False and "abgelehnt" in antwort["fehler"] and kern.ansicht["offen"] and not kern.ansicht["regeln"]
    Box.sperr_fehler = None
    antwort = await _dienst(hass, "assistent_entscheiden", {"gruppe": "rueckrufe", "id": rid, "aktion": "box_sperren"})
    assert antwort["ok"] and Box.sperren[-1] == (5, "Gesperrt (Home Assistant)", FREMD)
    assert kern.ansicht["offen"] == [] and kern.ansicht["regeln"][0]["ignorieren"]
    assert next(a for a in kern.ansicht["anrufe"] if a["norm"] == FREMD)["gesperrt"] is True
    # Schon gesperrt: kein zweiter Eintrag; falsche Kennung: nichts gelöscht
    erg = await _dienst(hass, "sperrliste", {"aktion": "sperren", "nummer": "+49 152 9998877"})
    assert "schon gesperrt" in erg["text"] and len(Box.sperren) == 2
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await _dienst(hass, "sperrliste", {"aktion": "entsperren", "nummer": FREMD, "uid": "4"})
    assert len(Box.sperren) == 2
    await _dienst(hass, "sperrliste", {"aktion": "entsperren", "nummer": FREMD, "uid": "5"})
    assert [x[0] for x in Box.sperren] == [4] and kern.ansicht["regeln"] == []
    # Eigene Nummer, ohne Vorwahl, leer: abgelehnt
    for nummer in (FESTNETZ_A, "555123", ""):
        with pytest.raises(ha_attrappe.ServiceValidationError):
            await _dienst(hass, "sperrliste", {"aktion": "sperren", "nummer": nummer})
    # Eigene Regel „nie melden“ bleibt nach dem Aufheben
    await _dienst(hass, "regel", {"nummer": FREMD, "ignorieren": True})
    await _dienst(hass, "sperrliste", {"aktion": "sperren", "nummer": FREMD, "name": "A & B <x>"})
    await _dienst(hass, "sperrliste", {"aktion": "entsperren", "nummer": FREMD})
    assert kern.ansicht["regeln"][0]["ignorieren"]
    for k in hass.aufgaben:
        k.close()
    hass.aufgaben = []


async def test_beispiel_ansicht_fuer_karte(hass):
    Box.sperren = [(1, "Werbung", FREMD)]
    """Schreibt tests/beispiele/ansicht.json für tests/karte_test.mjs."""
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 8, 0)
    liste = [
        anruf(6, 2, datum(12, 11, 50), gegen=FREMD),
        anruf(5, 1, datum(12, 11, 20), gegen=MAX, name="Max Muster", port=40, geraet="Anrufbeantworter 1", dauer="0:01"),
        anruf(4, 2, datum(12, 10, 5), gegen="", eigene=FESTNETZ_A),
        anruf(3, 3, datum(12, 9, 40), gegen=OMA, name="Oma", geraet="Mobilteil Anna", dauer="0:15"),
        anruf(2, 2, datum(12, 9, 30), gegen=OMA, name="Oma"),
        anruf(1, 1, datum(12, 9, 0), gegen="0800123456", name="", geraet="Mobilteil Anna", dauer="0:03"),
    ]
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX, name="Max Muster"),
                                ab_nachricht(1, datum(11, 18, 0), OMA, name="Oma", neu=False))
    await _abruf(kern, anrufliste(*liste), 12, 11, 55)
    await _dienst(hass, "regel", {"nummer": "0800123456", "ignorieren": True, "name": "Werbung"})
    kern.klingelt = {"nummer": "0170 1110001", "name": "Max Muster", "eigene": FESTNETZ_B, "art": "Mobil",
                     "zeit": zeit(12, 11, 56).isoformat()}
    kern._fertig()  # noqa: SLF001
    a = kern.ansicht
    assert len(a["offen"]) == 2 and len(a["erledigt"]) == 1 and a["erledigt"][0]["name"] == "Oma"
    ziel = Path(__file__).parent / "beispiele" / "ansicht.json"
    ziel.parent.mkdir(exist_ok=True)
    ziel.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")


@pytest.mark.asyncio
async def test_alte_anrufe_und_wechsel_von_1_0_0(hass):
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(anruf(2, 2, datum(12, 10, 0), gegen=MAX)), 12, 11, 0)
    vorher = len(kern.daten["rueckrufe"])
    # Später steht in der Liste auch ein älterer Anruf, der beim ersten Abruf nicht dabei war: nur Anrufliste
    await _abruf(kern, anrufliste(anruf(3, 2, datum(12, 11, 30), gegen=OMA), anruf(2, 2, datum(12, 10, 0), gegen=MAX),
                                  anruf(1, 2, datum(5, 9, 0), gegen=FREMD)), 12, 11, 31)
    assert len(kern.daten["rueckrufe"]) == vorher + 1  # nur der neue von Oma
    alt = next(a for a in kern.ansicht["anrufe"] if a["id"] == 1)
    assert alt["rueckruf"] is None  # steht in der Anrufliste, aber ohne Rückruf
    assert not [x for x in hass.bus.gefeuert if x[0] == "pebs_fritzbox_anruf" and x[1]["nummer"] == "0152 9998877"]
    # Nach einer langen Pause werden mehr Einträge geholt
    _uhr(12, 15, 0)
    kern._naechster_abruf = None  # noqa: SLF001
    await kern._takt()  # noqa: SLF001
    assert Box.abrufe[-1] == 150
    # Daten aus 1.0.0: Anrufliste und Rückrufe neu aufbauen, Einstellungen behalten
    gespeichert = kern.daten | {"version": "1.0.0"}
    hass.speicher["pebs_fritzbox.daten"] = gespeichert
    await kern.async_laden()
    assert kern.daten["rueckrufe"] == [] and kern.daten["basis"] is False
    assert [p["id"] for p in kern.e["personen"]] == ["anna", "bert"] and kern.daten["version"] == VERSION


@pytest.mark.asyncio
async def test_rueckrufe_ohne_person_werden_zugeordnet(hass):
    kern = await _einrichten(hass)
    await _dienst(hass, "einstellungen", {"personen": []})
    await _abruf(kern, anrufliste(anruf(1, 2, datum(12, 10, 0), gegen=MAX, name="Max Muster")), 12, 11, 0)
    r = kern.ansicht["offen"][0]
    assert r["fuer"] == [] and r["grund"] == "Noch niemand für Meldungen eingetragen."
    await _dienst(hass, "einstellungen", {"personen": personen()})
    r = kern.ansicht["offen"][0]
    assert r["fuer"] == ["bert"] and r["quelle"] == "telefonbuch"
    assert hass.services.von("notify") == []  # still – keine Meldung für schon übernommene


@pytest.mark.asyncio
async def test_anrufbeantworter_abspielen_und_loeschen(hass):
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 11, 0)
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX, name="Max Muster"),
                                ab_nachricht(1, datum(11, 18, 0), OMA, neu=False))
    ab_anruf = anruf(9, 1, datum(12, 11, 20), gegen=MAX, name="Max Muster", port=40, geraet="Anrufbeantworter 1",
                     dauer="0:01", pfad="/download.lua?path=/data/tam/rec/rec.0.003")
    await _abruf(kern, anrufliste(ab_anruf), 12, 11, 22)  # Anruf beim AB → Nachrichten neu lesen
    ab = kern.ansicht["ab"]
    assert ab["neu"] == 1 and [m["schluessel"] for m in ab["nachrichten"]] == ["0-3", "0-1"]
    m = ab["nachrichten"][0]
    assert m["url"] == "/api/pebs_fritzbox/ab/0/3" and m["rueckruf_status"] == "offen" and m["fuer_namen"] == ["Bert"]
    assert ab["tams"][0]["name"] == "Anrufbeantworter 1" and ("liste", 1) not in Box.ab_aufrufe  # ausgeblendeter AB
    assert kern.ansicht["anrufe"][0]["ab_nachricht"]["url"] == "/api/pebs_fritzbox/ab/0/3"
    # im peBs Assistent: „Nachricht anhören“
    eintrag = (await _dienst(hass, "assistent_offen", {}))["gruppen"][0]["eintraege"][0]
    assert eintrag["datei"] == "/api/pebs_fritzbox/ab/0/3" and eintrag["datei_text"] == "Nachricht anhören"
    # Abspielen: Aufnahme holen, für den Browser umwandeln, in der FRITZ!Box als gehört markieren
    wav = await kern.async_ab_audio(0, 3)
    assert wav[:4] == b"RIFF" and ("datei", "/download.lua?path=/data/tam/rec/rec.0.003") in Box.ab_aufrufe
    assert ("markieren", 0, 3, True) in Box.ab_aufrufe and kern.ansicht["ab"]["neu"] == 0
    assert kern.ansicht["ab"]["format"] == "A-law 8000 Hz → PCM"
    anzahl = len([x for x in Box.ab_aufrufe if x[0] == "datei"])
    await kern.async_ab_audio(0, 3)  # aus dem Zwischenspeicher
    assert len([x for x in Box.ab_aufrufe if x[0] == "datei"]) == anzahl
    # über die Ansicht in __init__ (mit Anmeldung bzw. signiert)
    ansicht = next(v for v in hass.http.ansichten if v.name == "api:pebs_fritzbox:ab")
    antwort = await ansicht.get(None, "0", "3")
    assert antwort.kwargs["content_type"] == "audio/wav" and antwort.kwargs["body"] == wav
    assert (await ansicht.get(None, "x", "3")).kwargs["status"] == 404
    # Löschen, als neu markieren, alle abgehörten löschen
    r = await _dienst(hass, "anrufbeantworter", {"aktion": "ungelesen", "tam": 0, "index": 1})
    assert r["ok"] and ("markieren", 0, 1, False) in Box.ab_aufrufe
    r = await _dienst(hass, "anrufbeantworter", {"aktion": "loeschen", "tam": 0, "index": 3})
    assert r["text"] == "Nachricht in der FRITZ!Box gelöscht." and ("loeschen", 0, 3) in Box.ab_aufrufe
    assert [m["schluessel"] for m in kern.ansicht["ab"]["nachrichten"]] == ["0-1"]
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await _dienst(hass, "anrufbeantworter", {"aktion": "loeschen"})
    Box.ab = ab_nachrichten_xml(ab_nachricht(5, datum(12, 12, 0), FREMD), ab_nachricht(4, datum(12, 10, 0), OMA, neu=False))
    await _dienst(hass, "anrufbeantworter", {"aktion": "aktualisieren"})
    r = await _dienst(hass, "anrufbeantworter", {"aktion": "abgehoerte_loeschen"})
    assert ("loeschen", 0, 4) in Box.ab_aufrufe and ("loeschen", 0, 5) not in Box.ab_aufrufe


@pytest.mark.asyncio
async def test_diagnose_ohne_persoenliche_daten(hass):
    import json

    from custom_components.pebs_fritzbox import diagnostics

    kern = await _einrichten(hass)
    eintrag = next(x for x in hass.config_entries.liste if x.domain == DOMAIN)
    # ohne abgehörte Nachricht: nichts zu testen
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX, name="Max Muster"))
    await _abruf(kern, anrufliste(), 12, 11, 30)
    await _dienst(hass, "anrufbeantworter", {"aktion": "aktualisieren"})
    d = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)
    assert d["anrufbeantworter"]["aufnahme_test"] == {"ergebnis": "keine abgehörte Nachricht zum Testen"}
    # mit abgehörter Nachricht: laden und umwandeln, ohne sie zu verändern
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX, name="Max Muster"),
                                ab_nachricht(1, datum(11, 18, 0), OMA, name="Oma", neu=False))
    await _dienst(hass, "anrufbeantworter", {"aktion": "aktualisieren"})
    Box.ab_aufrufe = []
    d = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)
    test = d["anrufbeantworter"]["aufnahme_test"]
    assert test["ergebnis"] == "ok" and test["riff"] and test["format"] == "A-law 8000 Hz → PCM" and test["bytes"] > 44
    assert [x[0] for x in Box.ab_aufrufe] == ["datei"]  # nicht als gehört markiert
    assert d["anrufbeantworter"]["nachrichten"] == 2 and d["anrufbeantworter"]["neu"] == 1
    assert d["version"] and d["anzahl"]["personen"] == 2
    text = json.dumps(d, ensure_ascii=False)
    for geheim in ("Max", "Oma", "Anna", "Bert", "0170", "0711", "example.org", "192.168."):
        assert geheim not in text, geheim
    # Fehler der Box landen als Text in der Diagnose
    alt = Box.ab_datei

    def kaputt(self, pfad):
        raise FritzFehler("Sitzung abgelaufen")

    Box.ab_datei = kaputt
    try:
        d = await diagnostics.async_get_config_entry_diagnostics(hass, eintrag)
    finally:
        Box.ab_datei = alt
    assert d["anrufbeantworter"]["aufnahme_test"] == {"ergebnis": "fehler", "fehler": "Sitzung abgelaufen"}


@pytest.mark.asyncio
async def test_claude_hakt_rueckruf_ab(hass):
    """Ab 1.7.0: Dienst eintrag_erledigt – Claude hakt einen offenen Rückruf ab (Meldungen weg, an die Zentrale
    gemeldet); „Rückgängig“ nur, solange er so steht und für dieselbe Rückfrage."""
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 11, 0)
    await _abruf(kern, anrufliste(anruf(7, 2, datum(12, 11, 40), gegen=FREMD, eigene=FESTNETZ_A)), 12, 11, 41)
    rid = kern.ansicht["offen"][0]["id"]
    hass.services.anmelden("pebs_assistent", "verbund_status")
    schon = len(getattr(hass, "aufgaben", []))
    antwort = await _dienst(hass, "eintrag_erledigt", {"ziel": f"rueckruf:{rid}", "auftrag": "f1",
                                                       "grund": "Hab schon zurückgerufen", "antwort": "Alles klar."})
    assert antwort["ok"] and antwort["ziele"] == [f"rueckruf:{rid}"] and "erledigt" in antwort["text"]
    r = kern._rueckruf(rid)  # noqa: SLF001
    assert (r["status"], r["erledigt_durch"], r["erledigt_von"], r["erledigt_auftrag"]) == (
        "erledigt", "Claude", "claude", "f1")
    assert r["erledigt_text"] == "Von Claude abgehakt – deine Antwort: Hab schon zurückgerufen"
    assert kern.ansicht["offen"] == []
    assert hass.services.von("notify", "mobile_app_handy_anna")[-1]["message"] == "clear_notification"
    for k in hass.aufgaben[schon:]:
        await k
    assert hass.services.von("pebs_assistent", "verbund_status")[-1]["status"] == "erledigt"
    # schon erledigt → nichts doppelt; unbekannt bzw. falsche Art → nicht ok
    assert (await _dienst(hass, "eintrag_erledigt", {"ziel": f"rueckruf:{rid}", "auftrag": "f2"}))["ziele"] == []
    assert not (await _dienst(hass, "eintrag_erledigt", {"ziel": "rueckruf:gibtsnicht"}))["ok"]
    assert not (await _dienst(hass, "eintrag_erledigt", {"ziel": "hinweis:1"}))["ok"]
    # Rückgängig: fremde Rückfrage nicht, die eigene schon
    zurueck = {"ziel": f"rueckruf:{rid}", "rueckgaengig": True, "ziele": [f"rueckruf:{rid}"]}
    assert not (await _dienst(hass, "eintrag_erledigt", {**zurueck, "auftrag": "anders"}))["ok"]
    assert (await _dienst(hass, "eintrag_erledigt", {**zurueck, "auftrag": "f1"}))["ok"]
    assert r["status"] == "offen" and r["erledigt_von"] == "" and kern.ansicht["offen"][0]["id"] == rid
    # von Hand erledigt → Claude nimmt nichts zurück
    await _dienst(hass, "eintrag_erledigt", {"ziel": f"rueckruf:{rid}", "auftrag": "f3"})
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "wieder_oeffnen"})
    await _dienst(hass, "rueckruf", {"id": rid, "aktion": "erledigt"})
    assert not (await _dienst(hass, "eintrag_erledigt", {**zurueck, "auftrag": "f3"}))["ok"]
    assert r["status"] == "erledigt" and r["erledigt_von"] == ""
    for k in hass.aufgaben:  # Meldungen an die Zentrale aus den Schritten oben (die Attrappe führt sie nicht aus)
        if getattr(k, "cr_frame", None) is not None and getattr(k, "__qualname__", "").endswith("_verbund_melden"):
            await k


@pytest.mark.asyncio
async def test_anrufbeantworter_ohne_nachricht(hass):
    """AB geht ran, der Anrufer legt bei der Ansage auf: keine Nachricht – auch nicht in Meldung und Assistent (1.10.1)."""
    kern = await _einrichten(hass)
    await _abruf(kern, anrufliste(), 12, 9, 0)
    ohne = anruf(20, 1, datum(12, 9, 38), gegen=FREMD, port=40, geraet="Anrufbeantworter 1", dauer="0:01")
    await _abruf(kern, anrufliste(ohne), 12, 9, 39)
    a = kern.ansicht["anrufe"][0]
    assert a["art"] == "ab" and a["nachricht"] is False and a["ab_nachricht"] is None
    assert kern.ansicht["ab"]["nachrichten"] == [] and kern.ansicht["offen"][0]["nachricht"] is False
    gemeldet = str(hass.services.von("notify"))
    assert "Anruf beim Anrufbeantworter" in gemeldet and "Nachricht auf dem" not in gemeldet
    eintrag = (await _dienst(hass, "assistent_offen", {}))["gruppen"][0]["eintraege"][0]
    assert "Nachricht auf dem AB" not in str(eintrag)
    # Stand von 1.10.0 im Speicher („Nachricht“ nur wegen der Dauer): der nächste Abruf berichtigt ihn
    kern.daten["anrufe"][0]["nachricht"] = True
    kern.daten["rueckrufe"][0]["nachricht"] = True
    await _abruf(kern, anrufliste(ohne), 12, 9, 50)
    assert kern.ansicht["anrufe"][0]["nachricht"] is False and kern.ansicht["offen"][0]["nachricht"] is False
    # die Aufnahme taucht erst später in der Nachrichtenliste auf: Anruf und Rückruf bekommen die Nachricht
    Box.ab = ab_nachrichten_xml(ab_nachricht(7, datum(12, 9, 38), FREMD))
    await _abruf(kern, anrufliste(ohne), 12, 10, 5)
    assert kern.ansicht["anrufe"][0]["nachricht"] is True and kern.ansicht["offen"][0]["nachricht"] is True
    assert kern.ansicht["anrufe"][0]["ab_nachricht"]["index"] == 7


@pytest.mark.asyncio
async def test_nachricht_als_text_und_ganz_oben_im_assistenten(hass, monkeypatch):
    """Ab 1.11.0: Text der Nachricht von der Spracherkennung, Gruppe „ab“ steht im peBs Assistent ganz oben."""
    gehoert: list[int] = []

    async def erkennen(self, toene: bytes) -> str | None:
        gehoert.append(len(toene))
        return "  Guten Tag,   hier ist Max Muster. Bitte um Rückruf.  "

    monkeypatch.setattr(kern_modul.FritzKern, "_sprache_zu_text", erkennen)
    kern = await _einrichten(hass)
    await _dienst(hass, "einstellungen", {"ab_text": True})
    await _abruf(kern, anrufliste(), 12, 11, 0)
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX, name="Max Muster"))
    ab_anruf = anruf(9, 1, datum(12, 11, 20), gegen=MAX, name="Max Muster", port=40, geraet="Anrufbeantworter 1",
                     dauer="0:01", pfad="/download.lua?path=/data/tam/rec/rec.0.003")
    await _abruf(kern, anrufliste(ab_anruf), 12, 11, 22)
    assert kern.ansicht["ab"]["nachrichten"][0]["text_stand"] == "laeuft"
    for _ in range(20):
        await asyncio.sleep(0)
        if not kern._ab_text_laeuft:  # noqa: SLF001
            break
    m = kern.ansicht["ab"]["nachrichten"][0]
    assert m["text"] == "Guten Tag, hier ist Max Muster. Bitte um Rückruf." and m["text_stand"] == "ok"
    assert gehoert == [32] and m["neu"]  # 8 Töne A-law 8 kHz → 16 Töne 16 kHz; nicht als gehört markiert
    assert not [x for x in Box.ab_aufrufe if x[0] == "markieren"]
    # einmal erkannt, nicht noch einmal
    await _abruf(kern, anrufliste(ab_anruf), 12, 11, 40)
    await asyncio.sleep(0)
    assert len(gehoert) == 1
    # im peBs Assistent: eigene Gruppe, ganz oben, mit Text, Anhören und Löschen
    offen = await _dienst(hass, "assistent_offen", {})
    rueckrufe, ab = offen["gruppen"]
    assert ab["key"] == "ab" and ab["oben"] is True and rueckrufe["key"] == "rueckrufe" and "oben" not in rueckrufe
    assert offen["anzahl"] == {"rueckrufe": 1, "ab": 1}
    e = ab["eintraege"][0]
    assert e["titel"] == "Nachricht von Max Muster (0170 1110001)" and e["hinweis"] == "„Guten Tag, hier ist Max Muster. Bitte um Rückruf.“"
    assert e["datei"] == "/api/pebs_fritzbox/ab/0/3" and e["datei_text"] == "Nachricht anhören"
    assert [a["key"] for a in e["aktionen"]] == ["loeschen", "gelesen"] and e["aktionen"][0]["frage"]
    r = await _dienst(hass, "assistent_entscheiden", {"gruppe": "ab", "id": e["id"], "aktion": "gelesen"})
    assert r["ok"] and ("markieren", 0, 3, True) in Box.ab_aufrufe
    r = await _dienst(hass, "assistent_entscheiden", {"gruppe": "ab", "id": "0-3|falsch", "aktion": "loeschen"})
    assert not r["ok"] and ("loeschen", 0, 3) not in Box.ab_aufrufe
    r = await _dienst(hass, "assistent_entscheiden", {"gruppe": "ab", "id": e["id"], "aktion": "loeschen"})
    assert r["ok"] and ("loeschen", 0, 3) in Box.ab_aufrufe
    assert (await _dienst(hass, "assistent_offen", {}))["gruppen"][1]["eintraege"] == []
    # der Rückruf bleibt offen, der Text ist mit der Nachricht weg
    await _abruf(kern, anrufliste(ab_anruf), 12, 11, 50)
    assert kern.daten["ab_texte"] == {} and len(kern.ansicht["offen"]) == 1


@pytest.mark.asyncio
async def test_nachricht_als_text_ohne_spracherkennung(hass, monkeypatch):
    async def keine(self, toene: bytes) -> str | None:
        return None

    monkeypatch.setattr(kern_modul.FritzKern, "_sprache_zu_text", keine)
    kern = await _einrichten(hass)
    await _dienst(hass, "einstellungen", {"ab_text": True})
    Box.ab = ab_nachrichten_xml(ab_nachricht(3, datum(12, 11, 20), MAX))
    await _abruf(kern, anrufliste(), 12, 11, 22)
    for _ in range(20):
        await asyncio.sleep(0)
    m = kern.ansicht["ab"]["nachrichten"][0]
    assert m["text"] == "" and m["text_stand"] == "ohne" and "Spracherkennung" in m["text_hinweis"]
    e = (await _dienst(hass, "assistent_offen", {}))["gruppen"][1]["eintraege"][0]
    assert e["hinweis"] == m["text_hinweis"] and e["datei_text"] == "Nachricht anhören"
