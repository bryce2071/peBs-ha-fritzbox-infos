"""Kern: Anrufliste der FRITZ!Box abrufen, Rückrufe führen, die passende Person benachrichtigen (App, WhatsApp,
E-Mail), Knöpfe der App-Meldung, Dienste, peBs Assistent und die Ansicht für Karte, Sensoren und To-do-Liste."""

from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from . import logik, melden
from .const import (
    AB_ABSTAND,
    AB_URL,
    ABFRAGE_MIT_MONITOR,
    AKTION_PRAEFIX,
    ANRUFLISTE_ANZAHL,
    ANRUFLISTE_NACH_PAUSE,
    ASSISTENT_DOMAIN,
    DIENST_AB,
    DIENST_EINTRAG_ERLEDIGT,
    DIENST_AKTUALISIEREN,
    DIENST_ASSISTENT_ENTSCHEIDEN,
    DIENST_ASSISTENT_OFFEN,
    DIENST_DATEN,
    DIENST_EINSTELLUNGEN,
    DIENST_REGEL,
    DIENST_RUECKRUF,
    DIENST_SPERRLISTE,
    DIENST_TEST,
    DIENST_WAEHLEN,
    DOMAIN,
    EREIGNIS_ANRUF,
    EREIGNIS_APP,
    EREIGNIS_KLINGELT,
    FEHLER_ABSTAND,
    FRITZ_DOMAIN,
    IMAP_DOMAIN,
    MONITOR_NEUVERSUCH,
    NACH_AUFLEGEN_S,
    NAME,
    SIGNAL_NEU,
    SPAETER_STUNDEN,
    SPEICHER_SCHLUESSEL,
    SPEICHER_VERSION,
    STAMMDATEN_ABSTAND,
    TAKT,
    VERSION,
)
from .nach_start import async_call_later, async_track_time_interval
from .fritz import Anrufmonitor, FritzFehler, FritzZugang

_LOGGER = logging.getLogger(__name__)
MELDEN_HOECHSTENS_STUNDEN = 12  # ältere Anrufe (z. B. nach einer langen Pause) still übernehmen
ANSICHT_ANRUFE_TAGE = 14


def _leer() -> dict[str, Any]:
    return {
        "version": None,
        "einstellungen": copy.deepcopy(logik.STANDARD),
        "anrufe": [],
        "verarbeitet": [],
        "rueckrufe": [],
        "regeln": [],
        "verlauf": {},
        "ab_texte": {},  # ab 1.11.0: Nachricht (ab_text_schluessel) → {stand, text, zeit, versuche, gekuerzt}
        "telefonbuecher": [],
        "tb_index": {},
        "eigene_nummern": [],
        "sperrliste": [],
        "geraete": [],
        "basis": False,
        "basis_zeit": None,
        "fritz_auto": "",
        "protokoll": [],
        "letzter_abruf": None,
    }


