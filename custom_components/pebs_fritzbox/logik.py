"""Reine Logik ohne Home Assistant (testbar mit ``python -m pytest tests``).

- Anrufliste, Telefonbücher, eigene Nummern und Zeilen des Anrufmonitors der FRITZ!Box lesen
- Nummern vergleichen und anzeigen
- Anrufe der passenden Person zuordnen (Regel → angerufene Nummer → Name → Verlauf → Telefonbuch → an alle)
- Rückrufe führen (neu, wiederholt, automatisch erledigt), Erinnerungen und Ruhezeit
- Texte der Meldungen, Einträge für den peBs Assistent, Einstellungen prüfen
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, tzinfo
import re
import secrets
from typing import Any
import xml.etree.ElementTree as ET

# Typ in der Anrufliste der FRITZ!Box → Art
TYP_ANGENOMMEN = 1
TYP_VERPASST = 2
TYP_AUSGEHEND = 3
TYP_AKTIV_EIN = 9
TYP_ABGEWIESEN = 10
TYP_AKTIV_AUS = 11

ARTEN = {
    "verpasst": "Verpasst",
    "ab": "Anrufbeantworter",
    "abgewiesen": "Abgewiesen",
    "angenommen": "Angenommen",
    "ausgehend": "Ausgehend",
}
MELDE_ARTEN = ("verpasst", "ab", "abgewiesen")  # daraus wird ein Rückruf
NUMMER_ARTEN = {
    "mobil": "Mobil",
    "festnetz": "Festnetz",
    "ortsnetz": "Festnetz (ohne Vorwahl)",
    "ausland": "Ausland",
    "service": "Service-Nummer",
    "unbekannt": "Nummer unterdrückt",
}
ZUORDNUNG_QUELLEN = {
    "regel": "festgelegt",
    "nummer": "angerufene Nummer",
    "telefonbuch": "Telefonbuch",
    "verlauf": "frühere Gespräche",
    "name": "Name im Telefonbuch",
    "rueckfall": "nicht ableitbar",
    "hand": "übernommen",
}
STATUS = ("offen", "erledigt", "ignoriert", "abgelaufen")

MAX_PERSONEN = 8
MAX_REGELN = 300
MAX_VERLAUF = 600
WIEDERHOLT_MIN = 30  # weitere Anrufe derselben Nummer innerhalb dieser Zeit: nur die App-Meldung wird aktualisiert
TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

STANDARD = {
    "fritz_eintrag": "",  # "" = automatisch (FRITZ!Box Tools mit Anrufliste), sonst entry_id
    "abfrage_s": 60,  # ohne Anrufmonitor; mit Anrufmonitor höchstens alle 5 Minuten
    "monitor": True,
    "personen": [],
    "nummern": {},  # eigene Nummer (normiert) → [Personen]
    "telefonbuecher": {},  # Telefonbuch-Nr. → [Personen]
    "geraete": {},  # Gerät (Mobilteil, Port) → [Personen]
    "melden": {"verpasst": True, "ab": True, "abgewiesen": False, "angenommen": False, "anonym": True},
    "erinnern_nach_min": 180,
    "erinnern_max": 1,
    "ruhe_an": True,
    "ruhe_von": "22:00",
    "ruhe_bis": "07:00",
    "auto_erledigt": True,
    "ablauf_tage": 7,
    "assistent": True,
    "ab_text": True,  # ab 1.11.0: Nachrichten auf dem Anrufbeantworter als Text (Spracherkennung von Home Assistant)
    "mail_konto": "",
    "link": "",
    "erster_import_h": 24,
}


# ---------------------------------------------------------------- Hilfen


def iso(wert: datetime | None) -> str | None:
    return wert.isoformat(timespec="seconds") if wert else None


def zeit(wert: Any) -> datetime | None:
    if isinstance(wert, datetime):
        return wert
    if not wert:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        return None


def text(wert: Any, laenge: int = 200) -> str:
    return re.sub(r"\s+", " ", str(wert or "")).strip()[:laenge]


def ja(wert: Any) -> bool:
    if isinstance(wert, str):
        return wert.strip().lower() in ("1", "true", "ja", "on", "yes")
    return bool(wert)


def neue_id(praefix: str = "r") -> str:
    return praefix + secrets.token_hex(4)


def slug(wert: Any) -> str:
    t = str(wert or "").strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9]+", "", t)
    return t[:20]


def namen_text(namen: list[str]) -> str:
    namen = [n for n in namen if n]
    if not namen:
        return ""
    if len(namen) == 1:
        return namen[0]
    return ", ".join(namen[:-1]) + " & " + namen[-1]


def _xml(text_: str) -> ET.Element | None:
    if not text_:
        return None
    try:
        return ET.fromstring(text_.encode("utf-8") if isinstance(text_, str) else text_)
    except ET.ParseError:
        return None


def _t(el: ET.Element, name: str) -> str:
    x = el.find(name)
    return (x.text or "").strip() if x is not None and x.text else ""


# ---------------------------------------------------------------- Nummern


def nummer_norm(roh: Any) -> str:
    """Nur Ziffern; +49/0049 → 0, sonst + → 00. Interne Nummern (**…) und unterdrückte ergeben ''."""
    s = str(roh or "").strip()
    s = re.sub(r"^(sip|isdn|pots|umts|tel)\s*\d*\s*:\s*", "", s, flags=re.I)
    if s.startswith("**") or s.startswith("*"):
        return ""
    plus = s.startswith("+")
    ziffern = re.sub(r"\D", "", s)
    if not ziffern:
        return ""
    if plus:
        ziffern = "00" + ziffern
    if ziffern.startswith("0049"):
        ziffern = "0" + ziffern[4:]
    return ziffern


def gleiche_nummer(a: Any, b: Any, mindest: int = 6) -> bool:
    """Gleiche Nummer – auch wenn eine ohne Vorwahl gespeichert ist (endet mit ihr, mindestens 6 Ziffern)."""
    a, b = nummer_norm(a), nummer_norm(b)
    if not a or not b:
        return False
    if a == b:
        return True
    kurz, lang = sorted((a, b), key=len)
    return len(kurz) >= mindest and not kurz.startswith("0") and lang.endswith(kurz)


def nummer_art(roh: Any) -> str:
    n = nummer_norm(roh)
    if not n:
        return "unbekannt"
    if n.startswith("00"):
        return "ausland"
    if re.match(r"^01[5-7]", n):
        return "mobil"
    if re.match(r"^0(800|180|137|138|900|700|116|118)", n):
        return "service"
    if n.startswith("0"):
        return "festnetz"
    return "ortsnetz"


def nummer_anzeige(roh: Any) -> str:
    n = nummer_norm(roh)
    if not n:
        return ""
    if n.startswith("00"):
        return "+" + n[2:]
    if not n.startswith("0") and len(n) >= 9:
        n = "0" + n  # die FRITZ!Box nennt eigene Nummern oft ohne die 0 der Vorwahl
    if re.match(r"^01[5-7]\d", n):
        return f"{n[:4]} {n[4:]}"
    return n


def tel_link(roh: Any) -> str:
    n = nummer_norm(roh)
    return f"tel:{n}" if n else ""


def whatsapp_nummer(roh: Any) -> str:
    """Für WhatsApp: Ländervorwahl ohne + (0176… → 49176…); '' wenn ungültig."""
    s = str(roh or "").strip()
    if not s:
        return ""
    plus = s.startswith("+")
    z = re.sub(r"\D", "", s)
    if not z:
        return ""
    if plus:
        pass
    elif z.startswith("00"):
        z = z[2:]
    elif z.startswith("0"):
        z = "49" + z[1:]
    return z if 8 <= len(z) <= 15 else ""


# ---------------------------------------------------------------- FRITZ!Box-Daten lesen


def _datum(roh: str, zone: tzinfo) -> datetime | None:
    try:
        return datetime.strptime(roh.strip(), "%d.%m.%y %H:%M").replace(tzinfo=zone)
    except (ValueError, AttributeError):
        return None


def _dauer_min(roh: str) -> int:
    m = re.match(r"^\s*(\d+):(\d{1,2})\s*$", roh or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else 0


def ist_ab(port: int, geraet: str) -> bool:
    return 40 <= port <= 49 or bool(re.search(r"anrufbeantworter|\bab\b|\btam\b", geraet or "", re.I))


def anrufliste_lesen(xml_text: str, zone: tzinfo) -> list[dict[str, Any]]:
    """Anrufliste (calllist.lua) → Anrufe, neueste zuerst. Laufende Gespräche (Typ 9/11) und interne fallen weg."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        raise ValueError("Anrufliste nicht lesbar")
    aus = []
    for c in wurzel.iter("Call"):
        try:
            typ = int(_t(c, "Type") or 0)
        except ValueError:
            continue
        if typ not in (TYP_ANGENOMMEN, TYP_VERPASST, TYP_AUSGEHEND, TYP_ABGEWIESEN):
            continue
        roh_datum = _t(c, "Date")
        datum = _datum(roh_datum, zone)
        if datum is None:
            continue
        if typ == TYP_AUSGEHEND:
            gegen, eigene = _t(c, "Called"), _t(c, "CallerNumber") or _t(c, "Caller")
        else:
            gegen, eigene = _t(c, "Caller"), _t(c, "CalledNumber") or _t(c, "Called")
        if gegen.startswith("**"):
            continue  # interner Anruf zwischen Telefonen
        try:
            port = int(_t(c, "Port") or -1)
        except ValueError:
            port = -1
        geraet = _t(c, "Device")
        dauer = _dauer_min(_t(c, "Duration"))
        if typ == TYP_VERPASST:
            art = "verpasst"
        elif typ == TYP_ABGEWIESEN:
            art = "abgewiesen"
        elif typ == TYP_AUSGEHEND:
            art = "ausgehend"
        else:
            art = "ab" if ist_ab(port, geraet) else "angenommen"
        try:
            kennung = int(_t(c, "Id") or 0)
        except ValueError:
            kennung = 0
        norm = nummer_norm(gegen)
        aus.append({
            "schluessel": f"{kennung}|{roh_datum}",
            "id": kennung,
            "typ": typ,
            "art": art,
            "zeit": iso(datum),
            "gegen": gegen if norm else "",
            "norm": norm,
            "name": text(_t(c, "Name"), 80),
            "eigene": nummer_norm(eigene),
            "geraet": text(geraet, 60),
            "port": port,
            "dauer_min": dauer,
            # Nur mit Aufnahme (Path) – die Dauer sagt nichts: Die FRITZ!Box zählt schon die Ansage als 1 Minute.
            "nachricht": bool(_t(c, "Path")),
            "ab": list(ab_kennung(_t(c, "Path")) or []) or None,
        })
    aus.sort(key=lambda a: (a["zeit"], a["id"]), reverse=True)
    return aus


