"""Reine Logik: Nummern, Anrufliste lesen, Zuordnung, Rückrufe, Ruhezeit, Erinnerungen, Texte, Einstellungen."""

from __future__ import annotations

import copy
from datetime import timedelta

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
    ZONE,
    anruf,
    anrufliste,
    datum,
    nummernliste,
    personen,
    telefonbuch,
    zeit,
)

import pytest

from custom_components.pebs_fritzbox import logik


def daten(**einstellungen) -> dict:
    e = copy.deepcopy(logik.STANDARD)
    e["personen"] = personen()
    e["nummern"] = {FESTNETZ_A: ["anna"], FESTNETZ_B: ["bert"], HAUPT: ["anna", "bert"]}
    e["telefonbuecher"] = {"1": ["bert"]}
    e["geraete"] = {"Mobilteil Anna": ["anna"]}
    e.update(einstellungen)
    return {"einstellungen": e, "rueckrufe": [], "regeln": [], "verlauf": {}, "anrufe": []}


IDX = logik.telefonbuch_index([
    {"id": "0", "name": "Telefonbuch", "kontakte": [{"name": "Oma", "nummern": ["555123"]},
                                                     {"name": "Tante", "nummern": ["0711999555"]}]},
    {"id": "1", "name": "Arbeit B", "kontakte": [{"name": "Max Muster", "nummern": [MAX]},
                                                  {"name": "Tante", "nummern": ["0711999555"]}]},
])
TB_NAMEN = {"0": "Telefonbuch", "1": "Arbeit B"}


# ---------------------------------------------------------------- Nummern


def test_nummern():
    assert logik.nummer_norm("+49 170 1110001") == MAX
    assert logik.nummer_norm("0049 1701110001") == MAX
    assert logik.nummer_norm("SIP: 999000") == "999000"
    assert logik.nummer_norm("**610") == ""
    assert logik.nummer_norm("") == ""
    assert logik.nummer_norm("+43 1 234567") == "00431234567"
    assert logik.gleiche_nummer("0711999000", "999000")
    assert logik.gleiche_nummer("+49711999000", "0711999000")
    assert not logik.gleiche_nummer("0711999000", "0721999000")
    assert not logik.gleiche_nummer("0711999000", "99000")  # zu kurz
    assert logik.nummer_art(MAX) == "mobil"
    assert logik.nummer_art("0800123456") == "service"
    assert logik.nummer_art("00431234") == "ausland"
    assert logik.nummer_art("") == "unbekannt"
    assert logik.nummer_anzeige(MAX) == "0170 1110001"
    assert logik.nummer_anzeige("00431234567") == "+431234567"
    assert logik.nummer_anzeige("711999000") == "0711999000"  # eigene Nummer ohne die 0 der Vorwahl
    assert logik.nummer_anzeige("999000") == "999000"
    assert logik.whatsapp_nummer("0170 1110001") == "491701110001"
    assert logik.whatsapp_nummer("+49 170 1110001") == "491701110001"
    assert logik.whatsapp_nummer("12") == ""


# ---------------------------------------------------------------- FRITZ!Box-Daten


def test_anrufliste_lesen():
    xml = anrufliste(
        anruf(10, 2, datum(12, 11, 5), gegen=MAX, eigene=FESTNETZ_B, name="Max Muster"),
        anruf(9, 1, datum(12, 10, 0), gegen=OMA, name="Oma", geraet="Anrufbeantworter 1", port=40, dauer="0:01",
              pfad="/download.lua?path=/data/tam/rec/rec.0.000"),
        anruf(8, 3, datum(12, 9, 30), gegen=FREMD, geraet="Mobilteil Anna", dauer="0:04"),
        anruf(7, 9, datum(12, 9, 0), gegen=MAX),  # läuft gerade – fällt weg
        anruf(6, 1, datum(12, 8, 0), gegen="**611", geraet="Mobilteil Anna"),  # intern – fällt weg
        anruf(5, 2, datum(11, 20, 0), gegen=""),  # unterdrückt
        anruf(4, 10, datum(11, 19, 0), gegen=FREMD),
    )
    liste = logik.anrufliste_lesen(xml, ZONE)
    assert [a["id"] for a in liste] == [10, 9, 8, 5, 4]
    a10, a9, a8, a5, a4 = liste
    assert a10["art"] == "verpasst" and a10["norm"] == MAX and a10["eigene"] == FESTNETZ_B and a10["name"] == "Max Muster"
    assert a10["zeit"] == "2026-12-12T11:05:00+01:00" and a10["schluessel"] == "10|12.12.26 11:05"
    assert a9["art"] == "ab" and a9["nachricht"] and a9["dauer_min"] == 1
    assert a8["art"] == "ausgehend" and a8["norm"] == FREMD and a8["dauer_min"] == 4 and a8["eigene"] == HAUPT
    assert a5["art"] == "verpasst" and a5["norm"] == "" and a5["gegen"] == ""
    assert a4["art"] == "abgewiesen"
    try:
        logik.anrufliste_lesen("kein xml", ZONE)
    except ValueError:
        pass
    else:
        raise AssertionError("ungültiges XML muss auffallen")