class FritzKern:
    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, SPEICHER_VERSION, SPEICHER_SCHLUESSEL)
        self.daten: dict[str, Any] = _leer()
        self.ansicht: dict[str, Any] = {}
        self.zugang: FritzZugang | None = None
        self.eintrag_titel = ""
        self.monitor: Anrufmonitor | None = None
        self.monitor_stand: dict[str, Any] = {"verbunden": False, "fehler": "", "seit": None}
        self.status: dict[str, Any] = {"fritz": {}, "telefonbuch": {}, "nummern": {}, "modell": "", "firmware": ""}
        self.klingelt: dict[str, Any] | None = None
        self._klingeln: dict[str, dict[str, Any]] = {}
        self._sperre = asyncio.Lock()
        self._naechster_abruf: datetime | None = None
        self._naechste_stammdaten: datetime | None = None
        self._abmelden: list[Any] = []
        self._letzte_ansage: datetime | None = None
        self._spaeter_abruf: Any = None
        self._takt_laeuft = False
        self.ab: dict[str, Any] = {"tams": [], "nachrichten": [], "zeit": None, "fehler": "", "format": ""}
        self._ab_naechste: datetime | None = None
        self._ab_audio: dict[str, tuple[float, bytes]] = {}
        self._ab_text_laeuft = False

    # ------------------------------------------------------------ Laden, Start, Stopp

    async def async_laden(self) -> None:
        gespeichert = await self.store.async_load()
        if isinstance(gespeichert, dict):
            leer = _leer()
            for k, v in gespeichert.items():
                if isinstance(leer.get(k), dict) and isinstance(v, dict):
                    leer[k].update(v)
                else:
                    leer[k] = v
            self.daten = leer
        e = self.daten["einstellungen"]
        for k, v in logik.STANDARD.items():
            e.setdefault(k, copy.deepcopy(v))
        e["melden"] = {**logik.STANDARD["melden"], **(e.get("melden") or {})}
        if self.daten.get("version") == "1.0.0":
            # 1.0.0 holte beim ersten Abruf nur drei Tage – Anrufliste und Rückrufe neu aufbauen
            behalten = {k: self.daten[k] for k in ("einstellungen", "regeln", "verlauf")}
            self.daten = {**_leer(), **behalten}
        if self.daten.get("basis") and not self.daten.get("basis_zeit"):
            self.daten["basis_zeit"] = self.daten.get("letzter_abruf") or logik.iso(self._jetzt())
        self.daten["version"] = VERSION
        self._vb_stand = logik.verbund_stand(self.daten.get("rueckrufe") or [])  # peBs-Verbund (ab 1.5.0)
        self._ansicht_bauen()

    async def async_start(self) -> None:
        self._abmelden.append(async_track_time_interval(self.hass, self._takt, timedelta(seconds=TAKT)))
        self._abmelden.append(self.hass.bus.async_listen(EREIGNIS_APP, self._app_aktion))
        self._abmelden.append(async_call_later(self.hass, 1, self._takt))  # gleich nach dem Start von Home Assistant

    async def async_stop(self) -> None:
        for ab in self._abmelden:
            ab()
        self._abmelden = []
        if self._spaeter_abruf:
            self._spaeter_abruf()
            self._spaeter_abruf = None
        if self.monitor:
            await self.monitor.stop()
            self.monitor = None
        await self.store.async_save(self.daten)

    def _speichern(self) -> None:
        self.store.async_delay_save(lambda: self.daten, 5)

    def _fertig(self, speichern: bool = True) -> None:
        self._ansicht_bauen()
        if speichern:
            self._speichern()
        async_dispatcher_send(self.hass, SIGNAL_NEU)
        self._verbund_pruefen()

    # ------------------------------------------------------------ peBs-Verbund (ab 1.5.0)

    def _verbund_pruefen(self) -> None:
        """Rückruf erledigt, nicht nötig oder wieder offen → der Zentrale im peBs Assistenten melden (mit dem Schlüssel
        der Anrufe aus „Weitergeben“): Sie hakt Aufgaben daraus in peBs Familienaufgaben ab und legt Claude-Fragen ab."""
        rueckrufe = self.daten.get("rueckrufe") or []
        meldungen = logik.verbund_meldungen(getattr(self, "_vb_stand", {}), rueckrufe)
        self._vb_stand = logik.verbund_stand(rueckrufe)
        if meldungen and self.hass.services.has_service(ASSISTENT_DOMAIN, "verbund_status"):
            self.hass.async_create_task(self._verbund_melden(meldungen))

    async def _verbund_melden(self, meldungen: list[dict[str, Any]]) -> None:
        for m in meldungen:
            try:
                async with asyncio.timeout(30):
                    await self.hass.services.async_call(ASSISTENT_DOMAIN, "verbund_status",
                                                        {"herkunft": DOMAIN, **m}, blocking=True)
            except Exception as err:  # noqa: BLE001 – ohne Zentrale bleibt alles hier, wie es ist
                _LOGGER.debug("peBs FRITZ!Box: Meldung an den peBs-Verbund fehlgeschlagen: %s", err)

    @property
    def e(self) -> dict[str, Any]:
        return self.daten["einstellungen"]

    def _jetzt(self) -> datetime:
        return dt_util.now()

    # ------------------------------------------------------------ Takt

    async def _takt(self, *_: Any) -> None:
        if self._takt_laeuft:
            return
        self._takt_laeuft = True
        try:
            jetzt = self._jetzt()
            if self._naechster_abruf is None or jetzt >= self._naechster_abruf:
                await self.abrufen()
            await self._faellige(self._jetzt())
        finally:
            self._takt_laeuft = False

    def _abstand(self) -> int:
        abfrage = int(self.e.get("abfrage_s") or 60)
        if self.monitor and self.monitor_stand.get("verbunden"):
            return max(abfrage, ABFRAGE_MIT_MONITOR)
        return abfrage

    async def _faellige(self, jetzt: datetime) -> None:
        async with self._sperre:
            auftraege = logik.faellig(self.daten, jetzt)
            if auftraege:
                await self._ausfuehren(auftraege, jetzt)
                self._fertig()

    # ------------------------------------------------------------ Zugang zur FRITZ!Box

    def fritz_eintraege(self) -> list[Any]:
        return [x for x in self.hass.config_entries.async_entries(FRITZ_DOMAIN)
                if (x.data or {}).get("host") and getattr(x, "disabled_by", None) is None
                and getattr(x, "source", "") != "ignore"]

    async def _zugang(self) -> FritzZugang | None:
        eintraege = self.fritz_eintraege()
        if not eintraege:
            self._status_fehler("fritz", "Keine Integration „FRITZ!Box Tools“ gefunden – deren Zugang wird mitbenutzt. "
                                         "Bitte zuerst FRITZ!Box Tools einrichten.")
            return None
        wahl = self.e.get("fritz_eintrag") or ""
        if wahl:
            liste = [x for x in eintraege if x.entry_id == wahl]
            if not liste:
                self._status_fehler("fritz", "Die gewählte FRITZ!Box-Tools-Integration gibt es nicht mehr.")
                return None
        else:
            gemerkt = self.daten.get("fritz_auto") or ""
            liste = sorted(eintraege, key=lambda x: (x.entry_id != gemerkt,
                                                     not str(x.data.get("host") or "").endswith(".1"),
                                                     str(x.title or "")))
        letzter = ""
        for eintrag in liste:
            d = eintrag.data
            werte = (str(d.get("host")), d.get("port"), str(d.get("username") or ""), str(d.get("password") or ""),
                     bool(d.get("ssl")))
            if self.zugang and self.zugang.gleich(*werte):
                return self.zugang
            z = FritzZugang(*werte)
            if len(liste) > 1:
                try:
                    await self.hass.async_add_executor_job(z.anrufliste, 1)
                except FritzFehler as err:
                    letzter = str(err)
                    continue
            self.zugang = z
            self.eintrag_titel = str(eintrag.title or d.get("host"))
            self.daten["fritz_auto"] = eintrag.entry_id
            self._monitor_pruefen()
            return z
        self._status_fehler("fritz", letzter or "Keine FRITZ!Box mit Anrufliste gefunden.")
        return None

    def _status_fehler(self, teil: str, text: str) -> None:
        s = self.status.setdefault(teil, {})
        s["fehler"] = text[:300]
        s["fehler_zeit"] = logik.iso(self._jetzt())

    def _status_ok(self, teil: str) -> None:
        s = self.status.setdefault(teil, {})
        s["fehler"] = ""
        s["ok"] = logik.iso(self._jetzt())

    # ------------------------------------------------------------ Anrufmonitor

    def _monitor_pruefen(self) -> None:
        soll = bool(self.e.get("monitor")) and self.zugang is not None
        if self.monitor and (not soll or self.monitor.host != self.zugang.host):
            alt = self.monitor
            self.monitor = None
            self.monitor_stand = {"verbunden": False, "fehler": "", "seit": None}
            self.hass.async_create_task(alt.stop())
        if soll and self.monitor is None:
            self.monitor = Anrufmonitor(self.zugang.host, self._monitor_ereignis, self._monitor_zustand,
                                        neuversuch_s=MONITOR_NEUVERSUCH)
            self.monitor.start(lambda koroutine: self.entry.async_create_background_task(
                self.hass, koroutine, f"{NAME} Anrufmonitor"))

    @callback
    def _monitor_zustand(self, verbunden: bool, fehler: str) -> None:
        war = self.monitor_stand.get("verbunden")
        self.monitor_stand = {"verbunden": verbunden, "fehler": fehler,
                              "seit": logik.iso(self._jetzt()) if verbunden != war or not self.monitor_stand.get("seit")
                              else self.monitor_stand.get("seit")}
        if verbunden != war:
            self._fertig(speichern=False)

    async def _monitor_ereignis(self, ev: dict[str, Any]) -> None:
        art = ev.get("art")
        if art == "RING":
            norm = logik.nummer_norm(ev.get("gegen"))
            tb = logik.im_telefonbuch(self.daten.get("tb_index") or {}, norm)
            name = (tb[0][1] if tb else "") or ""
            info = {"nummer": logik.nummer_anzeige(norm), "name": name, "eigene": logik.nummer_anzeige(ev.get("eigene")),
                    "art": logik.NUMMER_ARTEN.get(logik.nummer_art(norm), ""), "zeit": logik.iso(self._jetzt())}
            self._klingeln[str(ev.get("verbindung"))] = info
            self.klingelt = info
            self.hass.bus.async_fire(EREIGNIS_KLINGELT, info)
            self._fertig(speichern=False)
        elif art == "CONNECT":
            if self._klingeln.pop(str(ev.get("verbindung")), None) is not None:
                self.klingelt = next(iter(self._klingeln.values()), None)
                self._fertig(speichern=False)
        elif art == "DISCONNECT":
            if self._klingeln.pop(str(ev.get("verbindung")), None) is not None:
                self.klingelt = next(iter(self._klingeln.values()), None)
                self._fertig(speichern=False)
            if self._spaeter_abruf:
                self._spaeter_abruf()
            self._spaeter_abruf = async_call_later(self.hass, NACH_AUFLEGEN_S, self._nach_auflegen)

    async def _nach_auflegen(self, *_: Any) -> None:
        self._spaeter_abruf = None
        await self.abrufen()

    # ------------------------------------------------------------ Abruf

    def _zone(self) -> Any:
        return self._jetzt().tzinfo

    async def abrufen(self, stammdaten: bool = False) -> None:
        async with self._sperre:
            await self._abrufen(stammdaten)

    async def _abrufen(self, stammdaten: bool) -> None:
        jetzt = self._jetzt()
        zugang = await self._zugang()
        if zugang is None:
            self._naechster_abruf = jetzt + timedelta(seconds=FEHLER_ABSTAND)
            self._fertig(speichern=False)
            return
        if stammdaten or self._naechste_stammdaten is None or jetzt >= self._naechste_stammdaten:
            await self._stammdaten(zugang, jetzt)
        letzter = logik.zeit(self.daten.get("letzter_abruf"))
        pause = self.daten["basis"] and (letzter is None or jetzt - letzter > timedelta(hours=2))
        anzahl = ANRUFLISTE_NACH_PAUSE if pause else ANRUFLISTE_ANZAHL
        try:
            xml = await self.hass.async_add_executor_job(zugang.anrufliste, anzahl)
            anrufe = logik.anrufliste_lesen(xml, self._zone())
        except (FritzFehler, ValueError) as err:
            self._status_fehler("fritz", str(err))
            self._naechster_abruf = jetzt + timedelta(seconds=FEHLER_ABSTAND)
            self._fertig(speichern=False)
            return
        self._status_ok("fritz")
        self.daten["letzter_abruf"] = logik.iso(jetzt)
        bekannt = set(self.daten["verarbeitet"])
        neue = [a for a in anrufe if a["schluessel"] not in bekannt]
        basis = logik.zeit(self.daten.get("basis_zeit"))
        if self.daten["basis"] and basis is not None:
            # Anrufe von vor dem ersten Abruf, die damals nicht in der Liste waren: nur in die Anrufliste
            grenze = logik.iso(basis - timedelta(minutes=10)) or ""
            historie = [a for a in neue if (a.get("zeit") or "") < grenze]
            if historie:
                schluessel = {a["schluessel"] for a in historie}
                self._in_liste(historie)
                self.daten["verarbeitet"] = (self.daten["verarbeitet"] + sorted(schluessel))[-2000:]
                neue = [a for a in neue if a["schluessel"] not in schluessel]
        geaendert = bool(neue)
        if neue:
            self._in_liste(neue)
        idx = self.daten.get("tb_index") or {}
        tb_namen = {str(b["id"]): b["name"] for b in self.daten.get("telefonbuecher") or []}
        if not self.daten["basis"]:
            anzahl = logik.erster_import(self.daten, anrufe, jetzt, idx, tb_namen)
            self.daten["basis"] = True
            self.daten["basis_zeit"] = logik.iso(jetzt)
            self._protokoll(jetzt, "", "start", True, f"Erster Abruf: {len(anrufe)} Anrufe gelesen, "
                                                      f"{anzahl} offene Rückrufe still übernommen")
            auftraege: list[dict[str, Any]] = []
            geaendert = True
        else:
            auftraege = logik.verarbeiten(self.daten, neue, jetzt, idx, tb_namen)
            for a in neue:
                self.hass.bus.async_fire(EREIGNIS_ANRUF, self._ereignis_daten(a, idx, tb_namen))
        self.daten["verarbeitet"] = (self.daten["verarbeitet"] + [a["schluessel"] for a in neue])[-2000:]
        ab_neu = self._ab_naechste is None or jetzt >= self._ab_naechste or any(a.get("art") == "ab" for a in neue)
        if ab_neu:
            await self._ab_holen(zugang, jetzt)
        if not self.ab.get("fehler"):
            # Nachricht ja/nein nach der Nachrichtenliste der FRITZ!Box – vor dem Melden, damit der Text stimmt
            vorher = [(a.get("schluessel"), a.get("nachricht")) for a in self.daten["anrufe"]] + [
                (r.get("id"), r.get("nachricht")) for r in self.daten["rueckrufe"]]
            dazu = logik.ab_abgleichen(self.daten, self.ab["nachrichten"])
            geaendert = geaendert or vorher != [(a.get("schluessel"), a.get("nachricht")) for a in self.daten[
                "anrufe"]] + [(r.get("id"), r.get("nachricht")) for r in self.daten["rueckrufe"]]
            gerade = {a.get("rid") for a in auftraege}
            for rid in dazu:  # schon gemeldet, die Nachricht kam erst danach: Meldung leise berichtigen
                r = self._rueckruf(rid)
                if r and rid not in gerade and r.get("status") == "offen" and r.get("gemeldet"):
                    auftraege.append({"tun": "still", "rid": rid, "anlass": "wieder"})
        if auftraege:
            await self._ausfuehren(auftraege, jetzt)
        self._ab_texte_planen(jetzt)
        for rid in logik.aufraeumen(self.daten, jetzt):
            r = self._rueckruf(rid)
            if r:
                await self._entfernen(r)
            geaendert = True
        self._naechster_abruf = jetzt + timedelta(seconds=self._abstand())
        ansage = self._letzte_ansage is None or jetzt - self._letzte_ansage > timedelta(minutes=10)
        if geaendert or ansage or ab_neu:
            self._letzte_ansage = jetzt
            self._fertig(speichern=geaendert)

    def _in_liste(self, anrufe: list[dict[str, Any]]) -> None:
        vorhanden = {a["schluessel"] for a in self.daten["anrufe"]}
        self.daten["anrufe"] = sorted([*self.daten["anrufe"], *[a for a in anrufe if a["schluessel"] not in vorhanden]],
                                      key=lambda a: (a.get("zeit") or "", a.get("id") or 0), reverse=True)
        geraete = set(self.daten["geraete"])
        geraete |= {a["geraet"] for a in anrufe if a.get("geraet") and a.get("art") != "ab"}  # ohne Anrufbeantworter
        self.daten["geraete"] = sorted(geraete)[:40]

    async def _stammdaten(self, zugang: FritzZugang, jetzt: datetime) -> None:
        self._naechste_stammdaten = jetzt + timedelta(seconds=STAMMDATEN_ABSTAND)
        try:
            buecher = await self.hass.async_add_executor_job(zugang.telefonbuecher)
            self.daten["telefonbuecher"] = [{"id": str(b["id"]), "name": b["name"], "anzahl": len(b["kontakte"])}
                                            for b in buecher]
            self.daten["tb_index"] = logik.telefonbuch_index(buecher)
            self._status_ok("telefonbuch")
        except FritzFehler as err:
            self._status_fehler("telefonbuch", str(err))
        try:
            xml = await self.hass.async_add_executor_job(zugang.eigene_nummern)
            nummern = logik.eigene_nummern_lesen(xml)
            if nummern:
                self.daten["eigene_nummern"] = nummern
            self._status_ok("nummern")
        except FritzFehler as err:
            self._status_fehler("nummern", str(err))
        await self._sperrliste_holen(zugang)
        try:
            info = await self.hass.async_add_executor_job(zugang.info)
            self.status["modell"] = info.get("modell") or ""
            self.status["firmware"] = info.get("firmware") or ""
        except FritzFehler:
            pass

    # ------------------------------------------------------------ Rufsperren der FRITZ!Box (ab 1.9.0)

    async def _sperrliste_holen(self, zugang: FritzZugang) -> str:
        """Sperrliste neu lesen; '' oder der Fehler (dann bleibt der alte Stand)."""
        try:
            xml = await self.hass.async_add_executor_job(zugang.sperrliste)
            self.daten["sperrliste"] = logik.sperrliste_lesen(xml)
            self._status_ok("sperrliste")
            return ""
        except (FritzFehler, ValueError) as err:
            self._status_fehler("sperrliste", str(err))
            return str(err)

    async def _box_sperren(self, nummer: Any, name: str, wer: str) -> dict[str, Any]:
        """Nummer in der FRITZ!Box sperren, nicht mehr melden und offene Rückrufe schließen (Aufrufer hält die Sperre)."""
        jetzt = self._jetzt()
        norm = logik.nummer_norm(nummer)
        grund = logik.sperrbar(norm, self.daten.get("eigene_nummern") or [])
        if grund:
            raise ServiceValidationError(grund)
        zugang = self.zugang or await self._zugang()
        if zugang is None:
            raise ServiceValidationError("Keine Verbindung zur FRITZ!Box.")
        # Erst nachsehen: nichts doppelt anlegen
        if fehler := await self._sperrliste_holen(zugang):
            raise ServiceValidationError(f"Sperrliste nicht lesbar: {fehler}")
        anzeige = logik.nummer_anzeige(norm)
        schon = logik.sperre_finden(self.daten["sperrliste"], norm)
        if not schon:
            try:
                await self.hass.async_add_executor_job(zugang.sperre_setzen, logik.sperre_xml(norm, name))
            except FritzFehler as err:
                raise ServiceValidationError(f"Nicht gesperrt: {err}") from err
            if fehler := await self._sperrliste_holen(zugang):
                raise ServiceValidationError(f"Gesperrt, aber die Sperrliste ließ sich danach nicht prüfen: {fehler}")
            if not logik.sperre_finden(self.daten["sperrliste"], norm):
                raise ServiceValidationError("Die FRITZ!Box hat die Nummer nicht in die Sperrliste übernommen.")
        # Abgewiesene Anrufe dieser Nummer auch nicht melden (nur diese Regel nimmt das Entsperren wieder weg)
        regel = logik.regel_finden(self.daten["regeln"], norm)
        if not (regel and regel.get("ignorieren")):
            self.daten["regeln"] = logik.regel_setzen(self.daten["regeln"], norm, None, True, name, jetzt)
            self.daten["regeln"][0]["sperrliste"] = True
        for r in logik.offene(self.daten["rueckrufe"]):
            if logik.gleiche_nummer(r.get("norm"), norm):
                logik.schliessen(r, "ignoriert", jetzt, wer, "Nummer in der FRITZ!Box gesperrt")
                await self._entfernen(r)
        return {"ok": True, "text": f"{anzeige} war in der FRITZ!Box schon gesperrt." if schon
                else f"{anzeige} ist jetzt in der FRITZ!Box gesperrt."}

    async def _box_entsperren(self, nummer: Any, uid: Any) -> dict[str, Any]:
        """Eintrag der Sperrliste löschen – vorher frisch lesen und prüfen, dass es wirklich dieser ist."""
        norm = logik.nummer_norm(nummer)
        zugang = self.zugang or await self._zugang()
        if zugang is None:
            raise ServiceValidationError("Keine Verbindung zur FRITZ!Box.")
        if fehler := await self._sperrliste_holen(zugang):
            raise ServiceValidationError(f"Sperrliste nicht lesbar: {fehler}")
        passend = [s for s in self.daten["sperrliste"] if any(n["norm"] == norm for n in s["nummern"])]
        if uid not in (None, ""):
            passend = [s for s in passend if str(s.get("uid")) == str(uid)]
        if not norm or not passend:
            raise ServiceValidationError("Diese Nummer steht nicht (mehr) als eigener Eintrag in der Sperrliste.")
        eintrag = passend[0]
        if eintrag.get("uid") is None:
            raise ServiceValidationError("Diesen Eintrag bitte in der FRITZ!Box selbst löschen (ohne Kennung).")
        try:
            await self.hass.async_add_executor_job(zugang.sperre_loeschen, eintrag["uid"])
        except FritzFehler as err:
            raise ServiceValidationError(f"Sperre nicht aufgehoben: {err}") from err
        await self._sperrliste_holen(zugang)
        normen = {n["norm"] for n in eintrag["nummern"]}
        self.daten["regeln"] = [r for r in self.daten["regeln"]
                                if not (r.get("sperrliste") and r.get("nummer") in normen)]
        return {"ok": True, "text": f"Sperre für {logik.nummer_anzeige(norm)} aufgehoben."}

    async def _sperrliste_dienst(self, d: dict[str, Any]) -> dict[str, Any]:
        aktion = str(d.get("aktion") or "aktualisieren")
        async with self._sperre:
            try:
                if aktion == "sperren":
                    erg = await self._box_sperren(d.get("nummer"), str(d.get("name") or ""), "Sperrliste")
                elif aktion == "entsperren":
                    erg = await self._box_entsperren(d.get("nummer"), d.get("uid"))
                elif aktion == "aktualisieren":
                    zugang = self.zugang or await self._zugang()
                    if zugang is None:
                        raise ServiceValidationError("Keine Verbindung zur FRITZ!Box.")
                    if fehler := await self._sperrliste_holen(zugang):
                        raise ServiceValidationError(fehler)
                    erg = {"ok": True, "text": "Sperrliste neu gelesen."}
                else:
                    raise ServiceValidationError(f"Unbekannte Aktion „{aktion}“.")
            finally:
                self._fertig()
            return {**erg, "anzahl": len(self.daten["sperrliste"])}

    def _sperrliste_ansicht(self) -> list[dict[str, Any]]:
        return [{"uid": s.get("uid"), "name": s.get("name") or "",
                 "nummern": [{**n, "anzeige": logik.nummer_anzeige(n["norm"]) + ("…" if n.get("bereich") else "")}
                             for n in s["nummern"]]} for s in self.daten.get("sperrliste") or []]

    # ------------------------------------------------------------ Anrufbeantworter

    async def _ab_holen(self, zugang: FritzZugang, jetzt: datetime) -> None:
        self._ab_naechste = jetzt + timedelta(seconds=AB_ABSTAND)
        try:
            tams = logik.ab_liste_lesen(await self.hass.async_add_executor_job(zugang.ab_liste))
        except FritzFehler:
            tams = []
        if not tams:
            tams = [{"index": 0, "name": "Anrufbeantworter", "an": True, "anzeigen": True}]
        nachrichten: list[dict[str, Any]] = []
        fehler = ""
        for tam in tams:
            if not tam.get("anzeigen", True):
                continue
            try:
                xml = await self.hass.async_add_executor_job(zugang.ab_nachrichten, tam["index"])
                nachrichten += logik.ab_nachrichten_lesen(xml, self._zone())
            except (FritzFehler, ValueError) as err:
                fehler = str(err)
        nachrichten.sort(key=lambda m: (m.get("zeit") or "", m["index"]), reverse=True)
        self.ab.update(tams=tams, nachrichten=nachrichten, zeit=logik.iso(jetzt), fehler=fehler)

    # ------------------------------------------------------------ Nachricht als Text (ab 1.11.0)

    def _sprach_dienst(self) -> Any:
        """Spracherkennung von Home Assistant: Home Assistant Cloud zuerst, sonst die erste, die es gibt."""
        try:
            from homeassistant.components import stt  # noqa: PLC0415
        except ImportError:
            return None
        kennungen = sorted(self.hass.states.async_entity_ids("stt"),
                           key=lambda k: (k != "stt.home_assistant_cloud", k))
        for kennung in kennungen:
            dienst = stt.async_get_speech_to_text_entity(self.hass, kennung)
            if dienst is not None:
                return dienst
        return None

    async def _sprache_zu_text(self, toene: bytes) -> str | None:
        """Rohe Töne (16 kHz, 16 Bit, mono) → Text. None = keine Spracherkennung da; FritzFehler = nicht erkannt."""
        dienst = self._sprach_dienst()
        if dienst is None:
            return None
        from homeassistant.components import stt  # noqa: PLC0415

        sprachen = list(getattr(dienst, "supported_languages", None) or [])
        kurz = str(self.hass.config.language or "de").split("-")[0].lower()
        sprache = next((x for x in sprachen if x.lower() == f"{kurz}-{kurz}"), None) or next(
            (x for x in sprachen if x.lower().split("-")[0] == kurz), None) or (sprachen[0] if sprachen else "de-DE")
        angaben = stt.SpeechMetadata(
            language=sprache, format=stt.AudioFormats.WAV, codec=stt.AudioCodecs.PCM,
            bit_rate=stt.AudioBitRates.BITRATE_16, sample_rate=stt.AudioSampleRates.SAMPLERATE_16000,
            channel=stt.AudioChannels.CHANNEL_MONO)

        async def strom(daten: bytes) -> Any:
            for i in range(0, len(daten), 8192):
                yield daten[i:i + 8192]

        letzter = "nicht erkannt"
        # erst wie die Sprachassistenten von Home Assistant (rohe Töne), sonst noch einmal als WAV mit Kopf
        for daten in (toene, logik._wav(toene, logik.SPRACHE_HZ)):  # noqa: SLF001
            try:
                ergebnis = await asyncio.wait_for(dienst.async_process_audio_stream(angaben, strom(daten)), 120)
            except Exception as err:  # noqa: BLE001 – fremder Dienst: jeder Fehler heißt „nicht erkannt“
                letzter = str(err) or type(err).__name__
                continue
            if ergebnis.result == stt.SpeechResultState.SUCCESS:
                return str(ergebnis.text or "")
        raise FritzFehler(letzter)

    def _ab_texte_planen(self, jetzt: datetime) -> None:
        """Texte gelöschter Nachrichten vergessen und für neue die Erkennung im Hintergrund beginnen."""
        texte = self.daten.setdefault("ab_texte", {})
        if self.ab.get("fehler"):
            return
        da = {logik.ab_text_schluessel(m) for m in self.ab["nachrichten"]}
        for k in [k for k in texte if k not in da]:
            del texte[k]
            self._speichern()
        if not self.e.get("ab_text", True) or self._ab_text_laeuft:
            return
        offen = [m for m in self.ab["nachrichten"]
                 if m.get("pfad") and logik.ab_text_faellig(texte.get(logik.ab_text_schluessel(m)), jetzt)]
        if offen:
            self._ab_text_laeuft = True
            self.entry.async_create_background_task(self.hass, self._ab_texte_lesen(offen), f"{DOMAIN}_ab_text")

    async def _ab_texte_lesen(self, nachrichten: list[dict[str, Any]]) -> None:
        """Aufnahmen holen (ohne sie als gehört zu markieren) und mitschreiben lassen – nichts davon auf die Platte."""
        try:
            for m in nachrichten:
                k = logik.ab_text_schluessel(m)
                texte = self.daten.setdefault("ab_texte", {})
                alt = texte.get(k) or {}
                neu: dict[str, Any] = {"zeit": logik.iso(self._jetzt()), "versuche": int(alt.get("versuche") or 0) + 1}
                try:
                    zugang = self.zugang or await self._zugang()
                    if zugang is None:
                        raise FritzFehler("Keine Verbindung zur FRITZ!Box.")
                    roh = await self.hass.async_add_executor_job(zugang.ab_datei, m["pfad"])
                    wav, _ = await self.hass.async_add_executor_job(logik.wav_fuer_browser, roh)
                    toene, gekuerzt = await self.hass.async_add_executor_job(logik.wav_fuer_sprache, wav)
                    erkannt = await self._sprache_zu_text(toene)
                    if erkannt is None:
                        neu.update(stand="ohne", versuche=logik.AB_TEXT_VERSUCHE - 1)  # später noch einmal nachsehen
                    else:
                        sauber = logik.ab_text_sauber(erkannt)
                        neu.update(stand="ok" if sauber else "leer", text=sauber, gekuerzt=gekuerzt)
                except (FritzFehler, ValueError) as err:
                    neu.update(stand="fehler")
                    _LOGGER.debug("%s: Text der Nachricht %s nicht erkannt: %s", NAME, m.get("schluessel"), err)
                if any(logik.ab_text_schluessel(x) == k for x in self.ab["nachrichten"]):
                    texte[k] = neu
                    self._fertig()
        finally:
            self._ab_text_laeuft = False

    def _ab_nachricht(self, tam: int, nr: int) -> dict[str, Any] | None:
        return next((m for m in self.ab["nachrichten"] if m["tam"] == tam and m["index"] == nr), None)

    async def async_ab_audio(self, tam: int, nr: int) -> bytes:
        """Aufnahme für den Browser (16-Bit-PCM-WAV); danach in der FRITZ!Box als gehört markieren."""
        schluessel = f"{tam}-{nr}"
        gemerkt = self._ab_audio.get(schluessel)
        if gemerkt and time.monotonic() - gemerkt[0] < 600:
            return gemerkt[1]
        zugang = self.zugang or await self._zugang()
        if zugang is None:
            raise FritzFehler("Keine Verbindung zur FRITZ!Box.")
        n = self._ab_nachricht(tam, nr)
        pfad = n["pfad"] if n and n.get("pfad") else logik.ab_pfad(f"/data/tam/rec/rec.{tam}.{nr:03d}")
        roh = await self.hass.async_add_executor_job(zugang.ab_datei, pfad)
        wav, art = await self.hass.async_add_executor_job(logik.wav_fuer_browser, roh)
        self.ab["format"] = art
        self._ab_audio[schluessel] = (time.monotonic(), wav)
        for alt in sorted(self._ab_audio, key=lambda k: self._ab_audio[k][0])[:-4]:
            self._ab_audio.pop(alt, None)
        if n and n.get("neu"):
            try:
                await self.hass.async_add_executor_job(zugang.ab_markieren, tam, nr, True)
                n["neu"] = False
                self._fertig(speichern=False)
            except FritzFehler as err:
                _LOGGER.debug("%s: Nachricht %s nicht als gehört markiert: %s", NAME, schluessel, err)
        return wav

    async def async_diagnose(self) -> dict[str, Any]:
        """Für „Diagnose herunterladen“: Stand ohne Namen, Rufnummern und Adressen – dazu ein Ladeversuch einer schon
        abgehörten Aufnahme des Anrufbeantworters (sie wird dabei nicht verändert und nicht gemerkt)."""
        e = self.e
        nachrichten = self.ab.get("nachrichten") or []
        test: dict[str, Any]
        probe = next((n for n in nachrichten if not n.get("neu") and n.get("pfad")), None)
        zugang = self.zugang or await self._zugang()
        if probe is None:
            test = {"ergebnis": "keine abgehörte Nachricht zum Testen"}
        elif zugang is None:
            test = {"ergebnis": "keine Verbindung zur FRITZ!Box"}
        else:
            try:
                roh = await self.hass.async_add_executor_job(zugang.ab_datei, probe["pfad"])
                wav, art = await self.hass.async_add_executor_job(logik.wav_fuer_browser, roh)
                test = {"ergebnis": "ok", "bytes": len(roh), "anfang": roh[:4].hex(), "riff": roh[:4] == b"RIFF",
                        "format": art, "wav_bytes": len(wav), "dauer_s": logik.wav_dauer(wav)}
            except (FritzFehler, ValueError) as err:
                test = {"ergebnis": "fehler", "fehler": str(err)}
        return {
            "version": VERSION,
            "fritz": {"ok": bool((self.status.get("fritz") or {}).get("ok")), "fehler": (self.status.get("fritz") or {}).get("fehler") or "",
                      "modell": self.status.get("modell"), "firmware": self.status.get("firmware"), "ssl": bool(getattr(zugang, "ssl", False)),
                      "port": getattr(zugang, "port", None)},
            "monitor": {"an": bool(e.get("monitor")), **{k: v for k, v in self.monitor_stand.items() if k != "seit"}},
            "anzahl": {"anrufe": len(self.daten.get("anrufe") or []), "rueckrufe_offen": len(logik.offene(self.daten.get("rueckrufe") or [])),
                       "telefonbuecher": len(self.daten.get("telefonbuecher") or []), "eigene_nummern": len(self.daten.get("eigene_nummern") or []),
                       "personen": len(e.get("personen") or []), "regeln": len(self.daten.get("regeln") or [])},
            "melden": e.get("melden"),
            "sperrliste": {"ok": bool((self.status.get("sperrliste") or {}).get("ok")),
                           "fehler": (self.status.get("sperrliste") or {}).get("fehler") or "",
                           "eintraege": len(self.daten.get("sperrliste") or [])},
            "anrufbeantworter": {"tams": [{k: t.get(k) for k in ("index", "an", "anzeigen")} for t in self.ab.get("tams") or []],
                                 "nachrichten": len(nachrichten), "neu": sum(1 for n in nachrichten if n.get("neu")),
                                 "fehler": self.ab.get("fehler") or "", "format": self.ab.get("format") or "", "aufnahme_test": test},
        }

    async def _ab_dienst(self, d: dict[str, Any]) -> dict[str, Any]:
        aktion = str(d.get("aktion") or "aktualisieren")
        zugang = self.zugang or await self._zugang()
        if zugang is None:
            raise ServiceValidationError("Keine Verbindung zur FRITZ!Box.")
        jetzt = self._jetzt()
        text = ""
        try:
            if aktion in ("loeschen", "gelesen", "ungelesen"):
                try:
                    tam, nr = int(d.get("tam")), int(d.get("index"))
                except (TypeError, ValueError) as err:
                    raise ServiceValidationError("Welche Nachricht? (tam und index fehlen)") from err
                if aktion == "loeschen":
                    await self.hass.async_add_executor_job(zugang.ab_loeschen, tam, nr)
                    text = "Nachricht in der FRITZ!Box gelöscht."
                else:
                    await self.hass.async_add_executor_job(zugang.ab_markieren, tam, nr, aktion == "gelesen")
                    text = "Als gehört markiert." if aktion == "gelesen" else "Als neu markiert."
                self._ab_audio.pop(f"{tam}-{nr}", None)
            elif aktion == "abgehoerte_loeschen":
                alte = [m for m in self.ab["nachrichten"] if not m.get("neu")]
                for m in alte:
                    await self.hass.async_add_executor_job(zugang.ab_loeschen, m["tam"], m["index"])
                    self._ab_audio.pop(m["schluessel"], None)
                text = f"{len(alte)} abgehörte Nachricht(en) in der FRITZ!Box gelöscht."
            elif aktion != "aktualisieren":
                raise ServiceValidationError(f"Unbekannte Aktion „{aktion}“.")
        except FritzFehler as err:
            raise ServiceValidationError(str(err)) from err
        await self._ab_holen(zugang, jetzt)
        self._fertig(speichern=False)
        return {"ok": True, "text": text or "Nachrichten neu gelesen.", "nachrichten": len(self.ab["nachrichten"])}

    def _ab_zu_anrufen(self) -> dict[str, dict[str, Any]]:
        """Anruf-Schlüssel → Nachricht des Anrufbeantworters."""
        aus: dict[str, dict[str, Any]] = {}
        for m in self.ab["nachrichten"]:
            k = logik.ab_zu_anruf(m, self.daten["anrufe"])
            if k and k not in aus:
                aus[k] = m
        return aus

    def _ereignis_daten(self, a: dict[str, Any], idx: dict[str, Any], tb_namen: dict[str, str]) -> dict[str, Any]:
        zu = logik.zuordnen(a, self.e, self.daten["regeln"], idx, tb_namen, self.daten["verlauf"]) if a.get(
            "art") != "ausgehend" else {"fuer": [], "quelle": "", "grund": ""}
        r = next((x for x in self.daten["rueckrufe"] if a["schluessel"] in (x.get("anrufe") or [])), None)
        return {"art": a.get("art"), "nummer": logik.nummer_anzeige(a.get("norm")), "name": a.get("name"),
                "zeit": a.get("zeit"), "eigene": logik.nummer_anzeige(a.get("eigene")), "geraet": a.get("geraet"),
                "dauer_min": a.get("dauer_min"), "fuer": zu.get("fuer") or [],
                "fuer_namen": logik.person_namen(self.e, zu.get("fuer") or []), "rueckruf": r["id"] if r else None}

    # ------------------------------------------------------------ Meldungen

    def _rueckruf(self, rid: str) -> dict[str, Any] | None:
        return next((r for r in self.daten["rueckrufe"] if r.get("id") == rid), None)

    def _person(self, pid: str) -> dict[str, Any] | None:
        return next((p for p in self.e.get("personen") or [] if p.get("id") == pid), None)

    def _protokoll(self, jetzt: datetime, person: str, kanal: str, ok: bool, text: str, rid: str = "") -> None:
        self.daten["protokoll"].insert(0, {"zeit": logik.iso(jetzt), "person": person, "kanal": kanal, "ok": ok,
                                           "text": text[:200], "rid": rid})
        del self.daten["protokoll"][60:]

    async def _ausfuehren(self, auftraege: list[dict[str, Any]], jetzt: datetime) -> None:
        for a in auftraege:
            tun = a.get("tun")
            if tun == "info":
                await self._info(a["anruf"], a.get("fuer") or [], a.get("anlass") or "", jetzt)
                continue
            r = self._rueckruf(a.get("rid") or "")
            if r is None:
                continue
            if tun == "weg":
                await self._entfernen(r)
            elif tun == "melden":
                letzte = logik.zeit(r.get("letzte")) or jetzt
                if a.get("anlass") != "nachgeholt" and jetzt - letzte > timedelta(hours=MELDEN_HOECHSTENS_STUNDEN):
                    r["gemeldet"] = logik.iso(jetzt)  # zu alt (z. B. nach langer Pause): nur in der Liste
                    r["still_uebernommen"] = True
                    continue
                await self._melden(r, a.get("anlass") or "neu", jetzt, voll=True)
            elif tun == "still":
                await self._melden(r, "wieder", jetzt, voll=False)
            elif tun == "erinnern":
                await self._melden(r, a.get("anlass") or "erinnerung", jetzt, voll=False, erinnerung=True)

    def _plattform(self, dienst: str) -> str:
        kurz = dienst.removeprefix("mobile_app_")
        for x in self.hass.config_entries.async_entries("mobile_app"):
            if slugify(str((x.data or {}).get("device_name") or "")) == kurz:
                return str((x.data or {}).get("os_name") or "")
        return ""

    def _app_daten(self, r: dict[str, Any], pid: str, dienst: str, still: bool) -> dict[str, Any]:
        tag = f"pebs_fritzbox_{r['id']}"
        icon = "mdi:voicemail" if r.get("art") == "ab" else "mdi:phone-missed"
        daten: dict[str, Any] = {"tag": tag, "group": "pebs_fritzbox", "channel": "Anrufe", "importance": "high",
                                 "priority": "high", "ttl": 0, "notification_icon": icon, "color": "#d32f2f"}
        if still:
            daten["alert_once"] = True
        if self.e.get("link"):
            daten["clickAction"] = self.e["link"]
            daten["url"] = self.e["link"]
        aktionen = []
        norm = logik.nummer_norm(r.get("norm"))
        if norm:
            ios = self._plattform(dienst).lower() == "ios"
            uri = f"tel:{norm}" if ios else f"intent:{norm}#Intent;action=android.intent.action.DIAL;scheme=tel;end"
            aktionen.append({"action": "URI", "title": "Zurückrufen", "uri": uri})
        aktionen.append({"action": f"{AKTION_PRAEFIX}|erledigt|{r['id']}|{pid}", "title": "Erledigt"})
        if len(r.get("fuer") or []) > 1:
            aktionen.append({"action": f"{AKTION_PRAEFIX}|uebernehmen|{r['id']}|{pid}", "title": "Mache ich"})
        else:
            aktionen.append({"action": f"{AKTION_PRAEFIX}|spaeter|{r['id']}|{pid}", "title": f"In {SPAETER_STUNDEN} Std."})
        daten["actions"] = aktionen
        return daten

    async def _melden(self, r: dict[str, Any], anlass: str, jetzt: datetime, voll: bool,
                      erinnerung: bool = False, nur: list[str] | None = None) -> None:
        e = self.e
        still = not voll and not erinnerung
        if still:
            if r.get("melden_ab"):
                return  # wartet auf das Ende der Ruhezeit – dann kommt eine Meldung mit allen Anrufen
        else:
            ende = logik.ruhe_ende(jetzt, e)
            if ende:
                r["melden_ab"] = logik.iso(ende)
                return
            r["melden_ab"] = None
        t = logik.meldung(r, e, anlass, jetzt)
        personen = [p for p in e.get("personen") or [] if p.get("aktiv", True) and p.get("id") in (r.get("fuer") or [])
                    and (nur is None or p["id"] in nur)]
        aufgaben: list[tuple[dict[str, Any], str, Any]] = []
        for p in personen:
            for dienst in p.get("app") or []:
                aufgaben.append((p, "app", melden.app(self.hass, dienst, t["titel"], t["app"],
                                                      self._app_daten(r, p["id"], dienst, still=still))))
            if voll and p.get("whatsapp_an") and p.get("whatsapp"):
                aufgaben.append((p, "whatsapp", melden.whatsapp(self.hass, p["whatsapp"], t["kurz"])))
            if voll and p.get("mail_an") and p.get("mail"):
                aufgaben.append((p, "mail", self._mail(p["mail"], t["betreff"], t["mail"])))
        if aufgaben:
            ergebnisse = await asyncio.gather(*(x[2] for x in aufgaben), return_exceptions=True)
            for (p, kanal, _), erg in zip(aufgaben, ergebnisse, strict=True):
                fehler = erg if isinstance(erg, str) else (f"{type(erg).__name__}: {erg}" if erg else "")
                k = r.setdefault("kanaele", {}).setdefault(p["id"], {})
                k[kanal] = fehler or "ok"
                if voll or erinnerung or fehler:
                    self._protokoll(jetzt, p.get("name") or p["id"], kanal, not fehler,
                                    fehler or t["titel"].split(" ", 1)[-1] + f": {logik.wer_text(r)}", r["id"])
        if voll or erinnerung:
            r["gemeldet"] = logik.iso(jetzt)
        if erinnerung:
            r["spaeter_bis"] = None
            if anlass == "erinnerung":
                r["erinnert"] = int(r.get("erinnert") or 0) + 1

    async def _mail(self, an: str, betreff: str, text: str) -> str:
        zugang = self._mail_zugang()
        if zugang is None:
            return "Kein E-Mail-Konto gewählt (Einstellungen → E-Mail)."
        return await self.hass.async_add_executor_job(melden.mail_senden, zugang, an, betreff, text, NAME)

    def _mail_zugang(self) -> dict[str, Any] | None:
        wert = self.e.get("mail_konto") or ""
        if not wert.startswith("imap:"):
            return None
        eintrag = self.hass.config_entries.async_get_entry(wert[5:])
        return melden.smtp_zugang(dict(eintrag.data or {})) if eintrag else None

    async def _info(self, a: dict[str, Any], fuer: list[str], anlass: str, jetzt: datetime) -> None:
        if logik.ruhe_ende(jetzt, self.e):
            return  # einmalige Infos nicht nachts – sie stehen in der Anrufliste
        t = logik.info_meldung(a, anlass, jetzt)
        for p in self.e.get("personen") or []:
            if not p.get("aktiv", True) or p.get("id") not in fuer:
                continue
            for dienst in p.get("app") or []:
                daten = {"tag": f"pebs_fritzbox_info_{a.get('schluessel')}", "group": "pebs_fritzbox",
                         "channel": "Anrufe", "notification_icon": "mdi:phone-incoming"}
                if self.e.get("link"):
                    daten["clickAction"] = self.e["link"]
                fehler = await melden.app(self.hass, dienst, t["titel"], t["app"], daten)
                if fehler:
                    self._protokoll(jetzt, p.get("name") or p["id"], "app", False, fehler)

    async def _entfernen(self, r: dict[str, Any], ausser: str = "") -> None:
        tag = f"pebs_fritzbox_{r['id']}"
        pids = set(r.get("fuer") or []) | set((r.get("kanaele") or {}).keys())
        for p in self.e.get("personen") or []:
            if p.get("id") in pids and p["id"] != ausser:
                for dienst in p.get("app") or []:
                    await melden.app_entfernen(self.hass, dienst, tag)

    # ------------------------------------------------------------ Knöpfe der App-Meldung

    @callback
    def _app_aktion(self, ereignis: Any) -> None:
        aktion = str((ereignis.data or {}).get("action") or "")
        if not aktion.startswith(AKTION_PRAEFIX + "|"):
            return
        teile = (aktion.split("|") + ["", "", "", ""])[:4]
        _, was, rid, pid = teile
        aktionen = {"erledigt": "erledigt", "uebernehmen": "uebernehmen", "spaeter": "spaeter", "immer": "immer"}
        if was not in aktionen:
            return
        self.hass.async_create_task(self._app_aktion_tun(aktionen[was], rid, pid))

    async def _app_aktion_tun(self, aktion: str, rid: str, pid: str) -> None:
        try:
            await self.rueckruf_aktion(rid, aktion, person=pid, quelle="app")
        except ServiceValidationError as err:
            _LOGGER.info("%s: Knopf in der App-Meldung: %s", NAME, err)

    # ------------------------------------------------------------ Rückruf bearbeiten

    async def rueckruf_aktion(self, rid: str, aktion: str, person: str = "", personen: list[str] | None = None,
                              stunden: float | None = None, notiz: str | None = None, quelle: str = "karte",
                              durch: str = "") -> dict[str, Any]:
        async with self._sperre:
            erg = await self._rueckruf_aktion(rid, aktion, person, personen, stunden, notiz, quelle, durch)
            self._fertig()
            return erg

    async def _rueckruf_aktion(self, rid: str, aktion: str, person: str, personen: list[str] | None,
                               stunden: float | None, notiz: str | None, quelle: str, durch: str) -> dict[str, Any]:
        jetzt = self._jetzt()
        r = self._rueckruf(rid)
        if r is None:
            raise ServiceValidationError("Diesen Rückruf gibt es nicht mehr.")
        p = self._person(person) if person else None
        wer = durch or (p.get("name") if p else "") or {"app": "App", "assistent": "peBs Assistent",
                                                       "todo": "To-do-Liste"}.get(quelle, "Karte")
        ids_aktiv = [x["id"] for x in self.e.get("personen") or [] if x.get("aktiv", True)]
        if aktion == "erledigt":
            if r.get("status") == "offen":
                logik.schliessen(r, "erledigt", jetzt, wer)
                await self._entfernen(r)
            return {"ok": True, "text": f"Rückruf an {logik.wer_text(r)} erledigt."}
        if aktion == "ignorieren":
            if r.get("status") == "offen":
                logik.schliessen(r, "ignoriert", jetzt, wer, "kein Rückruf nötig")
                await self._entfernen(r)
            return {"ok": True, "text": "Kein Rückruf nötig – aus der Liste genommen."}
        if aktion in ("wieder_oeffnen", "wiederherstellen"):
            logik.wieder_oeffnen(r)
            return {"ok": True, "text": f"Rückruf an {logik.wer_text(r)} ist wieder offen."}
        if aktion in ("uebernehmen", "immer"):
            if not p:
                raise ServiceValidationError("Wer übernimmt? (person fehlt)")
            r["fuer"] = [p["id"]]
            r["quelle"] = "hand" if aktion == "uebernehmen" else "regel"
            r["grund"] = f"Übernommen von {p['name']}." if aktion == "uebernehmen" else f"Festgelegt: Anrufe von dieser Nummer bekommt {p['name']}."
            if aktion == "immer":
                self.daten["regeln"] = logik.regel_setzen(self.daten["regeln"], r.get("norm"), [p["id"]], False,
                                                          r.get("name") or "", jetzt)
            await self._entfernen(r, ausser=p["id"])
            if quelle != "app" and r.get("status") == "offen" and p["id"] not in (r.get("kanaele") or {}):
                await self._melden(r, "neu", jetzt, voll=True, nur=[p["id"]])
            return {"ok": True, "text": f"{p['name']} ruft zurück."}
        if aktion == "zuordnen":
            neu = [x for x in (personen or []) if x in ids_aktiv]
            if not neu:
                raise ServiceValidationError("Für wen? (personen fehlt)")
            alt = set(r.get("fuer") or [])
            r["fuer"] = neu
            r["quelle"] = "hand"
            r["grund"] = f"Zugeordnet von {wer}."
            weg = alt - set(neu)
            if weg:
                tag = f"pebs_fritzbox_{r['id']}"
                for x in self.e.get("personen") or []:
                    if x.get("id") in weg:
                        for dienst in x.get("app") or []:
                            await melden.app_entfernen(self.hass, dienst, tag)
            dazu = [x for x in neu if x not in alt]
            if dazu and r.get("status") == "offen":
                await self._melden(r, "neu", jetzt, voll=True, nur=dazu)
            return {"ok": True, "text": "Zuordnung geändert."}
        if aktion == "spaeter":
            h = float(stunden or SPAETER_STUNDEN)
            r["spaeter_bis"] = logik.iso(jetzt + timedelta(hours=max(0.25, min(h, 72))))
            await self._entfernen(r)
            return {"ok": True, "text": f"Erinnerung in {h:g} Std."}
        if aktion == "sperren":
            self.daten["regeln"] = logik.regel_setzen(self.daten["regeln"], r.get("norm"), None, True,
                                                      r.get("name") or "", jetzt)
            if r.get("status") == "offen":
                logik.schliessen(r, "ignoriert", jetzt, wer, "Nummer wird nicht mehr gemeldet")
                await self._entfernen(r)
            return {"ok": True, "text": f"{logik.wer_text(r)} wird nicht mehr gemeldet."}
        if aktion == "box_sperren":
            return await self._box_sperren(r.get("norm"), r.get("name") or "", wer)
        if aktion == "notiz":
            r["notiz"] = logik.text(notiz, 300)
            return {"ok": True, "text": "Notiz gespeichert."}
        raise ServiceValidationError(f"Unbekannte Aktion „{aktion}“.")

    # ------------------------------------------------------------ Dienste

    async def async_dienst(self, name: str, d: dict[str, Any]) -> dict[str, Any] | None:
        if name == DIENST_DATEN:
            return self.ansicht
        if name == DIENST_AKTUALISIEREN:
            await self.abrufen(stammdaten=logik.ja(d.get("stammdaten", True)))
            return {"status": self.ansicht.get("status")}
        if name == DIENST_EINSTELLUNGEN:
            return await self._einstellungen(d)
        if name == DIENST_RUECKRUF:
            return await self.rueckruf_aktion(str(d.get("id") or ""), str(d.get("aktion") or ""),
                                              person=str(d.get("person") or ""), personen=d.get("personen"),
                                              stunden=d.get("stunden"), notiz=d.get("notiz"),
                                              quelle=str(d.get("quelle") or "karte"))
        if name == DIENST_REGEL:
            return await self._regel(d)
        if name == DIENST_TEST:
            return await self._test(d)
        if name == DIENST_WAEHLEN:
            return await self._waehlen(d)
        if name == DIENST_ASSISTENT_OFFEN:
            return self._assistent_offen(d)
        if name == DIENST_ASSISTENT_ENTSCHEIDEN:
            return await self._assistent_entscheiden(d)
        if name == DIENST_AB:
            return await self._ab_dienst(d)
        if name == DIENST_SPERRLISTE:
            return await self._sperrliste_dienst(d)
        if name == DIENST_EINTRAG_ERLEDIGT:
            ziele = d.get("ziele") if isinstance(d.get("ziele"), list) else []
            return await self.eintrag_erledigt(str(d.get("ziel") or "")[:160], str(d.get("auftrag") or "")[:40],
                                               str(d.get("grund") or "")[:500], logik.ja(d.get("rueckgaengig", False)),
                                               [str(z)[:160] for z in ziele[:20]])
        raise ServiceValidationError(f"Unbekannter Dienst {name}")

    async def eintrag_erledigt(self, ziel: str, auftrag: str = "", grund: str = "", rueckgaengig: bool = False,
                               ziele: list[str] | None = None) -> dict[str, Any]:
        """Für den peBs Assistenten (Dienst ``eintrag_erledigt``, ab 1.7.0): Claude hakt einen Rückruf ab, weil du in
        der Rückfrage („Claude fragen“ unter dem Anruf) gesagt hast, dass er erledigt oder nicht nötig ist.
        rueckgaengig: die damals abgehakten (ziele) wieder öffnen – nur, solange sie noch so stehen, wie Claude sie
        abgehakt hat. Antwort {ok, text, ziele}."""
        async with self._sperre:
            erg = self._eintrag_erledigt(ziel, auftrag, grund, rueckgaengig, ziele or [ziel])
            if erg.pop("weg", None):
                await self._entfernen(erg.pop("r"))
            erg.pop("r", None)
            self._fertig()
            return erg

    def _eintrag_erledigt(self, ziel: str, auftrag: str, grund: str, rueckgaengig: bool,
                          ziele: list[str]) -> dict[str, Any]:
        if not ziel.startswith("rueckruf:"):
            return {"ok": False, "ziele": [], "text": f"Diesen Eintrag gibt es in {NAME} nicht zum Abhaken."}
        r = self._rueckruf(ziel.split(":", 1)[1])
        wer = logik.wer_text(r) if r else "Unbekannt"
        if rueckgaengig:
            zurueck = []
            for z in dict.fromkeys(ziele):
                x = self._rueckruf(str(z).split(":", 1)[1]) if str(z).startswith("rueckruf:") else None
                if x and x.get("status") == "erledigt" and x.get("erledigt_von") == "claude" and (
                        not auftrag or x.get("erledigt_auftrag") == auftrag):
                    logik.wieder_oeffnen(x)
                    zurueck.append(z)
            if not zurueck:
                return {"ok": False, "ziele": [],
                        "text": f"Der Rückruf an {wer} wurde inzwischen von Hand geändert – nichts zurückgenommen."}
            return {"ok": True, "ziele": zurueck, "text": f"Rückruf an {wer} steht wieder offen."}
        if r is None:
            return {"ok": False, "ziele": [], "text": "Diesen Rückruf gibt es nicht mehr."}
        if r.get("status") != "offen":
            stand = logik.STATUS_TEXT.get(r.get("status") or "", r.get("status") or "")
            return {"ok": True, "ziele": [], "text": f"Rückruf an {wer} war schon „{stand}“."}
        text = f"Von Claude abgehakt – deine Antwort: {grund}" if grund else "Von Claude abgehakt"
        logik.schliessen(r, "erledigt", self._jetzt(), "Claude", text[:300], von="claude", auftrag=auftrag)
        return {"ok": True, "ziele": [ziel], "text": f"Rückruf an {wer} als erledigt markiert.", "weg": True, "r": r}

    async def _einstellungen(self, d: dict[str, Any]) -> dict[str, Any]:
        async with self._sperre:
            neu, fehler = logik.einstellungen_pruefen(d, self.e)
            if fehler:
                raise ServiceValidationError(" ".join(fehler))
            alt = self.e
            self.daten["einstellungen"] = neu
            self._ohne_person_zuordnen()
            neue_box = neu.get("fritz_eintrag") != alt.get("fritz_eintrag")
            if neue_box:
                self.zugang = None
            if neu.get("monitor") != alt.get("monitor"):
                self._monitor_pruefen()
            self._fertig()
        if neue_box:
            self.hass.async_create_task(self.abrufen(stammdaten=True))
        return {"ok": True, "einstellungen": self.e}

    def _ohne_person_zuordnen(self) -> None:
        """Offene Rückrufe, die noch niemandem gehören (z. B. vor dem Eintragen der Personen übernommen), still
        zuordnen – ohne Meldung."""
        idx = self.daten.get("tb_index") or {}
        tb_namen = {str(b["id"]): b["name"] for b in self.daten.get("telefonbuecher") or []}
        aktiv = {p["id"] for p in self.e.get("personen") or [] if p.get("aktiv", True)}
        for r in logik.offene(self.daten["rueckrufe"]):
            if set(r.get("fuer") or []) & aktiv:
                continue
            a = {"norm": r.get("norm"), "eigene": r.get("eigene"), "name": r.get("name"), "art": r.get("art")}
            zu = logik.zuordnen(a, self.e, self.daten["regeln"], idx, tb_namen, self.daten["verlauf"])
            r["fuer"], r["quelle"], r["grund"] = zu["fuer"], zu["quelle"], zu["grund"]

    async def _regel(self, d: dict[str, Any]) -> dict[str, Any]:
        async with self._sperre:
            jetzt = self._jetzt()
            nummer = d.get("nummer")
            if not logik.nummer_norm(nummer):
                raise ServiceValidationError("Welche Nummer? (nummer fehlt)")
            ids = {p["id"] for p in self.e.get("personen") or []}
            personen = [x for x in (d.get("personen") or []) if x in ids]
            ignorieren = logik.ja(d.get("ignorieren"))
            self.daten["regeln"] = logik.regel_setzen(self.daten["regeln"], nummer, personen, ignorieren,
                                                      str(d.get("name") or ""), jetzt)
            for r in logik.offene(self.daten["rueckrufe"]):
                if logik.gleiche_nummer(r.get("norm"), nummer):
                    if ignorieren:
                        logik.schliessen(r, "ignoriert", jetzt, "Regel", "Nummer wird nicht mehr gemeldet")
                        await self._entfernen(r)
                    elif personen and personen != r.get("fuer"):
                        alt = set(r.get("fuer") or [])
                        r["fuer"] = personen
                        r["quelle"] = "regel"
                        r["grund"] = (f"Festgelegt: Anrufe von dieser Nummer bekommt "
                                      f"{logik.namen_text(logik.person_namen(self.e, personen))}.")
                        dazu = [x for x in personen if x not in alt]
                        if dazu:
                            await self._melden(r, "neu", jetzt, voll=True, nur=dazu)
            self._fertig()
            return {"ok": True, "regeln": len(self.daten["regeln"])}

    async def _test(self, d: dict[str, Any]) -> dict[str, Any]:
        p = self._person(str(d.get("person") or ""))
        if p is None:
            raise ServiceValidationError("Welche Person? (person fehlt oder unbekannt)")
        kanal = str(d.get("kanal") or "alle")
        jetzt = self._jetzt()
        probe = {"id": "test", "norm": "01701234567", "name": "Testanruf", "art": "verpasst", "anzahl": 1,
                 "letzte": logik.iso(jetzt), "erste": logik.iso(jetzt), "fuer": [p["id"]], "eigene": "",
                 "grund": "Nur ein Test aus peBs FRITZ!Box-Infos."}
        t = logik.meldung(probe, self.e, "neu", jetzt)
        erg: dict[str, str] = {}
        if kanal in ("app", "alle"):
            for dienst in p.get("app") or []:
                daten = {"tag": "pebs_fritzbox_test", "group": "pebs_fritzbox", "channel": "Anrufe",
                         "notification_icon": "mdi:phone-missed"}
                erg[f"app:{dienst}"] = await melden.app(self.hass, dienst, t["titel"] + " (Test)", t["app"], daten) or "ok"
            if not p.get("app"):
                erg["app"] = "Kein Gerät gewählt."
        if kanal in ("whatsapp", "alle"):
            erg["whatsapp"] = (await melden.whatsapp(self.hass, p["whatsapp"], "Test: " + t["kurz"]) or "ok") if p.get(
                "whatsapp") else "Keine WhatsApp-Nummer eingetragen."
        if kanal in ("mail", "alle"):
            erg["mail"] = (await self._mail(p["mail"], t["betreff"] + " (Test)", t["mail"]) or "ok") if p.get(
                "mail") else "Keine E-Mail-Adresse eingetragen."
        for k, v in erg.items():
            self._protokoll(jetzt, p.get("name") or p["id"], k.split(":")[0], v == "ok", "Test" if v == "ok" else v)
        self._fertig()
        return {"ok": all(v == "ok" for v in erg.values()), "ergebnisse": erg}

    async def _waehlen(self, d: dict[str, Any]) -> dict[str, Any]:
        nummer = logik.nummer_norm(d.get("nummer"))
        if not nummer:
            raise ServiceValidationError("Welche Nummer? (nummer fehlt)")
        zugang = self.zugang or await self._zugang()
        if zugang is None:
            raise ServiceValidationError("Keine Verbindung zur FRITZ!Box.")
        try:
            await self.hass.async_add_executor_job(zugang.waehlen, nummer)
        except FritzFehler as err:
            raise ServiceValidationError(f"Wählhilfe: {err} – in der FRITZ!Box unter Telefonie → Anrufe → Wählhilfe "
                                         f"einschalten und ein Telefon wählen.") from err
        return {"ok": True, "text": f"Die FRITZ!Box ruft jetzt dein Telefon an und wählt dann {logik.nummer_anzeige(nummer)}."}

    def _assistent_offen(self, d: dict[str, Any]) -> dict[str, Any]:
        aus: dict[str, Any] = {"ok": True, "name": NAME}
        if not self.e.get("assistent", True):
            aus["gruppen"] = []
            aus["anzahl"] = {"rueckrufe": 0}
            return aus
        gruppe = logik.assistent_gruppe(self.daten, self._jetzt(), logik.ja(d.get("mit_verworfen")))
        zu_ab = self._ab_zu_anrufen()
        for eintrag in [*gruppe["eintraege"], *(gruppe.get("verworfen") or [])]:
            r = self._rueckruf(eintrag["id"]) or {}
            m = next((zu_ab[k] for k in reversed(r.get("anrufe") or []) if k in zu_ab), None)
            if m:
                eintrag["datei"] = f"{AB_URL}/{m['tam']}/{m['index']}"
                eintrag["datei_text"] = "Nachricht anhören"
                eintrag["datei_icon"] = "mdi:play-circle-outline"
        ab = logik.ab_gruppe((self.ansicht.get("ab") or {}).get("nachrichten") or [], self._jetzt(),
                             bool(self.e.get("ab_text", True)))
        aus["anzahl"] = {"rueckrufe": len(gruppe["eintraege"]), "ab": len(ab["eintraege"])}
        if not logik.ja(d.get("nur_anzahl")):
            aus["gruppen"] = [gruppe, ab]  # „ab“ steht im Assistenten trotzdem ganz oben (oben: true, ab Assistent 1.111.0)
        return aus

    async def _assistent_ab(self, d: dict[str, Any]) -> dict[str, Any]:
        """Nachricht auf dem Anrufbeantworter aus dem peBs Assistent: löschen, als gehört oder neu markieren."""
        aktion = str(d.get("aktion") or "")
        if aktion not in ("loeschen", "gelesen", "neu"):
            return {"ok": False, "fehler": f"Unbekannte Aktion „{aktion}“."}
        kennung, _, zeit_n = str(d.get("id") or "").partition("|")
        m = next((x for x in self.ab["nachrichten"] if x["schluessel"] == kennung and (x.get("zeit") or "") == zeit_n), None)
        if m is None:  # inzwischen gelöscht oder die Nummer gehört jetzt einer anderen Nachricht
            return {"ok": False, "fehler": "Diese Nachricht liegt nicht mehr in der FRITZ!Box."}
        try:
            return await self._ab_dienst({"aktion": "ungelesen" if aktion == "neu" else aktion, "tam": m["tam"], "index": m["index"]})
        except ServiceValidationError as err:
            return {"ok": False, "fehler": str(err)}

    async def _assistent_entscheiden(self, d: dict[str, Any]) -> dict[str, Any]:
        if str(d.get("gruppe") or "") == "ab":
            return await self._assistent_ab(d)
        if str(d.get("gruppe") or "rueckrufe") != "rueckrufe":
            return {"ok": False, "fehler": f"Unbekannte Gruppe „{d.get('gruppe')}“."}
        aktion = str(d.get("aktion") or "")
        person = ""
        if aktion.startswith("person:"):
            person, aktion = aktion.split(":", 1)[1], "uebernehmen"
        if aktion not in ("erledigt", "uebernehmen", "spaeter", "ignorieren", "sperren", "box_sperren",
                          "wiederherstellen"):
            return {"ok": False, "fehler": f"Unbekannte Aktion „{aktion}“."}
        try:
            return await self.rueckruf_aktion(str(d.get("id") or ""), aktion, person=person, quelle="assistent")
        except ServiceValidationError as err:
            return {"ok": False, "fehler": str(err)}

    # ------------------------------------------------------------ Ansicht für Karte, Sensoren und To-do-Liste

    def _rueckruf_ansicht(self, r: dict[str, Any], idx: dict[str, Any], tb_namen: dict[str, str],
                          jetzt: datetime) -> dict[str, Any]:
        norm = r.get("norm") or ""
        tb = logik.im_telefonbuch(idx, norm)
        return {
            **r,
            "wer": logik.wer_text(r),
            "anzeige": logik.nummer_anzeige(norm),
            "nummer_art": logik.NUMMER_ARTEN.get(logik.nummer_art(norm), ""),
            "tel": logik.tel_link(norm),
            "fuer_namen": logik.person_namen(self.e, r.get("fuer") or []),
            "quelle_text": logik.ZUORDNUNG_QUELLEN.get(r.get("quelle") or "", ""),
            "eigene_anzeige": logik.nummer_anzeige(r.get("eigene")),
            "telefonbuch": [tb_namen.get(b, f"Telefonbuch {b}") for b, _ in tb],
            "regel": self._regel_ansicht(logik.regel_finden(self.daten["regeln"], norm)) if norm else None,
            "status_text": logik.STATUS_TEXT.get(r.get("status") or "", ""),
        }

    def _regel_ansicht(self, regel: dict[str, Any] | None) -> dict[str, Any] | None:
        if not regel:
            return None
        return {**regel, "anzeige": logik.nummer_anzeige(regel.get("nummer")),
                "personen_namen": logik.person_namen(self.e, regel.get("personen") or [])}

    def _anruf_ansicht(self, a: dict[str, Any], idx: dict[str, Any], tb_namen: dict[str, str],
                       rueckrufe: dict[str, str], zu_ab: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
        norm = a.get("norm") or ""
        zu = None
        if a.get("art") != "ausgehend":
            z = logik.zuordnen(a, self.e, self.daten["regeln"], idx, tb_namen, self.daten["verlauf"])
            zu = {"fuer": z["fuer"], "namen": logik.person_namen(self.e, z["fuer"]), "grund": z["grund"],
                  "quelle": z["quelle"], "ignorieren": bool(z.get("ignorieren"))}
        tb = logik.im_telefonbuch(idx, norm)
        m = (zu_ab or {}).get(a.get("schluessel") or "")
        return {**a, "anzeige": logik.nummer_anzeige(norm), "eigene_anzeige": logik.nummer_anzeige(a.get("eigene")),
                "ab_nachricht": {"tam": m["tam"], "index": m["index"], "neu": m["neu"],
                                 "url": f"{AB_URL}/{m['tam']}/{m['index']}"} if m else None,
                "art_text": logik.ARTEN.get(a.get("art") or "", ""),
                "nummer_art": logik.NUMMER_ARTEN.get(logik.nummer_art(norm), ""), "tel": logik.tel_link(norm),
                "gesperrt": bool(logik.sperre_finden(self.daten.get("sperrliste") or [], norm)),
                "sperrbar": not logik.sperrbar(norm, self.daten.get("eigene_nummern") or []),
                "zuordnung": zu, "rueckruf": rueckrufe.get(a.get("schluessel") or ""),
                "telefonbuch": [tb_namen.get(b, f"Telefonbuch {b}") for b, _ in tb]}

    def _app_dienste(self) -> list[dict[str, str]]:
        namen: dict[str, str] = {}
        try:
            geraete = dr.async_get(self.hass)
            for x in self.hass.config_entries.async_entries("mobile_app"):
                gname = str((x.data or {}).get("device_name") or "")
                if not gname:
                    continue
                anzeige = gname
                for g in dr.async_entries_for_config_entry(geraete, x.entry_id):
                    anzeige = g.name_by_user or g.name or gname
                    break
                namen["mobile_app_" + slugify(gname)] = anzeige
        except Exception:  # noqa: BLE001 – Namen sind nur eine Hilfe
            pass
        dienste = sorted(d for d in (self.hass.services.async_services_for_domain("notify") or {})
                         if d.startswith("mobile_app_"))
        return [{"dienst": d, "name": namen.get(d) or d.removeprefix("mobile_app_")} for d in dienste]

    def _personen_ha(self) -> list[dict[str, Any]]:
        aus = []
        try:
            register = er.async_get(self.hass)
        except Exception:  # noqa: BLE001
            register = None
        for s in self.hass.states.async_all("person"):
            vorschlag = []
            for tracker in s.attributes.get("device_trackers") or []:
                eintrag = register.async_get(tracker) if register else None
                if not eintrag or eintrag.platform != "mobile_app" or not eintrag.config_entry_id:
                    continue
                ce = self.hass.config_entries.async_get_entry(eintrag.config_entry_id)
                gname = str(((ce.data if ce else None) or {}).get("device_name") or "")
                dienst = "mobile_app_" + slugify(gname) if gname else ""
                if dienst and self.hass.services.has_service("notify", dienst):
                    vorschlag.append(dienst)
            aus.append({"entity_id": s.entity_id, "name": s.attributes.get("friendly_name") or s.entity_id,
                        "app_vorschlag": vorschlag})
        return aus

    def _whatsapp_ziele(self) -> list[dict[str, str]]:
        aus = []
        for x in self.hass.config_entries.async_entries("wa_bridge"):
            for ziel in (x.options or {}).get("targets") or []:
                if isinstance(ziel, dict) and ziel.get("number"):
                    aus.append({"name": str(ziel.get("name") or ""), "nummer": str(ziel["number"])})
        return aus

    def _ansicht_bauen(self) -> None:
        jetzt = self._jetzt()
        d = self.daten
        e = self.e
        idx = d.get("tb_index") or {}
        tb_namen = {str(b["id"]): b["name"] for b in d.get("telefonbuecher") or []}
        offen = sorted(logik.offene(d["rueckrufe"]), key=lambda r: r.get("letzte") or "", reverse=True)
        grenze = logik.iso(jetzt - timedelta(days=ANSICHT_ANRUFE_TAGE)) or ""
        erledigt = sorted([r for r in d["rueckrufe"] if r.get("status") != "offen" and (r.get("erledigt") or "") >= grenze],
                          key=lambda r: r.get("erledigt") or "", reverse=True)[:60]
        zu_rueckruf = {k: r["id"] for r in d["rueckrufe"] for k in r.get("anrufe") or []}
        zu_ab = self._ab_zu_anrufen()
        anrufe = [self._anruf_ansicht(a, idx, tb_namen, zu_rueckruf, zu_ab) for a in d["anrufe"]
                  if (a.get("zeit") or "") >= grenze][:300]
        status_rr = {r["id"]: r.get("status") for r in d["rueckrufe"]}
        ab_nachrichten = []
        anruf_zu_ab = {id(m): k for k, m in zu_ab.items()}
        for m in self.ab["nachrichten"]:
            k = anruf_zu_ab.get(id(m))
            rid = zu_rueckruf.get(k or "")
            z = logik.zuordnen({"art": "ab", "norm": m.get("norm"), "eigene": m.get("eigene"), "name": m.get("name")},
                               e, d["regeln"], idx, tb_namen, d["verlauf"])
            tb_m = logik.im_telefonbuch(idx, m.get("norm"))
            name = m.get("name") or (tb_m[0][1] if tb_m else "")
            ab_nachrichten.append({**m, "anzeige": logik.nummer_anzeige(m.get("norm")),
                                   "wer": logik.wer_text({"name": name, "norm": m.get("norm")}),
                                   "name": name, "eigene_anzeige": logik.nummer_anzeige(m.get("eigene")),
                                   "tel": logik.tel_link(m.get("norm")),
                                   "url": f"{AB_URL}/{m['tam']}/{m['index']}",
                                   "fuer_namen": logik.person_namen(e, z["fuer"]), "anruf": k,
                                   "rueckruf": rid, "rueckruf_status": status_rr.get(rid or ""),
                                   **logik.ab_text_anzeige((d.get("ab_texte") or {}).get(logik.ab_text_schluessel(m)),
                                                           bool(e.get("ab_text", True)))})
        heute = jetzt.date().isoformat()
        fritz = self.status.get("fritz") or {}
        self.ansicht = {
            "version": VERSION,
            "zeit": logik.iso(jetzt),
            "status": {
                "fritz": {**fritz, "eintrag": self.eintrag_titel, "host": self.zugang.host if self.zugang else "",
                          "modell": self.status.get("modell"), "firmware": self.status.get("firmware")},
                "telefonbuch": self.status.get("telefonbuch") or {},
                "nummern": self.status.get("nummern") or {},
                "sperrliste": self.status.get("sperrliste") or {},
                "monitor": {"an": bool(e.get("monitor")), **self.monitor_stand},
                "letzter_abruf": d.get("letzter_abruf"),
                "naechster_abruf": logik.iso(self._naechster_abruf),
                "basis": d.get("basis"),
                "ruhe_bis": logik.iso(logik.ruhe_ende(jetzt, e)),
            },
            "klingelt": self.klingelt,
            "offen": [self._rueckruf_ansicht(r, idx, tb_namen, jetzt) for r in offen],
            "erledigt": [self._rueckruf_ansicht(r, idx, tb_namen, jetzt) for r in erledigt],
            "anrufe": anrufe,
            "zaehler": {"offen": len(offen), "heute": sum(1 for a in anrufe if (a.get("zeit") or "")[:10] == heute),
                        "verpasst_heute": sum(1 for a in anrufe if (a.get("zeit") or "")[:10] == heute
                                              and a.get("art") in logik.MELDE_ARTEN)},
            "einstellungen": e,
            "sperrliste": self._sperrliste_ansicht(),
            "regeln": [self._regel_ansicht(r) for r in d["regeln"]],
            "personen_ha": self._personen_ha(),
            "app_dienste": self._app_dienste(),
            "whatsapp": {"weg": melden.whatsapp_weg(self.hass), "ziele": self._whatsapp_ziele()},
            "mail_konten": [{"wert": f"imap:{x.entry_id}", "name": str(x.title or (x.data or {}).get("username") or "")}
                            for x in self.hass.config_entries.async_entries(IMAP_DOMAIN)],
            "fritz_eintraege": [{"entry_id": x.entry_id, "titel": str(x.title or ""), "host": str(x.data.get("host"))}
                                for x in self.fritz_eintraege()],
            "eigene_nummern": [{**n, "anzeige": logik.nummer_anzeige(n["nummer"])} for n in d.get("eigene_nummern") or []],
            "telefonbuecher": d.get("telefonbuecher") or [],
            "geraete": d.get("geraete") or [],
            "protokoll": d.get("protokoll") or [],
            "assistent_da": self.hass.services.has_service(ASSISTENT_DOMAIN, "frage"),
            "ab": {"tams": self.ab["tams"], "nachrichten": ab_nachrichten, "zeit": self.ab["zeit"],
                   "fehler": self.ab["fehler"], "format": self.ab["format"],
                   "neu": sum(1 for m in ab_nachrichten if m.get("neu"))},
        }