def telefonbuch_lesen(xml_text: str) -> list[dict[str, Any]]:
    """Telefonbuch (XML der FRITZ!Box) → Kontakte mit Name und normierten Nummern."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        return []
    aus = []
    for k in wurzel.iter("contact"):
        name = ""
        p = k.find("person")
        if p is not None:
            name = _t(p, "realName")
        nummern = [nummer_norm(n.text) for n in k.iter("number") if n.text]
        nummern = [n for n in dict.fromkeys(nummern) if n]
        if nummern:
            aus.append({"name": text(name, 80), "nummern": nummern})
    return aus


def telefonbuch_index(buecher: list[dict[str, Any]]) -> dict[str, list[list[str]]]:
    """Nummer → [[Telefonbuch-Nr., Name im Telefonbuch], …]"""
    index: dict[str, list[list[str]]] = {}
    for b in buecher:
        for k in b.get("kontakte") or []:
            for n in k.get("nummern") or []:
                eintraege = index.setdefault(n, [])
                if [str(b["id"]), k.get("name") or ""] not in eintraege:
                    eintraege.append([str(b["id"]), k.get("name") or ""])
    return index


def im_telefonbuch(index: dict[str, list[list[str]]], nummer: Any) -> list[list[str]]:
    n = nummer_norm(nummer)
    if not n:
        return []
    if n in index:
        return index[n]
    for k, v in index.items():  # im Telefonbuch ohne Vorwahl gespeichert
        if not k.startswith("0") and len(k) >= 6 and n.endswith(k):
            return v
    return []


# ---------------------------------------------------------------- Rufsperren der FRITZ!Box (ab 1.9.0)


def sperrliste_lesen(xml_text: str) -> list[dict[str, Any]]:
    """Sperrliste (XML wie ein Telefonbuch) → [{uid, name, nummern: [{norm, bereich}]}]. „…*“ sperrt einen Bereich."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        raise ValueError("Die Sperrliste der FRITZ!Box ist nicht lesbar.")
    aus = []
    for k in wurzel.iter("contact"):
        p = k.find("person")
        nummern: list[dict[str, Any]] = []
        for n in k.iter("number"):
            roh = str(n.text or "").strip()
            x = {"norm": nummer_norm(roh), "bereich": roh.endswith("*")}
            if x["norm"] and x not in nummern:
                nummern.append(x)
        if nummern:
            uid = _t(k, "uniqueid")
            aus.append({"uid": int(uid) if uid.isdigit() else None,
                        "name": text(_t(p, "realName") if p is not None else "", 80), "nummern": nummern})
    return aus


def sperre_finden(liste: list[dict[str, Any]], nummer: Any) -> dict[str, Any] | None:
    """Eintrag der Sperrliste, der diese Nummer sperrt – die genaue Nummer vor einem Bereich."""
    norm = nummer_norm(nummer)
    if not norm:
        return None
    bereich = None
    for s in liste:
        for n in s.get("nummern") or []:
            if n["norm"] == norm and not n.get("bereich"):
                return s
            if n.get("bereich") and norm.startswith(n["norm"]):
                bereich = bereich or s
    return bereich


def sperrbar(nummer: Any, eigene: list[dict[str, Any]]) -> str:
    """'' wenn die Nummer gesperrt werden darf, sonst der Grund."""
    norm = nummer_norm(nummer)
    if not norm:
        return "Ohne Rufnummer lässt sich nichts sperren."
    if not norm.startswith("0") or len(norm) < 7:
        return "Bitte die ganze Nummer mit Vorwahl angeben."
    if any(gleiche_nummer(norm, n.get("nummer")) for n in eigene):
        return "Das ist eine eigene Rufnummer."
    return ""


def sperre_xml(nummer: Any, name: Any) -> str:
    """Neuer Eintrag für SetCallBarringEntry (ohne uniqueid – die vergibt die FRITZ!Box)."""
    k = ET.Element("contact")
    ET.SubElement(k, "category").text = "0"
    ET.SubElement(ET.SubElement(k, "person"), "realName").text = text(name, 60) or "Gesperrt (Home Assistant)"
    ET.SubElement(ET.SubElement(k, "telephony"), "number", {"type": "home", "prio": "1", "id": "0"}).text = nummer_norm(nummer)
    return ET.tostring(k, encoding="unicode")


def eigene_nummern_lesen(xml_text: str) -> list[dict[str, Any]]:
    """Antwort von X_VoIP1 X_AVM-DE_GetNumbers → eigene Rufnummern."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        return []
    aus = []
    for item in wurzel.iter("Item"):
        n = nummer_norm(_t(item, "Number"))
        if n and not any(x["nummer"] == n for x in aus):
            aus.append({"nummer": n, "typ": _t(item, "Type").replace("e", "", 1) or "", "name": text(_t(item, "Name"), 40)})
    return aus


def monitor_zeile(zeile: str) -> dict[str, Any] | None:
    """Zeile des Anrufmonitors (Port 1012) → Ereignis oder None."""
    teile = (zeile or "").strip().split(";")
    if len(teile) < 4:
        return None
    art = teile[1]

    def t(i: int) -> str:
        return teile[i].strip() if len(teile) > i else ""

    if art == "RING":
        return {"art": art, "verbindung": t(2), "gegen": t(3), "eigene": t(4), "leitung": t(5)}
    if art == "CALL":
        return {"art": art, "verbindung": t(2), "nebenstelle": t(3), "eigene": t(4), "gegen": t(5), "leitung": t(6)}
    if art == "CONNECT":
        return {"art": art, "verbindung": t(2), "nebenstelle": t(3), "gegen": t(4)}
    if art == "DISCONNECT":
        return {"art": art, "verbindung": t(2), "dauer_s": int(t(3)) if t(3).isdigit() else 0}
    return None


# ---------------------------------------------------------------- Anrufbeantworter


def ab_pfad(pfad: Any) -> str:
    """Pfad der Aufnahme zum Herunterladen (/download.lua?path=/data/tam/rec/rec.0.002)."""
    p = str(pfad or "").strip()
    if not p:
        return ""
    if p.startswith("/download.lua"):
        return p
    return "/download.lua?path=" + p


def ab_kennung(pfad: Any) -> tuple[int, int] | None:
    """(Anrufbeantworter, Nachricht) aus dem Dateinamen rec.<tam>.<nr>."""
    m = re.search(r"rec\.(\d+)\.(\d+)", str(pfad or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def ab_liste_lesen(xml_text: str) -> list[dict[str, Any]]:
    """Antwort von X_AVM-DE_TAM GetList → Anrufbeantworter mit Nummer, Name, an/aus."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        return []
    aus = []
    for item in wurzel.iter("Item"):
        try:
            nr = int(_t(item, "Index") or 0)
        except ValueError:
            continue
        aus.append({"index": nr, "name": text(_t(item, "Name"), 40) or f"Anrufbeantworter {nr + 1}",
                    "an": _t(item, "Enable") == "1", "anzeigen": _t(item, "Display") != "0"})
    return aus