def test_telefonbuch_und_nummern():
    kontakte = logik.telefonbuch_lesen(telefonbuch("Arbeit B", [("Max Muster", [MAX, "+49 170 1110001"]), ("Leer", [])]))
    assert kontakte == [{"name": "Max Muster", "nummern": [MAX]}]
    assert logik.im_telefonbuch(IDX, OMA) == [["0", "Oma"]]  # ohne Vorwahl gespeichert
    assert logik.im_telefonbuch(IDX, MAX) == [["1", "Max Muster"]]
    assert logik.im_telefonbuch(IDX, FREMD) == []
    nummern = logik.eigene_nummern_lesen(nummernliste((FESTNETZ_A, ""), (FESTNETZ_B, "Bert"), (FESTNETZ_A, "")))
    assert [n["nummer"] for n in nummern] == [FESTNETZ_A, FESTNETZ_B] and nummern[1]["name"] == "Bert"


def test_monitor_zeile():
    assert logik.monitor_zeile(f"12.12.26 11:05:00;RING;0;{MAX};{FESTNETZ_B};SIP1;\r\n") == {
        "art": "RING", "verbindung": "0", "gegen": MAX, "eigene": FESTNETZ_B, "leitung": "SIP1"}
    assert logik.monitor_zeile("12.12.26 11:06:00;DISCONNECT;0;42;")["dauer_s"] == 42
    assert logik.monitor_zeile("12.12.26 11:05:30;CONNECT;0;10;0170;")["nebenstelle"] == "10"
    assert logik.monitor_zeile("Unsinn") is None


# ---------------------------------------------------------------- Zuordnung


def _a(**w) -> dict:
    a = {"art": "verpasst", "norm": FREMD, "eigene": HAUPT, "name": "", "zeit": zeit(12, 11, 0).isoformat(),
         "schluessel": "1|x", "geraet": "", "dauer_min": 0}
    a.update(w)
    return a


