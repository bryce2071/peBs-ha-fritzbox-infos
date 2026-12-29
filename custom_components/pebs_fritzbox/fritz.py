"""Zugriff auf die FRITZ!Box.

- ``FritzZugang`` (blockierend, im Executor aufrufen): TR-064 über fritzconnection – Anrufliste, eigene Nummern,
  Telefonbücher, Wählhilfe. Eine Verbindung wird einmal aufgebaut und wiederverwendet (der Aufbau liest die ganze
  Schnittstellenbeschreibung der Box und dauert einige Sekunden).
- ``Anrufmonitor`` (asyncio): liest den Anrufmonitor der Box (Port 1012; einschalten mit #96*5* am Telefon) und meldet
  jede Zeile – so kommen Meldungen Sekunden nach dem Auflegen statt erst beim nächsten Abruf.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging
import threading
from typing import Any

from . import logik

_LOGGER = logging.getLogger(__name__)

ONTEL = "X_AVM-DE_OnTel1"
VOIP = "X_VoIP1"
TAM = "X_AVM-DE_TAM1"
GERAET = "DeviceConfig1"


class FritzFehler(Exception):
    """FRITZ!Box nicht erreichbar, Anmeldung falsch oder Funktion fehlt."""


def _fehlertext(err: BaseException) -> str:
    name = type(err).__name__
    t = str(err) or name
    if "401" in t or "Unauthorized" in t or "SecurityError" in name:
        return "Anmeldung an der FRITZ!Box abgelehnt (Benutzer/Kennwort der FRITZ!Box-Tools-Integration prüfen)."
    if "ServiceError" in name or "ActionError" in name:
        return f"Die FRITZ!Box kennt diese Funktion nicht ({t[:120]}) – ist das ein Repeater statt der Box mit Telefonie?"
    if any(x in name for x in ("ConnectionError", "Timeout", "OSError", "ConnectTimeout", "ReadTimeout")):
        return f"FRITZ!Box nicht erreichbar ({t[:120]})."
    return f"{name}: {t[:160]}"


class FritzZugang:
    """TR-064 über fritzconnection (blockierend)."""

    def __init__(self, host: str, port: int | None, benutzer: str, kennwort: str, ssl: bool = False,
                 timeout: float = 20) -> None:
        self.host = host
        self.port = port
        self.benutzer = benutzer
        self.kennwort = kennwort
        self.ssl = ssl
        self.timeout = timeout
        self._fc: Any = None
        self._sperre = threading.Lock()
        self._listen_url = ""

    def gleich(self, host: str, port: int | None, benutzer: str, kennwort: str, ssl: bool) -> bool:
        return (host, port, benutzer, kennwort, ssl) == (self.host, self.port, self.benutzer, self.kennwort, self.ssl)

    def _verbindung(self) -> Any:
        if self._fc is None:
            from fritzconnection import FritzConnection  # noqa: PLC0415 – erst bei Bedarf laden

            self._fc = FritzConnection(address=self.host, port=self.port, user=self.benutzer,
                                       password=self.kennwort, timeout=self.timeout, use_tls=self.ssl)
        return self._fc

    def _aktion(self, dienst: str, aktion: str, argumente: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._sperre:
            try:
                fc = self._verbindung()
                return fc.call_action(dienst, aktion, arguments=argumente or None) or {}
            except Exception as err:  # noqa: BLE001 – Fehler der Box oder des Netzes einheitlich melden
                self._fc = None  # nächster Versuch baut neu auf
                raise FritzFehler(_fehlertext(err)) from err

    def _holen(self, url: str) -> str:
        with self._sperre:
            try:
                fc = self._verbindung()
                try:
                    from fritzconnection.core.utils import get_content_from  # noqa: PLC0415

                    return str(get_content_from(url, timeout=self.timeout, session=fc.session))
                except ImportError:
                    antwort = fc.session.get(url, timeout=self.timeout, verify=False)
                    antwort.raise_for_status()
                    return antwort.text
            except Exception as err:  # noqa: BLE001
                self._fc = None
                raise FritzFehler(_fehlertext(err)) from err

    def info(self) -> dict[str, str]:
        with self._sperre:
            try:
                fc = self._verbindung()
                return {"modell": str(getattr(fc, "modelname", "") or ""),
                        "firmware": str(getattr(fc, "system_version", "") or "")}
            except Exception as err:  # noqa: BLE001
                self._fc = None
                raise FritzFehler(_fehlertext(err)) from err

    def anrufliste(self, anzahl: int = 60) -> str:
        url = self._aktion(ONTEL, "GetCallList").get("NewCallListURL")
        if not url:
            raise FritzFehler("Die FRITZ!Box liefert keine Anrufliste.")
        return self._holen(f"{url}&max={int(anzahl)}")

    def eigene_nummern(self) -> str:
        return str(self._aktion(VOIP, "X_AVM-DE_GetNumbers").get("NewNumberList") or "")

    def telefonbuecher(self) -> list[dict[str, Any]]:
        liste = str(self._aktion(ONTEL, "GetPhonebookList").get("NewPhonebookList") or "")
        aus = []
        for teil in liste.split(","):
            teil = teil.strip()
            if not teil.isdigit():
                continue
            info = self._aktion(ONTEL, "GetPhonebook", {"NewPhonebookID": int(teil)})
            url = info.get("NewPhonebookURL")
            xml = self._holen(url) if url else ""
            aus.append({"id": teil, "name": str(info.get("NewPhonebookName") or f"Telefonbuch {teil}"),
                        "kontakte": logik.telefonbuch_lesen(xml)})
        return aus

    def waehlen(self, nummer: str) -> None:
        self._aktion(VOIP, "X_AVM-DE_DialNumber", {"NewX_AVM-DE_PhoneNumber": nummer})

    # ---------------------------------------------------------------- Rufsperren (ab 1.9.0)

    def sperrliste(self) -> str:
        """Rufsperren für ankommende Anrufe (XML wie ein Telefonbuch)."""
        url = self._aktion(ONTEL, "GetCallBarringList").get("NewPhonebookURL")
        if not url:
            raise FritzFehler("Die FRITZ!Box liefert keine Sperrliste.")
        return self._holen(str(url))

    def sperre_setzen(self, eintrag_xml: str) -> None:
        self._aktion(ONTEL, "SetCallBarringEntry", {"NewPhonebookEntryData": eintrag_xml})

    def sperre_loeschen(self, uid: int) -> None:
        self._aktion(ONTEL, "DeleteCallBarringEntryUID", {"NewPhonebookEntryUniqueID": int(uid)})

    # ---------------------------------------------------------------- Anrufbeantworter

    def ab_liste(self) -> str:
        return str(self._aktion(TAM, "GetList").get("NewTAMList") or "")

    def ab_nachrichten(self, tam: int) -> str:
        url = self._aktion(TAM, "GetMessageList", {"NewIndex": int(tam)}).get("NewURL")
        if not url:
            raise FritzFehler("Die FRITZ!Box liefert keine Nachrichtenliste.")
        self._listen_url = str(url)
        return self._holen(str(url))

    def _sid(self) -> str:
        try:
            sid = str(self._aktion(GERAET, "X_AVM-DE_CreateUrlSID").get("NewX_AVM-DE_UrlSID") or "")
        except FritzFehler:
            sid = ""
        if not sid and getattr(self, "_listen_url", ""):
            from urllib.parse import parse_qs, urlparse  # noqa: PLC0415

            wert = (parse_qs(urlparse(self._listen_url).query).get("sid") or [""])[0]
            sid = f"sid={wert}" if wert else ""
        if not sid:
            raise FritzFehler("Keine Sitzung für das Herunterladen der Aufnahme.")
        return sid if sid.startswith("sid=") else f"sid={sid}"

    def ab_datei(self, pfad: str) -> bytes:
        """Aufnahme einer Nachricht laden (Pfad aus der Nachrichtenliste)."""
        if not pfad.startswith("/download.lua"):
            raise FritzFehler("Unbekannter Pfad der Aufnahme.")
        sid = self._sid()
        art = "https" if self.ssl else "http"
        port = self.port or (49443 if self.ssl else 49000)
        url = f"{art}://{self.host}:{port}{pfad}&{sid}"
        with self._sperre:
            try:
                fc = self._verbindung()
                antwort = fc.session.get(url, timeout=self.timeout, verify=False)
                antwort.raise_for_status()
                daten = antwort.content
            except Exception as err:  # noqa: BLE001
                self._fc = None
                raise FritzFehler(_fehlertext(err)) from err
        if not daten or daten[:15].lower().startswith((b"<!doctype", b"<html", b"<?xml")):
            raise FritzFehler("Die FRITZ!Box hat keine Aufnahme geliefert (Sitzung abgelaufen oder Nachricht gelöscht).")
        return daten

    def ab_loeschen(self, tam: int, nachricht: int) -> None:
        self._aktion(TAM, "DeleteMessage", {"NewIndex": int(tam), "NewMessageIndex": int(nachricht)})

    def ab_markieren(self, tam: int, nachricht: int, gelesen: bool = True) -> None:
        self._aktion(TAM, "MarkMessage", {"NewIndex": int(tam), "NewMessageIndex": int(nachricht),
                                          "NewMarkedAsRead": 1 if gelesen else 0})


class Anrufmonitor:
    """Liest den Anrufmonitor (TCP 1012) und ruft ``rueckruf(ereignis)`` je Zeile auf; verbindet sich neu."""

    def __init__(self, host: str, rueckruf: Callable[[dict[str, Any]], Awaitable[None] | None],
                 zustand: Callable[[bool, str], None], port: int = 1012, neuversuch_s: float = 300) -> None:
        self.host = host
        self.port = port
        self.rueckruf = rueckruf
        self.zustand = zustand
        self.neuversuch_s = neuversuch_s
        self._aufgabe: asyncio.Task[Any] | None = None
        self._stop = False

    def start(self, erzeugen: Callable[[Any], asyncio.Task[Any]]) -> None:
        self._stop = False
        self._aufgabe = erzeugen(self._lauf())

    async def stop(self) -> None:
        self._stop = True
        if self._aufgabe:
            self._aufgabe.cancel()
            try:
                await self._aufgabe
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._aufgabe = None

    async def _lauf(self) -> None:
        while not self._stop:
            schreiber = None
            try:
                async with asyncio.timeout(15):
                    leser, schreiber = await asyncio.open_connection(self.host, self.port)
                self.zustand(True, "")
                while not self._stop:
                    try:
                        async with asyncio.timeout(900):
                            zeile = await leser.readline()
                    except TimeoutError:
                        continue  # ruhig, aber die Verbindung steht
                    if not zeile:
                        raise ConnectionError("Verbindung von der FRITZ!Box beendet")
                    ereignis = logik.monitor_zeile(zeile.decode("utf-8", "replace"))
                    if ereignis:
                        try:
                            erg = self.rueckruf(ereignis)
                            if asyncio.iscoroutine(erg):
                                await erg
                        except Exception:  # noqa: BLE001
                            _LOGGER.exception("Anrufmonitor: Fehler beim Verarbeiten")
            except asyncio.CancelledError:
                raise
            except (OSError, TimeoutError, ConnectionError) as err:
                text = str(err) or type(err).__name__
                if isinstance(err, ConnectionRefusedError) or "refused" in text.lower():
                    text = "Anrufmonitor der FRITZ!Box ist aus – an einem Telefon #96*5* wählen, um ihn einzuschalten."
                self.zustand(False, text[:200])
            finally:
                if schreiber is not None:
                    schreiber.close()
            if not self._stop:
                await asyncio.sleep(self.neuversuch_s)