def ab_nachrichten_lesen(xml_text: str, zone: tzinfo) -> list[dict[str, Any]]:
    """Nachrichtenliste eines Anrufbeantworters (GetMessageList) → Nachrichten, neueste zuerst."""
    wurzel = _xml(xml_text)
    if wurzel is None:
        raise ValueError("Nachrichtenliste nicht lesbar")
    aus = []
    for m in wurzel.iter("Message"):
        try:
            nr = int(_t(m, "Index"))
            tam = int(_t(m, "Tam") or 0)
        except ValueError:
            continue
        datum = _datum(_t(m, "Date"), zone)
        nummer = _t(m, "Number")
        aus.append({
            "schluessel": f"{tam}-{nr}",
            "tam": tam,
            "index": nr,
            "zeit": iso(datum),
            "dauer_min": _dauer_min(_t(m, "Duration")),
            "neu": _t(m, "New") == "1",
            "name": text(_t(m, "Name"), 80),
            "norm": nummer_norm(nummer),
            "eigene": nummer_norm(_t(m, "Called")),
            "im_buch": _t(m, "Inbook") == "1",
            "pfad": ab_pfad(_t(m, "Path")),
        })
    aus.sort(key=lambda x: (x.get("zeit") or "", x["index"]), reverse=True)
    return aus


def ab_zu_anruf(nachricht: dict[str, Any], anrufe: list[dict[str, Any]]) -> str | None:
    """Der Anruf in der Anrufliste zu einer Nachricht: gleiche Aufnahme (Pfad) oder gleiche Nummer ±3 Minuten."""
    kennung = (nachricht.get("tam"), nachricht.get("index"))
    zeit_n = zeit(nachricht.get("zeit"))
    for a in anrufe:
        if a.get("art") != "ab":
            continue
        if a.get("ab") and tuple(a["ab"]) == kennung:
            return a.get("schluessel")
    for a in anrufe:
        if a.get("art") != "ab" or not zeit_n:
            continue
        z = zeit(a.get("zeit"))
        if z and abs((z - zeit_n).total_seconds()) <= 180 and (
                gleiche_nummer(a.get("norm"), nachricht.get("norm")) or not (a.get("norm") or nachricht.get("norm"))):
            return a.get("schluessel")
    return None


def ab_abgleichen(daten: dict[str, Any], nachrichten: list[dict[str, Any]]) -> list[str]:
    """„Nachricht“ an Anrufen und Rückrufen nach dem richten, was wirklich in der FRITZ!Box liegt.

    Ein Anruf beim Anrufbeantworter hat nur dann eine Nachricht, wenn die Anrufliste eine Aufnahme nennt (`ab`)
    oder die Nachrichtenliste eine passende Nachricht hat – legt der Anrufer bei der Ansage auf, gibt es keine.
    Zurück: Kennungen der Rückrufe, bei denen erst jetzt eine Nachricht dazukam.
    """
    anrufe = daten.get("anrufe") or []
    mit = {k for k in (ab_zu_anruf(m, anrufe) for m in nachrichten) if k}
    stand: dict[str, bool] = {}
    for a in anrufe:
        if a.get("art") != "ab":
            continue
        a["nachricht"] = bool(a.get("ab")) or a.get("schluessel") in mit
        stand[a.get("schluessel") or ""] = a["nachricht"]
    dazu: list[str] = []
    for r in daten.get("rueckrufe") or []:
        if r.get("art") != "ab":
            continue
        schluessel = r.get("anrufe") or []
        bekannt = [stand[k] for k in schluessel if k in stand]
        if any(bekannt):
            if not r.get("nachricht"):
                dazu.append(r.get("id") or "")
            r["nachricht"] = True
        elif bekannt and len(bekannt) == len(schluessel):
            r["nachricht"] = False
    return dazu


# ---------------------------------------------------------------- Nachricht als Text (ab 1.11.0)

SPRACHE_HZ = 16000
SPRACHE_MAX_S = 58  # der Dienst von Home Assistant Cloud nimmt rund eine Minute am Stück
AB_TEXT_MAX = 1500
AB_TEXT_VERSUCHE = 3
AB_TEXT_PAUSE_MIN = 15
AB_TEXT_STAND = {"ok": "", "leer": "Kein Text erkannt – bitte anhören.", "fehler": "Text konnte nicht erkannt werden – bitte anhören.",
                 "ohne": "Keine Spracherkennung in Home Assistant eingerichtet.", "laeuft": "Text wird erkannt …"}


def ab_text_schluessel(nachricht: dict[str, Any]) -> str:
    """Kennung einer Nachricht für ihren Text – mit der Zeit, weil die FRITZ!Box Nummern neu vergibt."""
    return f"{nachricht.get('tam')}-{nachricht.get('index')}|{nachricht.get('zeit') or ''}"