def test_zuordnen_reihenfolge():
    d = daten()
    e = d["einstellungen"]
    # gemeinsame Nummer, unbekannt → an beide
    z = logik.zuordnen(_a(), e, [], IDX, TB_NAMEN, {})
    assert z["fuer"] == ["anna", "bert"] and z["quelle"] == "rueckfall" and "beide" in z["grund"]
    # eigene Nummer von Anna
    z = logik.zuordnen(_a(eigene=FESTNETZ_A), e, [], IDX, TB_NAMEN, {})
    assert z["fuer"] == ["anna"] and z["quelle"] == "nummer"
    # Nummer ohne Vorwahl zugeordnet
    e2 = {**e, "nummern": {"999002": ["bert"]}}
    assert logik.zuordnen(_a(eigene=FESTNETZ_B), e2, [], IDX, TB_NAMEN, {})["fuer"] == ["bert"]
    # Telefonbuch „Arbeit B“
    z = logik.zuordnen(_a(norm=MAX, name="Max Muster"), e, [], IDX, TB_NAMEN, {})
    assert z["fuer"] == ["bert"] and z["quelle"] == "telefonbuch" and "Arbeit B" in z["grund"]
    # steht auch im gemeinsamen Telefonbuch → zählt nicht
    assert logik.zuordnen(_a(norm="0711999555", name="Tante"), e, [], IDX, TB_NAMEN, {})["quelle"] == "rueckfall"
    # Stichwort im Namen geht vor dem Telefonbuch
    z = logik.zuordnen(_a(norm=MAX, name="Annas Chef"), e, [], IDX, TB_NAMEN, {})
    assert z["fuer"] == ["anna"] and z["quelle"] == "name"
    # Verlauf
    verlauf = {FREMD: {"personen": {"anna": 2, "bert": 1}}}
    z = logik.zuordnen(_a(), e, [], IDX, TB_NAMEN, verlauf)
    assert z["fuer"] == ["anna"] and z["quelle"] == "verlauf"
    # Name enthält Stichwort (auch mit Genitiv-s)
    z = logik.zuordnen(_a(name="Berts Chef"), e, [], IDX, TB_NAMEN, {})
    assert z["fuer"] == ["bert"] and z["quelle"] == "name"
    assert logik.zuordnen(_a(name="Albert"), e, [], IDX, TB_NAMEN, {})["quelle"] == "rueckfall"
    # Regel geht vor allem
    regeln = logik.regel_setzen([], FREMD, ["bert"], False, "", zeit(12, 9, 0))
    z = logik.zuordnen(_a(eigene=FESTNETZ_A), e, regeln, IDX, TB_NAMEN, {})
    assert z["fuer"] == ["bert"] and z["quelle"] == "regel"
    regeln = logik.regel_setzen(regeln, FREMD, None, True, "", zeit(12, 9, 0))
    assert len(regeln) == 1 and logik.zuordnen(_a(), e, regeln, IDX, TB_NAMEN, {})["ignorieren"]
    assert logik.regel_setzen(regeln, FREMD, None, False, "", zeit(12, 9, 0)) == []
    # Rückfall nur an Personen mit Haken
    e3 = copy.deepcopy(e)
    e3["personen"][1]["rueckfall"] = False
    assert logik.zuordnen(_a(), e3, [], IDX, TB_NAMEN, {})["fuer"] == ["anna"]
    # niemand eingetragen
    z = logik.zuordnen(_a(), {**e, "personen": []}, [], IDX, TB_NAMEN, {})
    assert z == {"fuer": [], "quelle": "rueckfall", "grund": "Noch niemand für Meldungen eingetragen."}


def test_verlauf_lernen():
    d = daten()
    assert logik.verlauf_lernen(d["verlauf"], _a(art="ausgehend", geraet="Mobilteil Anna", dauer_min=3), d["einstellungen"])
    assert d["verlauf"][FREMD]["personen"] == {"anna": 1}
    assert not logik.verlauf_lernen(d["verlauf"], _a(art="ausgehend", geraet="Mobilteil Anna", dauer_min=0),
                                    d["einstellungen"])
    assert not logik.verlauf_lernen(d["verlauf"], _a(art="verpasst", geraet="Mobilteil Anna"), d["einstellungen"])


# ---------------------------------------------------------------- Rückrufe


def test_verarbeiten_ablauf():
    d = daten()
    j = zeit(12, 11, 10)
    neu = logik.anrufliste_lesen(anrufliste(anruf(1, 2, datum(12, 11, 0), gegen=MAX, name="Max Muster")), ZONE)
    auftraege = logik.verarbeiten(d, neu, j, IDX, TB_NAMEN)
    assert [a["tun"] for a in auftraege] == ["melden"]
    r = d["rueckrufe"][0]
    assert r["fuer"] == ["bert"] and r["status"] == "offen" and r["anzahl"] == 1
    r["gemeldet"] = j.isoformat()
    # gleicher Anruf noch einmal: nichts
    assert logik.verarbeiten(d, neu, j, IDX, TB_NAMEN) == []
    # 10 Minuten später wieder: nur still aktualisieren
    neu2 = logik.anrufliste_lesen(anrufliste(anruf(2, 2, datum(12, 11, 20), gegen=MAX)), ZONE)
    auftraege = logik.verarbeiten(d, neu2, zeit(12, 11, 21), IDX, TB_NAMEN)
    assert auftraege == [{"tun": "still", "rid": r["id"], "anlass": "wieder"}] and r["anzahl"] == 2
    # eine Stunde später auf den AB: volle Meldung
    neu3 = logik.anrufliste_lesen(anrufliste(anruf(3, 1, datum(12, 12, 30), gegen=MAX, port=40, dauer="0:01",
                                                       pfad="/download.lua?path=/data/tam/rec/rec.0.001")), ZONE)
    auftraege = logik.verarbeiten(d, neu3, zeit(12, 12, 31), IDX, TB_NAMEN)
    assert auftraege[0]["tun"] == "melden" and r["art"] == "ab" and r["nachricht"] and r["anzahl"] == 3
    # Rückrufversuch ohne Gespräch: bleibt offen
    neu4 = logik.anrufliste_lesen(anrufliste(anruf(4, 3, datum(12, 13, 0), gegen=MAX, geraet="Mobilteil Anna")), ZONE)
    assert logik.verarbeiten(d, neu4, zeit(12, 13, 1), IDX, TB_NAMEN) == []
    assert r["status"] == "offen" and len(r["versuche"]) == 1
    # Rückruf mit Gespräch: erledigt, Meldungen weg
    neu5 = logik.anrufliste_lesen(anrufliste(anruf(5, 3, datum(12, 14, 0), gegen="+49 170 1110001",
                                                   geraet="Mobilteil Anna", dauer="0:03")), ZONE)
    auftraege = logik.verarbeiten(d, neu5, zeit(12, 14, 4), IDX, TB_NAMEN)
    assert auftraege == [{"tun": "weg", "rid": r["id"]}]
    assert r["status"] == "erledigt" and r["erledigt_durch"] == "automatisch" and "zurückgerufen" in r["erledigt_text"]
    assert d["verlauf"][MAX]["personen"] == {"anna": 1}  # Gespräch auf Annas Mobilteil


def test_verarbeiten_erreicht_anonym_und_abgewiesen():
    d = daten()
    neu = logik.anrufliste_lesen(anrufliste(
        anruf(1, 2, datum(12, 9, 0), gegen=FREMD),
        anruf(2, 2, datum(12, 9, 5), gegen=""),
        anruf(3, 10, datum(12, 9, 6), gegen=OMA),
        anruf(4, 1, datum(12, 9, 30), gegen=FREMD, geraet="Mobilteil Anna", dauer="0:02"),
    ), ZONE)
    auftraege = logik.verarbeiten(d, neu, zeit(12, 9, 31), IDX, TB_NAMEN)
    taten = [a["tun"] for a in auftraege]
    assert taten == ["melden", "info", "weg"], taten
    assert auftraege[1]["anlass"] == "anonym" and auftraege[1]["fuer"] == ["anna", "bert"]
    assert d["rueckrufe"][0]["status"] == "erledigt" and "wieder angerufen" in d["rueckrufe"][0]["erledigt_text"]
    # abgewiesen eingeschaltet, angenommen als Info
    d2 = daten(melden={**logik.STANDARD["melden"], "abgewiesen": True, "angenommen": True, "anonym": False})
    auftraege = logik.verarbeiten(d2, neu, zeit(12, 9, 31), IDX, TB_NAMEN)
    assert [a["tun"] for a in auftraege] == ["melden", "melden", "weg", "info"]
    # ohne automatisches Erledigen
    d3 = daten(auto_erledigt=False)
    logik.verarbeiten(d3, neu, zeit(12, 9, 31), IDX, TB_NAMEN)
    assert d3["rueckrufe"][0]["status"] == "offen"


def test_erster_import_und_aufraeumen():
    d = daten()
    anrufe = logik.anrufliste_lesen(anrufliste(
        anruf(3, 2, datum(12, 10, 0), gegen=MAX),
        anruf(2, 3, datum(12, 10, 30), gegen=OMA, dauer="0:05"),
        anruf(1, 2, datum(12, 8, 0), gegen=OMA),
        anruf(0, 2, datum(10, 8, 0), gegen=FREMD),  # älter als 24 Stunden
    ), ZONE)
    assert logik.erster_import(d, anrufe, zeit(12, 11, 0), IDX, TB_NAMEN) == 1
    offen = logik.offene(d["rueckrufe"])
    assert [r["norm"] for r in offen] == [MAX] and offen[0]["still_uebernommen"]
    assert logik.faellig(d, zeit(12, 18, 0)) == []  # keine Erinnerung an still übernommene
    d["rueckrufe"][0]["letzte"] = zeit(1, 10, 0).isoformat()
    assert logik.aufraeumen(d, zeit(12, 11, 0)) == [d["rueckrufe"][0]["id"]]
    assert d["rueckrufe"][0]["status"] == "abgelaufen"