def wav_fuer_sprache(wav: bytes) -> tuple[bytes, bool]:
    """16-Bit-PCM-WAV → rohe Töne für die Spracherkennung: mono, 16 kHz, höchstens SPRACHE_MAX_S Sekunden.
    Zurück: (Töne, gekürzt). ValueError, wenn es kein 16-Bit-PCM-WAV ist."""
    import array  # noqa: PLC0415
    import struct  # noqa: PLC0415
    import sys  # noqa: PLC0415

    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise ValueError("kein WAV")
    pos, fmt, roh = 12, None, b""
    while pos + 8 <= len(wav):
        kennung, groesse = wav[pos:pos + 4], struct.unpack("<I", wav[pos + 4:pos + 8])[0]
        inhalt = wav[pos + 8:pos + 8 + groesse]
        if kennung == b"fmt " and len(inhalt) >= 16:
            fmt = struct.unpack("<HHIIHH", inhalt[:16])
        elif kennung == b"data" and fmt:
            roh = inhalt
            break
        pos += 8 + groesse + (groesse & 1)
    if not fmt or fmt[0] != 1 or fmt[5] != 16 or not fmt[2] or not fmt[1]:
        raise ValueError("kein 16-Bit-PCM")
    kanaele, rate = fmt[1], fmt[2]
    werte = array.array("h")
    werte.frombytes(roh[:len(roh) - len(roh) % (2 * kanaele)])
    if sys.byteorder != "little":
        werte.byteswap()
    if kanaele > 1:
        werte = array.array("h", (sum(werte[i:i + kanaele]) // kanaele for i in range(0, len(werte), kanaele)))
    hoechstens = SPRACHE_MAX_S * rate
    gekuerzt = len(werte) > hoechstens
    if gekuerzt:
        werte = werte[:hoechstens]
    if rate != SPRACHE_HZ and werte:
        n = max(1, len(werte) * SPRACHE_HZ // rate)
        letzter = len(werte) - 1
        neu = array.array("h", bytes(2 * n))
        for i in range(n):
            x = i * rate / SPRACHE_HZ
            j = int(x)
            a = werte[min(j, letzter)]
            neu[i] = int(a + (werte[min(j + 1, letzter)] - a) * (x - j))
        werte = neu
    if sys.byteorder != "little":
        werte.byteswap()
    return werte.tobytes(), gekuerzt


def ab_text_sauber(wert: Any) -> str:
    return text(" ".join(str(wert or "").split()), AB_TEXT_MAX)


def ab_text_faellig(eintrag: dict[str, Any] | None, jetzt: datetime) -> bool:
    """Soll der Text dieser Nachricht (noch einmal) erkannt werden?"""
    if not eintrag:
        return True
    if eintrag.get("stand") in ("ok", "leer"):
        return False
    if int(eintrag.get("versuche") or 0) >= AB_TEXT_VERSUCHE:
        return False
    letzter = zeit(eintrag.get("zeit"))
    return letzter is None or jetzt - letzter >= timedelta(minutes=AB_TEXT_PAUSE_MIN)


def ab_text_anzeige(eintrag: dict[str, Any] | None, an: bool) -> dict[str, str]:
    """Text und Stand einer Nachricht für Karte und Assistent."""
    if not an:
        return {"text": "", "text_stand": "aus", "text_hinweis": ""}
    if not eintrag:
        return {"text": "", "text_stand": "laeuft", "text_hinweis": AB_TEXT_STAND["laeuft"]}
    stand = str(eintrag.get("stand") or "fehler")
    hinweis = AB_TEXT_STAND.get(stand, "")
    if stand == "ok" and eintrag.get("gekuerzt"):
        hinweis = f"Nur die ersten {SPRACHE_MAX_S} Sekunden als Text – der Rest nur zum Anhören."
    if stand == "fehler" and int(eintrag.get("versuche") or 0) < AB_TEXT_VERSUCHE:
        hinweis = "Text noch nicht erkannt – wird noch einmal versucht."
    return {"text": str(eintrag.get("text") or ""), "text_stand": stand, "text_hinweis": hinweis}


def ab_gruppe(nachrichten: list[dict[str, Any]], jetzt: datetime, text_an: bool) -> dict[str, Any]:
    """Gruppe „Anrufbeantworter“ für den peBs Assistent – steht dort ganz oben (`oben`).
    `nachrichten` = Nachrichten der Ansicht (mit wer, fuer_namen, url, text …)."""
    eintraege = []
    for m in nachrichten:
        unter = ["neu" if m.get("neu") else "schon gehört", f"{kurz_zeit(zeit(m.get('zeit')), jetzt)} Uhr"]
        if m.get("dauer_min"):
            unter.append(f"{m['dauer_min']} Min.")
        fuer = namen_text(m.get("fuer_namen") or [])
        if fuer:
            unter.append(f"für {fuer}")
        hinweis = f"„{m['text']}“" if m.get("text") else ""
        if m.get("text_hinweis"):
            hinweis = f"{hinweis}\n{m['text_hinweis']}".strip()
        aktionen = [{"key": "loeschen", "name": "In der FRITZ!Box löschen", "icon": "mdi:delete-outline",
                     "frage": "Nachricht in der FRITZ!Box löschen? Sie ist danach auch dort weg."}]
        aktionen.append({"key": "gelesen", "name": "Als gehört markieren", "icon": "mdi:email-open-outline"}
                        if m.get("neu") else {"key": "neu", "name": "Als neu markieren", "icon": "mdi:email-outline"})
        eintraege.append({
            "id": f"{m.get('schluessel')}|{m.get('zeit') or ''}", "datum": (m.get("zeit") or "")[:10],
            "titel": f"Nachricht von {m.get('wer') or 'Unbekannt'}", "unter": " · ".join(unter), "hinweis": hinweis,
            "datei": m.get("url"), "datei_text": "Nachricht anhören", "datei_icon": "mdi:play-circle-outline",
            "aktionen": aktionen,
            "schluessel": f"fritz-ab-{m.get('schluessel')}-{m.get('zeit') or ''}",
        })
    return {
        "key": "ab", "oben": True, "titel": "Nachrichten auf dem Anrufbeantworter", "icon": "mdi:voicemail",
        "text": ("Alle Nachrichten, die gerade auf dem Anrufbeantworter der FRITZ!Box liegen – die neueste zuerst.\n"
                 + ("Der Text in Anführungszeichen ist das Gesprochene, von der Spracherkennung von Home Assistant "
                    "mitgeschrieben – Namen und Zahlen können falsch sein, im Zweifel anhören.\n" if text_an else "")
                 + "„Nachricht anhören“ spielt sie hier ab und markiert sie in der FRITZ!Box als gehört.\n"
                 "„In der FRITZ!Box löschen“ fragt nach und löscht sie dann auch dort; der Rückruf dazu bleibt offen.\n"
                 "„Als gehört markieren“ lässt die Anzeige „neue Nachricht“ an den Telefonen verschwinden."),
        "leer": "Keine Nachrichten auf dem Anrufbeantworter.", "eintraege": eintraege, "verworfen": [],
    }


_ALAW: list[int] = []
_ULAW: list[int] = []


def _tabellen() -> None:
    if _ALAW:
        return
    for b in range(256):
        a = b ^ 0x55
        t = (a & 0x0F) << 4
        seg = (a & 0x70) >> 4
        if seg == 0:
            t += 8
        elif seg == 1:
            t += 0x108
        else:
            t = (t + 0x108) << (seg - 1)
        _ALAW.append(t if a & 0x80 else -t)
        u = ~b & 0xFF
        t = ((u & 0x0F) << 3) + 0x84
        t <<= (u & 0x70) >> 4
        _ULAW.append(0x84 - t if u & 0x80 else t - 0x84)


def _wav(pcm: bytes, rate: int, kanaele: int = 1) -> bytes:
    import struct  # noqa: PLC0415

    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, kanaele, rate, rate * kanaele * 2, kanaele * 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


def wav_fuer_browser(daten: bytes) -> tuple[bytes, str]:
    """Aufnahme so umwandeln, dass jeder Browser sie abspielt: A-law/µ-law (G.711) → 16-Bit-PCM-WAV.
    Gibt (WAV, Beschreibung) zurück. Ohne WAV-Kopf: als A-law mit 8 kHz gelesen."""
    import array  # noqa: PLC0415
    import struct  # noqa: PLC0415

    _tabellen()

    def g711(roh: bytes, tabelle: list[int]) -> bytes:
        return array.array("h", (tabelle[b] for b in roh)).tobytes()

    if daten[:4] == b"RIFF" and daten[8:12] == b"WAVE":
        pos = 12
        fmt = None
        while pos + 8 <= len(daten):
            kennung, groesse = daten[pos:pos + 4], struct.unpack("<I", daten[pos + 4:pos + 8])[0]
            inhalt = daten[pos + 8:pos + 8 + groesse]
            if kennung == b"fmt " and len(inhalt) >= 16:
                fmt = struct.unpack("<HHIIHH", inhalt[:16])
            elif kennung == b"data" and fmt:
                art, kanaele, rate, _, _, bits = fmt
                if art == 6:
                    return _wav(g711(inhalt, _ALAW), rate, kanaele), f"A-law {rate} Hz → PCM"
                if art == 7:
                    return _wav(g711(inhalt, _ULAW), rate, kanaele), f"µ-law {rate} Hz → PCM"
                return daten, f"WAV Format {art}, {bits} Bit, {rate} Hz"
            pos += 8 + groesse + (groesse & 1)
        return daten, "WAV (unbekannt)"
    return _wav(g711(daten, _ALAW), 8000), "ohne Kopf → als A-law 8 kHz gelesen"


def wav_dauer(daten: bytes) -> float | None:
    """Dauer einer WAV-Datei in Sekunden (Größe der Daten / Bytes je Sekunde aus dem Kopf), sonst None."""
    import struct  # noqa: PLC0415

    if daten[:4] != b"RIFF" or daten[8:12] != b"WAVE":
        return None
    pos, je_s = 12, 0
    while pos + 8 <= len(daten):
        kennung, groesse = daten[pos:pos + 4], struct.unpack("<I", daten[pos + 4:pos + 8])[0]
        if kennung == b"fmt " and groesse >= 16:
            je_s = struct.unpack("<I", daten[pos + 16:pos + 20])[0]
        elif kennung == b"data":
            return round(min(groesse, len(daten) - pos - 8) / je_s, 1) if je_s else None
        pos += 8 + groesse + (groesse & 1)
    return None


# ---------------------------------------------------------------- Zuordnung


def _personen(e: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for p in e.get("personen") or [] if p.get("aktiv", True) and p.get("id")]


def person_namen(e: dict[str, Any], ids: list[str]) -> list[str]:
    namen = {p["id"]: p.get("name") or p["id"] for p in e.get("personen") or [] if p.get("id")}
    return [namen.get(i, i) for i in ids]


def _wort_in(wort: str, name: str) -> bool:
    wort = (wort or "").strip()
    if len(wort) < 2:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(wort.casefold())}s?(?!\w)", (name or "").casefold()))


def regel_finden(regeln: list[dict[str, Any]], nummer: Any) -> dict[str, Any] | None:
    for r in regeln or []:
        if gleiche_nummer(r.get("nummer"), nummer):
            return r
    return None


def zuordnen(anruf: dict[str, Any], e: dict[str, Any], regeln: list[dict[str, Any]],
             tb_index: dict[str, list[list[str]]], tb_namen: dict[str, str],
             verlauf: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Wer bekommt die Meldung? → {fuer, quelle, grund, ignorieren}"""
    aktive = _personen(e)
    alle = {p["id"] for p in aktive}
    reihe = [p["id"] for p in aktive]

    def sortiert(ids: set[str]) -> list[str]:
        return [i for i in reihe if i in ids]

    def wer(ids: list[str]) -> str:
        return namen_text(person_namen(e, ids))

    norm = anruf.get("norm") or ""
    r = regel_finden(regeln, norm) if norm else None
    if r:
        if r.get("ignorieren"):
            return {"fuer": [], "quelle": "regel", "grund": "Diese Nummer wird nicht gemeldet.", "ignorieren": True}
        ids = sortiert(set(r.get("personen") or []) & alle)
        if ids:
            return {"fuer": ids, "quelle": "regel", "grund": f"Festgelegt: Anrufe von dieser Nummer bekommt {wer(ids)}."}
    eigene = anruf.get("eigene") or ""
    if eigene:
        for nummer, pids in (e.get("nummern") or {}).items():
            if gleiche_nummer(nummer, eigene):
                ids = sortiert(set(pids or []) & alle)
                if ids and set(ids) != alle:
                    return {"fuer": ids, "quelle": "nummer",
                            "grund": f"Angerufen auf {nummer_anzeige(nummer)} – die Nummer von {wer(ids)}."}
                break
    name = anruf.get("name") or ""
    if name:
        for p in aktive:
            for w in p.get("woerter") or []:
                if _wort_in(w, name):
                    ids = [p["id"]]
                    if set(ids) != alle:
                        return {"fuer": ids, "quelle": "name", "grund": f"Der Name „{name}“ enthält „{w}“."}
    if norm:
        v = verlauf.get(norm) or {}
        zahlen = {pid: int(n) for pid, n in (v.get("personen") or {}).items() if pid in alle and int(n or 0) > 0}
        if zahlen:
            beste = max(zahlen.values())
            ids = sortiert({pid for pid, n in zahlen.items() if n == beste})
            if len(ids) == 1:
                return {"fuer": ids, "quelle": "verlauf",
                        "grund": f"{wer(ids)} hat mit dieser Nummer schon telefoniert ({beste}×)."}
        treffer = im_telefonbuch(tb_index, norm)
        ids_tb: set[str] = set()
        buecher: list[str] = []
        for buch, _name in treffer:
            pids = set((e.get("telefonbuecher") or {}).get(str(buch)) or []) & alle
            ids_tb |= pids or alle  # ein Telefonbuch ohne Person ist gemeinsam
            if pids:
                buecher.append(tb_namen.get(str(buch)) or f"Telefonbuch {buch}")
        if ids_tb and ids_tb != alle:
            ids = sortiert(ids_tb)
            return {"fuer": ids, "quelle": "telefonbuch",
                    "grund": f"Steht nur im Telefonbuch „{namen_text(list(dict.fromkeys(buecher)))}“ ({wer(ids)})."}
    fuer = [p["id"] for p in aktive if p.get("rueckfall", True)] or reihe
    if not fuer:
        return {"fuer": [], "quelle": "rueckfall", "grund": "Noch niemand für Meldungen eingetragen."}
    viele = "beide" if len(fuer) == 2 else ("alle" if len(fuer) > 2 else wer(fuer))
    return {"fuer": fuer, "quelle": "rueckfall", "grund": f"Nicht ableitbar – deshalb an {viele}."}


def verlauf_lernen(verlauf: dict[str, dict[str, Any]], anruf: dict[str, Any], e: dict[str, Any]) -> bool:
    """Gespräch auf einem Gerät, das genau einer Person gehört → diese Nummer gehört eher zu ihr."""
    if anruf.get("art") not in ("angenommen", "ausgehend") or not anruf.get("norm") or anruf.get("dauer_min", 0) <= 0:
        return False
    pids = (e.get("geraete") or {}).get(anruf.get("geraet") or "") or []
    aktive = {p["id"] for p in _personen(e)}
    pids = [p for p in pids if p in aktive]
    if len(pids) != 1:
        return False
    v = verlauf.setdefault(anruf["norm"], {"personen": {}, "zeit": None})
    v["personen"][pids[0]] = int(v["personen"].get(pids[0]) or 0) + 1
    v["zeit"] = anruf.get("zeit")
    if len(verlauf) > MAX_VERLAUF:
        for alt in sorted(verlauf, key=lambda k: verlauf[k].get("zeit") or "")[: len(verlauf) - MAX_VERLAUF]:
            verlauf.pop(alt, None)
    return True


# ---------------------------------------------------------------- Rückrufe


def offene(rueckrufe: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rueckrufe if r.get("status") == "offen"]


def offener_rueckruf(rueckrufe: list[dict[str, Any]], nummer: Any) -> dict[str, Any] | None:
    for r in offene(rueckrufe):
        if gleiche_nummer(r.get("norm"), nummer):
            return r
    return None


def rueckruf_neu(anruf: dict[str, Any], zu: dict[str, Any], jetzt: datetime) -> dict[str, Any]:
    return {
        "id": neue_id(),
        "nummer": anruf.get("gegen") or "",
        "norm": anruf.get("norm") or "",
        "name": anruf.get("name") or "",
        "art": anruf.get("art"),
        "nachricht": bool(anruf.get("nachricht")),
        "erste": anruf.get("zeit"),
        "letzte": anruf.get("zeit"),
        "anzahl": 1,
        "anrufe": [anruf.get("schluessel")],
        "eigene": anruf.get("eigene") or "",
        "fuer": list(zu.get("fuer") or []),
        "quelle": zu.get("quelle"),
        "grund": zu.get("grund") or "",
        "status": "offen",
        "angelegt": iso(jetzt),
        "erledigt": None,
        "erledigt_durch": "",
        "erledigt_text": "",
        "notiz": "",
        "versuche": [],
        "gemeldet": None,  # Zeitpunkt der letzten vollen Meldung
        "melden_ab": None,  # wartet auf das Ende der Ruhezeit
        "erinnert": 0,
        "spaeter_bis": None,
        "kanaele": {},  # Person → {kanal: ok | Fehlertext}
    }


def schliessen(r: dict[str, Any], status: str, jetzt: datetime, durch: str = "", grund: str = "",
               von: str = "", auftrag: str = "") -> None:
    """von/auftrag (ab 1.7.0): „claude“ und die Kennung der Rückfrage, wenn Claude den Rückruf abgehakt hat – nur dann
    darf „Rückgängig“ im peBs Assistenten ihn wieder öffnen."""
    r["status"] = status
    r["erledigt"] = iso(jetzt)
    r["erledigt_durch"] = durch
    r["erledigt_text"] = grund
    r["erledigt_von"] = von
    r["erledigt_auftrag"] = auftrag
    r["melden_ab"] = None
    r["spaeter_bis"] = None


def wieder_oeffnen(r: dict[str, Any]) -> None:
    r["status"] = "offen"
    r["erledigt"] = None
    r["erledigt_durch"] = ""
    r["erledigt_text"] = ""
    r["erledigt_von"] = ""
    r["erledigt_auftrag"] = ""


def verarbeiten(daten: dict[str, Any], neue: list[dict[str, Any]], jetzt: datetime,
                tb_index: dict[str, list[list[str]]], tb_namen: dict[str, str]) -> list[dict[str, Any]]:
    """Neue Anrufe (älteste zuerst) übernehmen. Gibt Aufträge an den Kern zurück:
    melden (volle Meldung), still (nur App-Meldung aktualisieren), info (einmalige Meldung ohne Rückruf),
    weg (Meldungen eines erledigten Rückrufs entfernen)."""
    e = daten["einstellungen"]
    melden = e.get("melden") or {}
    rueckrufe = daten["rueckrufe"]
    auftraege: list[dict[str, Any]] = []
    for a in sorted(neue, key=lambda x: (x.get("zeit") or "", x.get("id") or 0)):
        verlauf_lernen(daten["verlauf"], a, e)
        norm = a.get("norm") or ""
        art = a.get("art")
        a_zeit = zeit(a.get("zeit")) or jetzt
        # Rückruf erledigt? (ausgehend mit Gespräch, oder die Nummer hat wieder angerufen und jemand ging ran)
        if norm and art in ("ausgehend", "angenommen"):
            for r in offene(rueckrufe):
                if not gleiche_nummer(r.get("norm"), norm) or (zeit(r.get("letzte")) or jetzt) > a_zeit:
                    continue
                if art == "ausgehend" and a.get("dauer_min", 0) <= 0:
                    r["versuche"] = (r.get("versuche") or [])[-9:] + [{"zeit": a.get("zeit"), "geraet": a.get("geraet")}]
                    continue
                if not e.get("auto_erledigt", True):
                    continue
                wie = (f"zurückgerufen am {kurz_zeit(a_zeit, jetzt)}" if art == "ausgehend"
                       else f"hat am {kurz_zeit(a_zeit, jetzt)} wieder angerufen und jemand ging ran")
                if a.get("geraet"):
                    wie += f" ({a['geraet']})"
                schliessen(r, "erledigt", jetzt, "automatisch", wie)
                auftraege.append({"tun": "weg", "rid": r["id"]})
        if art in MELDE_ARTEN and melden.get(art, art != "abgewiesen"):
            if not norm:
                if melden.get("anonym", True):
                    zu = zuordnen(a, e, daten["regeln"], tb_index, tb_namen, daten["verlauf"])
                    auftraege.append({"tun": "info", "anruf": a, "fuer": zu["fuer"], "anlass": "anonym"})
                continue
            zu = zuordnen(a, e, daten["regeln"], tb_index, tb_namen, daten["verlauf"])
            if zu.get("ignorieren"):
                continue
            r = offener_rueckruf(rueckrufe, norm)
            if r is not None:
                if a.get("schluessel") in (r.get("anrufe") or []):
                    continue
                vorher = zeit(r.get("gemeldet")) or zeit(r.get("letzte"))
                r["anzahl"] = int(r.get("anzahl") or 1) + 1
                r["anrufe"] = (r.get("anrufe") or [])[-19:] + [a.get("schluessel")]
                if (a.get("zeit") or "") >= (r.get("letzte") or ""):
                    r["letzte"] = a.get("zeit")
                if art == "ab" or a.get("nachricht"):
                    r["art"] = "ab" if art == "ab" else r.get("art")
                    r["nachricht"] = r.get("nachricht") or bool(a.get("nachricht"))
                if a.get("name") and not r.get("name"):
                    r["name"] = a["name"]
                r["spaeter_bis"] = None
                wiederholt = vorher is not None and a_zeit - vorher < timedelta(minutes=WIEDERHOLT_MIN)
                auftraege.append({"tun": "still" if wiederholt else "melden", "rid": r["id"], "anlass": "wieder"})
                continue
            r = rueckruf_neu(a, zu, jetzt)
            rueckrufe.insert(0, r)
            auftraege.append({"tun": "melden", "rid": r["id"], "anlass": "neu"})
        elif art == "angenommen" and melden.get("angenommen") and norm:
            zu = zuordnen(a, e, daten["regeln"], tb_index, tb_namen, daten["verlauf"])
            if not zu.get("ignorieren"):
                auftraege.append({"tun": "info", "anruf": a, "fuer": zu["fuer"], "anlass": "angenommen"})
    return auftraege


def erster_import(daten: dict[str, Any], anrufe: list[dict[str, Any]], jetzt: datetime,
                  tb_index: dict[str, list[list[str]]], tb_namen: dict[str, str]) -> int:
    """Beim ersten Abruf: verpasste Anrufe der letzten Stunden still als offene Rückrufe übernehmen
    (ohne Meldung) – außer, es wurde schon zurückgerufen."""
    stunden = int(daten["einstellungen"].get("erster_import_h") or 0)
    if stunden <= 0:
        return 0
    grenze = jetzt - timedelta(hours=stunden)
    juenger = [a for a in anrufe if (zeit(a.get("zeit")) or jetzt) >= grenze]
    vorher = len(offene(daten["rueckrufe"]))
    auftraege = verarbeiten(daten, juenger, jetzt, tb_index, tb_namen)
    neu = {x["rid"] for x in auftraege if x["tun"] == "melden"}
    for r in daten["rueckrufe"]:
        if r["id"] in neu:
            r["gemeldet"] = iso(jetzt)
            r["still_uebernommen"] = True
    return len(offene(daten["rueckrufe"])) - vorher


def aufraeumen(daten: dict[str, Any], jetzt: datetime) -> list[str]:
    """Abgelaufene Rückrufe schließen, alte erledigte und alte Anrufe löschen. Gibt geschlossene IDs zurück."""
    e = daten["einstellungen"]
    tage = int(e.get("ablauf_tage") or 0)
    zu: list[str] = []
    for r in offene(daten["rueckrufe"]):
        letzte = zeit(r.get("letzte")) or jetzt
        if tage > 0 and jetzt - letzte > timedelta(days=tage):
            schliessen(r, "abgelaufen", jetzt, "automatisch", f"nach {tage} Tagen ohne Rückruf")
            zu.append(r["id"])
    grenze = jetzt - timedelta(days=30)
    daten["rueckrufe"] = [r for r in daten["rueckrufe"]
                          if r.get("status") == "offen" or (zeit(r.get("erledigt")) or jetzt) >= grenze][:300]
    grenze_anruf = iso(jetzt - timedelta(days=30)) or ""
    daten["anrufe"] = [a for a in daten["anrufe"] if (a.get("zeit") or "") >= grenze_anruf][:600]
    return zu


# ---------------------------------------------------------------- Ruhezeit und Erinnerungen


def _uhr(wert: Any, standard: str) -> time:
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(wert or standard))
    if not m:
        m = re.match(r"^(\d{1,2}):(\d{2})$", standard)
    h, mi = int(m.group(1)), int(m.group(2))
    return time(min(h, 23), min(mi, 59))


def ruhe_ende(jetzt: datetime, e: dict[str, Any]) -> datetime | None:
    """In der Ruhezeit: wann sie endet (lokale Zeit), sonst None."""
    if not e.get("ruhe_an"):
        return None
    von, bis = _uhr(e.get("ruhe_von"), "22:00"), _uhr(e.get("ruhe_bis"), "07:00")
    if von == bis:
        return None
    t = jetzt.timetz().replace(tzinfo=None)
    if von < bis:
        drin = von <= t < bis
        ende_tag = jetzt.date()
    else:
        drin = t >= von or t < bis
        ende_tag = jetzt.date() + timedelta(days=1) if t >= von else jetzt.date()
    if not drin:
        return None
    return datetime.combine(ende_tag, bis, tzinfo=jetzt.tzinfo)


def faellig(daten: dict[str, Any], jetzt: datetime) -> list[dict[str, Any]]:
    """Was jetzt zu melden ist: nach der Ruhezeit nachgeholte Meldungen, „später erinnern“, Erinnerungen."""
    e = daten["einstellungen"]
    if ruhe_ende(jetzt, e):
        return []
    aus: list[dict[str, Any]] = []
    nach = int(e.get("erinnern_nach_min") or 0)
    hoechstens = int(e.get("erinnern_max") or 0)
    for r in offene(daten["rueckrufe"]):
        ab = zeit(r.get("melden_ab"))
        if ab and jetzt >= ab:
            aus.append({"tun": "melden", "rid": r["id"], "anlass": "nachgeholt"})
            continue
        if ab:
            continue
        spaeter = zeit(r.get("spaeter_bis"))
        if spaeter:
            if jetzt >= spaeter:
                aus.append({"tun": "erinnern", "rid": r["id"], "anlass": "spaeter"})
            continue
        if nach > 0 and int(r.get("erinnert") or 0) < hoechstens and not r.get("still_uebernommen"):
            seit = zeit(r.get("gemeldet"))
            if seit and jetzt - seit >= timedelta(minutes=nach):
                aus.append({"tun": "erinnern", "rid": r["id"], "anlass": "erinnerung"})
    return aus


# ---------------------------------------------------------------- Texte


def kurz_zeit(wert: datetime | None, jetzt: datetime) -> str:
    if wert is None:
        return ""
    w = wert.astimezone(jetzt.tzinfo) if jetzt.tzinfo else wert
    uhr = w.strftime("%H:%M")
    tag = w.date()
    if tag == jetzt.date():
        return f"heute {uhr}"
    if tag == jetzt.date() - timedelta(days=1):
        return f"gestern {uhr}"
    return f"{TAGE[w.weekday()]} {w.strftime('%d.%m.')} {uhr}"


def wer_text(r: dict[str, Any]) -> str:
    """„Name (Nummer)“, nur die Nummer oder „Unbekannt“."""
    nummer = nummer_anzeige(r.get("norm") or r.get("nummer"))
    name = r.get("name") or ""
    if name and nummer:
        return f"{name} ({nummer})"
    return name or nummer or "Unbekannt (Nummer unterdrückt)"


def titel_text(r: dict[str, Any], anlass: str) -> str:
    if anlass in ("erinnerung", "spaeter"):
        return "⏰ Rückruf noch offen"
    n = int(r.get("anzahl") or 1)
    if r.get("art") == "ab":
        return "📼 Nachricht auf dem Anrufbeantworter" if r.get("nachricht") else "📞 Anruf beim Anrufbeantworter"
    if r.get("art") == "abgewiesen":
        return "🚫 Abgewiesener Anruf"
    return f"📞 {n} verpasste Anrufe" if n > 1 else "📞 Verpasster Anruf"


def meldung(r: dict[str, Any], e: dict[str, Any], anlass: str, jetzt: datetime) -> dict[str, str]:
    """Texte für App, WhatsApp und E-Mail."""
    wer = wer_text(r)
    wann = kurz_zeit(zeit(r.get("letzte")), jetzt)
    fuer = namen_text(person_namen(e, r.get("fuer") or []))
    titel = titel_text(r, anlass)
    zeile2 = [f"{wann} Uhr" if wann else ""]
    if r.get("eigene"):
        zeile2.append(f"auf {nummer_anzeige(r['eigene'])}")
    if fuer:
        zeile2.append(f"für {fuer}")
    n = int(r.get("anzahl") or 1)
    app = f"{wer}\n{' · '.join(x for x in zeile2 if x)}"
    if anlass in ("erinnerung", "spaeter"):
        app += f"\nangerufen {kurz_zeit(zeit(r.get('erste')), jetzt)} Uhr" + (f" ({n}×)" if n > 1 else "")
    was = {"ab": "hat auf den Anrufbeantworter gesprochen" if r.get("nachricht") else "landete beim Anrufbeantworter",
           "abgewiesen": "wurde abgewiesen"}.get(r.get("art") or "", "hat angerufen")
    kurz = (f"{titel.split(' ', 1)[0]} {wer} {was} – {wann} Uhr"
            + (f" ({n} Anrufe)" if n > 1 else "") + ". Bitte zurückrufen"
            + (f" – für {fuer}" if fuer else "") + ".")
    if anlass in ("erinnerung", "spaeter"):
        kurz = f"⏰ Erinnerung: Rückruf an {wer} ist noch offen (angerufen {kurz_zeit(zeit(r.get('erste')), jetzt)} Uhr)."
    zeilen = [titel.split(" ", 1)[1] if " " in titel else titel, "", f"Wer: {wer}", f"Wann: {wann} Uhr"]
    if n > 1:
        zeilen.append(f"Anrufe: {n} (zuerst {kurz_zeit(zeit(r.get('erste')), jetzt)} Uhr)")
    if r.get("eigene"):
        zeilen.append(f"Angerufen auf: {nummer_anzeige(r['eigene'])}")
    if fuer:
        zeilen.append(f"Für: {fuer}")
    if r.get("grund"):
        zeilen.append(f"Warum: {r['grund']}")
    zeilen += ["", "Abhaken in Home Assistant (peBs FRITZ!Box-Infos) – oder einfach zurückrufen, dann erledigt es sich "
                   "von selbst, wenn über die FRITZ!Box telefoniert wird."]
    return {"titel": titel, "app": app, "kurz": kurz, "betreff": f"{titel} – {wer}", "mail": "\n".join(zeilen)}


def info_meldung(a: dict[str, Any], anlass: str, jetzt: datetime) -> dict[str, str]:
    wann = kurz_zeit(zeit(a.get("zeit")), jetzt)
    if anlass == "anonym":
        titel = "📞 Anruf mit unterdrückter Nummer"
        app = f"Unbekannt · {wann} Uhr" + (f" · auf {nummer_anzeige(a['eigene'])}" if a.get("eigene") else "")
        kurz = f"📞 Anruf mit unterdrückter Nummer – {wann} Uhr (kein Rückruf möglich)."
    else:
        titel = "☎️ Angenommener Anruf"
        wer = wer_text({"name": a.get("name"), "norm": a.get("norm")})
        app = f"{wer} · {wann} Uhr" + (f" · {a['geraet']}" if a.get("geraet") else "")
        kurz = f"☎️ {wer} hat angerufen – {wann} Uhr" + (f", angenommen an {a['geraet']}" if a.get("geraet") else "") + "."
    return {"titel": titel, "app": app, "kurz": kurz, "betreff": titel, "mail": f"{titel}\n\n{app}"}


# ---------------------------------------------------------------- Einstellungen


def _uhrzeit_ok(wert: Any) -> bool:
    return bool(re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", str(wert or "")))


def _zahl(wert: Any, unten: int, oben: int, name: str, fehler: list[str]) -> int | None:
    try:
        z = int(float(wert))
    except (TypeError, ValueError):
        fehler.append(f"{name}: bitte eine Zahl.")
        return None
    if not unten <= z <= oben:
        fehler.append(f"{name}: {unten} bis {oben}.")
        return None
    return z


def _person_pruefen(p: Any, fehler: list[str]) -> dict[str, Any] | None:
    if not isinstance(p, dict):
        return None
    name = text(p.get("name"), 40)
    pid = slug(p.get("id") or name)
    if not pid:
        fehler.append("Person ohne Namen.")
        return None
    apps = [str(a).strip() for a in (p.get("app") or []) if re.fullmatch(r"[a-z0-9_]+", str(a).strip())]
    wa_roh = str(p.get("whatsapp") or "").strip()
    wa = whatsapp_nummer(wa_roh)
    if wa_roh and not wa:
        fehler.append(f"{name}: WhatsApp-Nummer mit Ländervorwahl, z. B. 49170…")
    mail = str(p.get("mail") or "").strip()
    if mail and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", mail):
        fehler.append(f"{name}: E-Mail-Adresse prüfen.")
        mail = ""
    person = str(p.get("person") or "").strip()
    if person and not re.fullmatch(r"person\.[a-z0-9_]+", person):
        person = ""
    woerter = [text(w, 30) for w in (p.get("woerter") or []) if text(w, 30)][:6]
    return {
        "id": pid, "name": name or pid, "person": person, "aktiv": ja(p.get("aktiv", True)),
        "app": list(dict.fromkeys(apps))[:6],
        "whatsapp": wa, "whatsapp_an": ja(p.get("whatsapp_an")) and bool(wa),
        "mail": mail, "mail_an": ja(p.get("mail_an")) and bool(mail),
        "assistent": ja(p.get("assistent", True)), "rueckfall": ja(p.get("rueckfall", True)),
        "woerter": woerter,
    }


def einstellungen_pruefen(neu: dict[str, Any], alt: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Nur übergebene Schlüssel ändern sich. Gibt (Einstellungen, Fehler) zurück – bei Fehlern bleibt alles alt."""
    fehler: list[str] = []
    e = {**STANDARD, **alt}
    e["melden"] = {**STANDARD["melden"], **(alt.get("melden") or {})}
    if "personen" in neu:
        liste = []
        for p in (neu.get("personen") or [])[:MAX_PERSONEN]:
            x = _person_pruefen(p, fehler)
            if x and not any(y["id"] == x["id"] for y in liste):
                liste.append(x)
        e["personen"] = liste
    ids = {p["id"] for p in e["personen"]}
    for schluessel in ("nummern", "telefonbuecher", "geraete"):
        if schluessel in neu:
            roh = neu.get(schluessel) or {}
            if not isinstance(roh, dict):
                fehler.append(f"{schluessel}: falsches Format.")
                continue
            sauber = {}
            for k, v in roh.items():
                k2 = nummer_norm(k) if schluessel == "nummern" else text(k, 60)
                pids = [x for x in (v if isinstance(v, list) else [v]) if x in ids]
                if k2 and pids:
                    sauber[k2] = list(dict.fromkeys(pids))
            e[schluessel] = sauber
    if "melden" in neu and isinstance(neu.get("melden"), dict):
        for k in STANDARD["melden"]:
            if k in neu["melden"]:
                e["melden"][k] = ja(neu["melden"][k])
    for k, unten, oben, name in (("abfrage_s", 20, 3600, "Abfrage alle … Sekunden"),
                                 ("erinnern_nach_min", 0, 2880, "Erinnern nach … Minuten"),
                                 ("erinnern_max", 0, 5, "Höchstens … Erinnerungen"),
                                 ("ablauf_tage", 0, 60, "Offen lassen … Tage"),
                                 ("erster_import_h", 0, 168, "Beim ersten Abruf … Stunden übernehmen")):
        if k in neu:
            z = _zahl(neu[k], unten, oben, name, fehler)
            if z is not None:
                e[k] = z
    for k in ("ruhe_von", "ruhe_bis"):
        if k in neu:
            if _uhrzeit_ok(neu[k]):
                h, m = str(neu[k]).split(":")
                e[k] = f"{int(h):02d}:{m}"
            else:
                fehler.append(f"{'Ruhezeit von' if k == 'ruhe_von' else 'Ruhezeit bis'}: Uhrzeit wie 22:00.")
    for k in ("monitor", "ruhe_an", "auto_erledigt", "assistent", "ab_text"):
        if k in neu:
            e[k] = ja(neu[k])
    if "mail_konto" in neu:
        w = str(neu.get("mail_konto") or "").strip()
        e["mail_konto"] = w if (not w or re.fullmatch(r"imap:[A-Za-z0-9_]+", w)) else e["mail_konto"]
    if "link" in neu:
        w = str(neu.get("link") or "").strip()
        if w and not w.startswith("/"):
            fehler.append("Seite der Karte: ein Pfad wie /lovelace/anrufe.")
        else:
            e["link"] = w[:120]
    if "fritz_eintrag" in neu:
        e["fritz_eintrag"] = text(neu.get("fritz_eintrag"), 40)
    if fehler:
        return {**STANDARD, **alt}, fehler
    return e, []


def regel_setzen(regeln: list[dict[str, Any]], nummer: Any, personen: list[str] | None, ignorieren: bool,
                 name: str, jetzt: datetime) -> list[dict[str, Any]]:
    """Regel für eine Nummer anlegen, ändern oder (ohne Personen und ohne ignorieren) löschen."""
    norm = nummer_norm(nummer)
    rest = [r for r in regeln if not gleiche_nummer(r.get("nummer"), norm)]
    if not norm or (not personen and not ignorieren):
        return rest
    rest.insert(0, {"nummer": norm, "name": text(name, 80), "personen": list(dict.fromkeys(personen or [])),
                    "ignorieren": bool(ignorieren), "zeit": iso(jetzt)})
    return rest[:MAX_REGELN]


# ---------------------------------------------------------------- peBs Assistent


def assistent_gruppe(daten: dict[str, Any], jetzt: datetime, mit_verworfen: bool) -> dict[str, Any]:
    """Gruppe „Rückrufe“ für „Zu entscheiden“ im peBs Assistent."""
    e = daten["einstellungen"]
    aktive = _personen(e)
    im_assistent = {p["id"] for p in aktive if p.get("assistent", True)}

    def zeigen(r: dict[str, Any]) -> bool:
        return not r.get("fuer") or bool(set(r.get("fuer") or []) & im_assistent)

    def eintrag(r: dict[str, Any], verworfen: bool = False) -> dict[str, Any]:
        n = int(r.get("anzahl") or 1)
        fuer = namen_text(person_namen(e, r.get("fuer") or []))
        unter = [ARTEN.get(r.get("art") or "", "Anruf"), f"{kurz_zeit(zeit(r.get('letzte')), jetzt)} Uhr"]
        if n > 1:
            unter.append(f"{n} Anrufe")
        if r.get("nachricht"):
            unter.append("Nachricht auf dem AB")
        if fuer:
            unter.append(f"für {fuer}")
        hinweis = r.get("grund") or ""
        if r.get("versuche"):
            hinweis += f" {len(r['versuche'])} Rückrufversuch(e) ohne Gespräch."
        if r.get("notiz"):
            hinweis += f" Notiz: {r['notiz']}"
        if verworfen:
            hinweis = f"{STATUS_TEXT.get(r.get('status') or '', '')}: {r.get('erledigt_text') or r.get('erledigt_durch') or ''}".strip(": ")
            aktionen = [{"key": "wiederherstellen", "name": "Wieder offen", "icon": "mdi:restore"}]
        else:
            aktionen = [{"key": "erledigt", "name": "Erledigt", "icon": "mdi:phone-check", "haupt": True}]
            if len(aktive) > 1:
                for p in aktive:
                    if r.get("fuer") != [p["id"]]:
                        aktionen.append({"key": f"person:{p['id']}", "name": f"Übernimmt {p['name']}",
                                         "icon": "mdi:account-arrow-right"})
            aktionen += [
                {"key": "spaeter", "name": "In 2 Std. erinnern", "icon": "mdi:alarm-snooze"},
                {"key": "ignorieren", "name": "Kein Rückruf nötig", "icon": "mdi:close-circle-outline"},
                {"key": "sperren", "name": "Nummer nie mehr melden", "icon": "mdi:phone-cancel",
                 "frage": f"{wer_text(r)} künftig nie mehr melden? (In den Einstellungen wieder zu löschen)"},
            ]
            if not sperrbar(r.get("norm"), daten.get("eigene_nummern") or []) and not sperre_finden(
                    daten.get("sperrliste") or [], r.get("norm")):
                aktionen.append({
                    "key": "box_sperren", "name": "In der FRITZ!Box sperren", "icon": "mdi:phone-lock",
                    "frage": f"{wer_text(r)} auf die Sperrliste der FRITZ!Box setzen? Dann klingelt es bei dieser "
                             "Nummer nicht mehr. (In der Karte unter „Sperrliste“ wieder aufzuheben)"})
        return {
            "id": r["id"],
            "datum": (r.get("letzte") or "")[:10],
            "titel": f"Rückruf: {wer_text(r)}",
            "unter": " · ".join(unter),
            "hinweis": hinweis.strip(),
            "aktionen": aktionen,
            # ab 1.5.0 (peBs-Verbund): Schlüssel aus „Weitergeben“ des letzten Anrufs – der peBs Assistent (ab 1.73.3)
            # zeigt darunter Aufgaben und Claude-Fragen, die daraus entstanden sind
            **({"schluessel": anruf_schluessel(r["anrufe"][-1])} if (r.get("anrufe") or [None])[-1] else {}),
        }

    liste = [eintrag(r) for r in sorted(offene(daten["rueckrufe"]), key=lambda x: x.get("letzte") or "", reverse=True)
             if zeigen(r)]
    gruppe: dict[str, Any] = {
        "key": "rueckrufe",
        "titel": "Rückrufe (FRITZ!Box)",
        "kurz": "Rückrufe",
        "icon": "mdi:phone-missed",
        "text": ("Verpasste Anrufe und Anrufe beim Anrufbeantworter, die noch nicht zurückgerufen sind. Wer über die "
                 "FRITZ!Box zurückruft (oder wieder angerufen wird und rangeht), muss nichts abhaken – das erledigt "
                 "sich von selbst."),
        "leer": "Kein Rückruf offen.",
        "eintraege": liste,
    }
    if mit_verworfen:
        grenze = iso(jetzt - timedelta(days=7)) or ""
        gruppe["verworfen"] = [eintrag(r, True) for r in daten["rueckrufe"]
                               if r.get("status") != "offen" and (r.get("erledigt") or "") >= grenze and zeigen(r)][:30]
    return gruppe


STATUS_TEXT = {"offen": "offen", "erledigt": "erledigt", "ignoriert": "kein Rückruf nötig", "abgelaufen": "abgelaufen"}


# ------------------------------------------------------------ peBs-Verbund (ab 1.5.0)
# Zentrale im peBs Assistenten (ab 1.69.0, Beschreibung dort in docs/verbund.md). Aus einem Anruf entstehen über
# „Weitergeben“ (Als Aufgabe „Zurückrufen: …“, Claude fragen) Aufgaben und Fragen – wird der Rückruf erledigt (auch von
# selbst) oder ist keiner nötig, meldet die Integration das der Zentrale mit dem Schlüssel des Anrufs; die schließt dann
# die Aufgabe in peBs Familienaufgaben und legt Claude-Fragen ab.

VERBUND_QUELLE = "peBs FRITZ!Box-Infos"  # = HERKUNFT in der Karte (Quelle in „Weitergeben“)
VERBUND_STATUS = {"erledigt": "erledigt", "ignoriert": "ignoriert", "offen": "offen"}
VERBUND_ANRUFE = 3  # so viele der letzten Anrufe eines Rückrufs


def wg_schluessel(quelle: str, eintrag_id: str) -> str:
    """Schlüssel eines Eintrags wie PebsWeitergeben.schluessel in der Karte (FNV-1a über UTF-16, Basis 36)."""
    h = 0x811C9DC5
    roh = f"{quelle}|{eintrag_id}".encode("utf-16-le")
    for i in range(0, len(roh), 2):
        h ^= roh[i] | (roh[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    ziffern = "0123456789abcdefghijklmnopqrstuvwxyz"
    aus = ""
    while True:
        h, r = divmod(h, 36)
        aus = ziffern[r] + aus
        if not h:
            return f"w{aus}"


def anruf_schluessel(anruf_key: str) -> str:
    """Schlüssel aus „Weitergeben“ eines Anrufs in der Anrufliste (id „fritz-anruf-<Schlüssel des Anrufs>“)."""
    return wg_schluessel(VERBUND_QUELLE, f"fritz-anruf-{anruf_key}")


def verbund_stand(rueckrufe: list[dict[str, Any]]) -> dict[str, str]:
    return {str(r.get("id")): str(r.get("status") or "") for r in rueckrufe if r.get("id")}


def verbund_meldungen(vorher: dict[str, str], rueckrufe: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Was der Zentrale zu melden ist: je Rückruf, dessen Stand sich geändert hat (erledigt, kein Rückruf nötig, wieder
    offen – nicht „abgelaufen“), je einer der letzten Anrufe eine Meldung mit dessen Schlüssel."""
    aus: list[dict[str, Any]] = []
    for r in rueckrufe:
        rid, stand = str(r.get("id") or ""), str(r.get("status") or "")
        alt = vorher.get(rid)
        if not rid or alt is None or alt == stand or stand not in VERBUND_STATUS:
            continue
        if stand == "offen" and alt not in ("erledigt", "ignoriert"):
            continue
        for key in [k for k in (r.get("anrufe") or []) if k][-VERBUND_ANRUFE:]:
            aus.append({"id": f"anruf:{key}", "status": VERBUND_STATUS[stand], "titel": f"Rückruf: {wer_text(r)}",
                        "schluessel": anruf_schluessel(key)})
    return aus