# ---------------------------------------------------------------- Ruhezeit und Erinnerungen


def test_ruhezeit():
    e = logik.STANDARD
    assert logik.ruhe_ende(zeit(12, 23, 0), e) == zeit(13, 7, 0)
    assert logik.ruhe_ende(zeit(13, 6, 59), e) == zeit(13, 7, 0)
    assert logik.ruhe_ende(zeit(12, 12, 0), e) is None
    assert logik.ruhe_ende(zeit(12, 23, 0), {**e, "ruhe_an": False}) is None
    assert logik.ruhe_ende(zeit(12, 13, 30), {**e, "ruhe_von": "13:00", "ruhe_bis": "15:00"}) == zeit(12, 15, 0)


def test_faellig():
    d = daten()
    r = logik.rueckruf_neu(_a(norm=MAX), {"fuer": ["bert"]}, zeit(12, 10, 0))
    r["gemeldet"] = zeit(12, 10, 0).isoformat()
    d["rueckrufe"].append(r)
    assert logik.faellig(d, zeit(12, 12, 0)) == []
    assert logik.faellig(d, zeit(12, 13, 0)) == [{"tun": "erinnern", "rid": r["id"], "anlass": "erinnerung"}]
    r["erinnert"] = 1
    assert logik.faellig(d, zeit(12, 18, 0)) == []
    r["spaeter_bis"] = zeit(12, 19, 0).isoformat()
    assert logik.faellig(d, zeit(12, 19, 0))[0]["anlass"] == "spaeter"
    r["spaeter_bis"] = None
    r["melden_ab"] = zeit(13, 7, 0).isoformat()
    assert logik.faellig(d, zeit(12, 23, 30)) == []  # Ruhezeit
    assert logik.faellig(d, zeit(13, 7, 0))[0] == {"tun": "melden", "rid": r["id"], "anlass": "nachgeholt"}


# ---------------------------------------------------------------- Texte


def test_texte():
    d = daten()
    r = logik.rueckruf_neu(_a(norm=MAX, name="Max Muster", eigene=FESTNETZ_B), {"fuer": ["anna", "bert"],
                                                                                "grund": "Nicht ableitbar."},
                           zeit(12, 11, 0))
    t = logik.meldung(r, d["einstellungen"], "neu", zeit(12, 11, 5))
    assert t["titel"] == "📞 Verpasster Anruf"
    assert "Max Muster (0170 1110001)" in t["app"] and "heute 11:00 Uhr" in t["app"] and "Anna & Bert" in t["app"]
    assert "Bitte zurückrufen" in t["kurz"] and "Warum: Nicht ableitbar." in t["mail"]
    r["anzahl"] = 3
    assert logik.meldung(r, d["einstellungen"], "neu", zeit(12, 11, 5))["titel"] == "📞 3 verpasste Anrufe"
    assert logik.meldung(r, d["einstellungen"], "erinnerung", zeit(12, 14, 5))["titel"].startswith("⏰")
    i = logik.info_meldung(_a(norm=""), "anonym", zeit(12, 11, 5))
    assert "unterdrückt" in i["titel"]
    assert logik.kurz_zeit(zeit(11, 9, 0), zeit(12, 10, 0)) == "gestern 09:00"
    assert logik.kurz_zeit(zeit(8, 9, 0), zeit(12, 10, 0)) == "Di 08.12. 09:00"


# ---------------------------------------------------------------- Einstellungen und Assistent


def test_einstellungen_pruefen():
    alt = copy.deepcopy(logik.STANDARD)
    neu, fehler = logik.einstellungen_pruefen({"personen": personen(), "nummern": {"+49 711 999001": ["anna", "x"]},
                                               "ruhe_von": "21:30", "erinnern_nach_min": "90"}, alt)
    assert not fehler
    assert [p["id"] for p in neu["personen"]] == ["anna", "bert"]
    assert neu["nummern"] == {FESTNETZ_A: ["anna"]} and neu["ruhe_von"] == "21:30" and neu["erinnern_nach_min"] == 90
    assert neu["personen"][0]["whatsapp_an"] is False and neu["personen"][1]["whatsapp_an"] is True
    neu2, fehler = logik.einstellungen_pruefen({"ruhe_bis": "25:00", "personen": [{"name": "C", "whatsapp": "12"}]}, neu)
    assert len(fehler) == 2 and neu2["ruhe_von"] == "21:30"  # nichts übernommen
    _, fehler = logik.einstellungen_pruefen({"link": "dashboard"}, neu)
    assert fehler


def test_assistent_gruppe():
    d = daten()
    j = zeit(12, 11, 10)
    logik.verarbeiten(d, logik.anrufliste_lesen(anrufliste(anruf(1, 2, datum(12, 11, 0), gegen=FREMD)), ZONE),
                      j, IDX, TB_NAMEN)
    g = logik.assistent_gruppe(d, j, mit_verworfen=True)
    assert g["key"] == "rueckrufe" and len(g["eintraege"]) == 1 and g["verworfen"] == []
    e = g["eintraege"][0]
    keys = [a["key"] for a in e["aktionen"]]
    assert keys == ["erledigt", "person:anna", "person:bert", "spaeter", "ignorieren", "sperren", "box_sperren"]
    assert e["datum"] == "2026-12-12" and "0152 9998877" in e["titel"] and "für Anna & Bert" in e["unter"]
    logik.schliessen(d["rueckrufe"][0], "erledigt", j + timedelta(minutes=5), "Anna")
    g = logik.assistent_gruppe(d, j, mit_verworfen=True)
    assert g["eintraege"] == [] and g["verworfen"][0]["aktionen"][0]["key"] == "wiederherstellen"
    # Personen ohne Haken „im Assistenten“: deren Rückrufe fehlen dort
    d["einstellungen"]["personen"][0]["assistent"] = False
    logik.wieder_oeffnen(d["rueckrufe"][0])
    d["rueckrufe"][0]["fuer"] = ["anna"]
    assert logik.assistent_gruppe(d, j, mit_verworfen=False)["eintraege"] == []


# ---------------------------------------------------------------- Anrufbeantworter


def test_anrufbeantworter_lesen():
    tams = logik.ab_liste_lesen(ab_liste_xml())
    assert tams == [{"index": 0, "name": "Anrufbeantworter 1", "an": True, "anzeigen": True},
                    {"index": 1, "name": "Anrufbeantworter 2", "an": False, "anzeigen": False}]
    liste = logik.ab_nachrichten_lesen(ab_nachrichten_xml(
        ab_nachricht(2, datum(12, 11, 20), MAX, name="Max Muster"),
        ab_nachricht(1, datum(11, 9, 0), OMA, neu=False)), ZONE)
    assert [m["index"] for m in liste] == [2, 1]
    m = liste[0]
    assert m["schluessel"] == "0-2" and m["neu"] and m["norm"] == MAX and m["name"] == "Max Muster"
    assert m["pfad"] == "/download.lua?path=/data/tam/rec/rec.0.002" and m["zeit"] == zeit(12, 11, 20).isoformat()
    assert not liste[1]["neu"]
    assert logik.ab_kennung("/download.lua?path=/data/tam/rec/rec.0.012") == (0, 12)
    assert logik.ab_pfad("/download.lua?path=x") == "/download.lua?path=x"
    # zum Anruf: über die Aufnahme in der Anrufliste oder Nummer und Zeit
    anrufe = logik.anrufliste_lesen(anrufliste(
        anruf(7, 1, datum(12, 11, 20), gegen=MAX, port=40, dauer="0:01", pfad="/download.lua?path=/data/tam/rec/rec.0.002"),
        anruf(6, 1, datum(11, 9, 1), gegen=OMA, port=40, dauer="0:01")), ZONE)
    assert anrufe[0]["ab"] == [0, 2]
    assert logik.ab_zu_anruf(liste[0], anrufe) == anrufe[0]["schluessel"]
    assert logik.ab_zu_anruf(liste[1], anrufe) == anrufe[1]["schluessel"]  # Nummer, eine Minute daneben


def test_aufnahme_fuer_browser():
    wav, art = logik.wav_fuer_browser(alaw_wav(bytes([0xD5, 0x55, 0x2A])))
    assert art == "A-law 8000 Hz → PCM" and wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    import struct
    assert struct.unpack("<HHIIHH", wav[20:36]) == (1, 1, 8000, 16000, 2, 16)
    proben = struct.unpack("<3h", wav[44:50])
    assert proben == (8, -8, -32256)  # G.711 A-law: 0xD5 → +8, 0x55 → −8, 0x2A → −32256
    # µ-law-Tabelle: 0xFF ist Stille, 0x00 der lauteste negative Wert
    logik._tabellen()  # noqa: SLF001
    assert logik._ULAW[0xFF] == 0 and logik._ULAW[0x00] == -32124  # noqa: SLF001
    # PCM bleibt, wie es ist; ohne Kopf wird als A-law gelesen
    pcm = logik._wav(b"\x01\x00\x02\x00", 8000)  # noqa: SLF001
    assert logik.wav_fuer_browser(pcm) == (pcm, "WAV Format 1, 16 Bit, 8000 Hz")
    roh, art = logik.wav_fuer_browser(bytes([0xD5] * 10))
    assert roh[:4] == b"RIFF" and "ohne Kopf" in art
    # Dauer aus dem Kopf: 16 kHz, 16 Bit = 32000 Bytes je Sekunde; A-law 8 kHz wird zu 16000 Bytes je Sekunde
    import struct as st
    fmt = st.pack("<HHIIHH", 1, 1, 16000, 32000, 2, 16)
    breit = b"RIFF" + st.pack("<I", 36 + 64000) + b"WAVE" + b"fmt " + st.pack("<I", 16) + fmt + b"data" + st.pack("<I", 64000) + bytes(64000)
    assert logik.wav_dauer(breit) == 2.0
    assert logik.wav_dauer(logik.wav_fuer_browser(alaw_wav(bytes(8000)))[0]) == 1.0
    assert logik.wav_dauer(b"kein wav") is None


def test_verbund_schluessel_und_meldungen():
    # gleicher Schlüssel wie PebsWeitergeben.schluessel in den Karten (Wert aus dem peBs Assistenten)
    assert logik.wg_schluessel("peBs Kontoauszüge", "hinweis:neu:777e94a5") == "w1hgpxyn"
    assert logik.anruf_schluessel("1|01.01.26 10:00") == logik.wg_schluessel(
        "peBs FRITZ!Box-Infos", "fritz-anruf-1|01.01.26 10:00")
    r = {"id": "r1", "status": "offen", "nummer": "01701110001", "anrufe": ["a1", "a2", "a3", "a4"]}
    vorher = logik.verbund_stand([r])
    assert logik.verbund_meldungen(vorher, [r]) == []  # nichts geändert
    r["status"] = "erledigt"
    m = logik.verbund_meldungen(vorher, [r])
    assert [x["id"] for x in m] == ["anruf:a2", "anruf:a3", "anruf:a4"]  # die letzten drei Anrufe
    assert all(x["status"] == "erledigt" and x["schluessel"] == logik.anruf_schluessel(x["id"][6:]) for x in m)
    # „abgelaufen“ meldet nichts, wieder offen nach erledigt schon
    assert logik.verbund_meldungen({"r1": "offen"}, [{**r, "status": "abgelaufen"}]) == []
    assert {x["status"] for x in logik.verbund_meldungen({"r1": "erledigt"}, [{**r, "status": "offen"}])} == {"offen"}
    assert logik.verbund_meldungen({}, [r]) == []  # neuer Rückruf: nichts zu melden


def test_anrufbeantworter_ohne_nachricht():
    """Legt der Anrufer bei der Ansage auf, schreibt die FRITZ!Box trotzdem 0:01 – das ist keine Nachricht (1.10.1)."""
    ohne = anruf(20, 1, datum(12, 9, 38), gegen=FREMD, port=40, geraet="Anrufbeantworter", dauer="0:01")
    mit = anruf(21, 1, datum(12, 10, 0), gegen=MAX, port=40, geraet="Anrufbeantworter", dauer="0:01",
                pfad="/download.lua?path=/data/tam/rec/rec.0.004")
    spaeter = anruf(22, 1, datum(12, 10, 30), gegen=OMA, port=40, geraet="Anrufbeantworter", dauer="0:01")
    liste = logik.anrufliste_lesen(anrufliste(ohne, mit, spaeter), ZONE)
    a22, a21, a20 = liste
    assert a20["art"] == "ab" and not a20["nachricht"] and a21["nachricht"] and not a22["nachricht"]
    r20 = {"id": "r20", "art": "ab", "nachricht": True, "anrufe": [a20["schluessel"]]}  # so stand es bis 1.10.0
    r22 = {"id": "r22", "art": "ab", "nachricht": False, "anrufe": [a22["schluessel"]]}
    alt = {"id": "ralt", "art": "ab", "nachricht": True, "anrufe": ["1|01.12.26 08:00"]}  # Anruf nicht mehr in der Liste
    d = {"anrufe": liste, "rueckrufe": [r20, r22, alt]}
    # die Aufnahme zu Anruf 22 steht nur in der Nachrichtenliste (gleiche Nummer, gleiche Minute)
    nachrichten = logik.ab_nachrichten_lesen(ab_nachrichten_xml(ab_nachricht(5, datum(12, 10, 30), OMA)), ZONE)
    assert logik.ab_abgleichen(d, nachrichten) == ["r22"]
    assert not a20["nachricht"] and a21["nachricht"] and a22["nachricht"]
    assert not r20["nachricht"] and r22["nachricht"] and alt["nachricht"]
    assert logik.titel_text(r20, "neu") == "📞 Anruf beim Anrufbeantworter"
    assert logik.ab_abgleichen(d, nachrichten) == []  # zweiter Lauf ändert nichts


def test_wav_fuer_sprache():
    import array
    import struct

    def wav(werte, rate, kanaele=1):
        roh = array.array("h", werte).tobytes()
        kopf = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(roh), b"WAVE", b"fmt ", 16, 1, kanaele, rate,
                           rate * 2 * kanaele, 2 * kanaele, 16, b"data", len(roh))
        return kopf + roh

    toene, gekuerzt = logik.wav_fuer_sprache(wav([1, 2, 3, 4], 16000))
    assert array.array("h", toene).tolist() == [1, 2, 3, 4] and not gekuerzt
    toene, _ = logik.wav_fuer_sprache(wav([0, 100, 200], 8000))  # 8 kHz → 16 kHz, dazwischen gemittelt
    assert array.array("h", toene).tolist() == [0, 50, 100, 150, 200, 200]
    toene, _ = logik.wav_fuer_sprache(wav([10, 30, -10, -30], 16000, kanaele=2))  # zwei Kanäle → einer
    assert array.array("h", toene).tolist() == [20, -20]
    toene, gekuerzt = logik.wav_fuer_sprache(wav([7] * (16000 * (logik.SPRACHE_MAX_S + 2)), 16000))
    assert gekuerzt and len(toene) == 2 * 16000 * logik.SPRACHE_MAX_S
    with pytest.raises(ValueError):
        logik.wav_fuer_sprache(b"kein wav")


def test_nachricht_text_stand_und_gruppe():
    jetzt = zeit(12, 12, 0)
    assert logik.ab_text_faellig(None, jetzt) and not logik.ab_text_faellig({"stand": "ok"}, jetzt)
    fehler = {"stand": "fehler", "versuche": 1, "zeit": logik.iso(zeit(12, 11, 55))}
    assert not logik.ab_text_faellig(fehler, jetzt) and logik.ab_text_faellig(fehler, zeit(12, 12, 30))
    assert not logik.ab_text_faellig({**fehler, "versuche": logik.AB_TEXT_VERSUCHE}, zeit(12, 13, 0))
    assert logik.ab_text_anzeige(None, False)["text_stand"] == "aus"
    lang = logik.ab_text_anzeige({"stand": "ok", "text": "Hallo", "gekuerzt": True}, True)
    assert lang["text"] == "Hallo" and "ersten" in lang["text_hinweis"]
    m = {"schluessel": "0-3", "zeit": "2026-12-12T11:20:00+01:00", "neu": False, "wer": "Oma", "dauer_min": 2,
         "fuer_namen": ["Anna"], "url": "/api/pebs_fritzbox/ab/0/3", "text": "", "text_hinweis": "Kein Text erkannt – bitte anhören."}
    g = logik.ab_gruppe([m], jetzt, True)
    e = g["eintraege"][0]
    assert g["oben"] is True and e["id"] == "0-3|2026-12-12T11:20:00+01:00"
    assert e["unter"] == "schon gehört · heute 11:20 Uhr · 2 Min. · für Anna" and e["hinweis"] == m["text_hinweis"]
    assert [a["key"] for a in e["aktionen"]] == ["loeschen", "neu"]
    assert "<" not in str(g) and "{" not in g["text"]
