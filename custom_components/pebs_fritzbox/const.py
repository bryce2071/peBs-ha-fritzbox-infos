"""Konstanten für peBs FRITZ!Box-Infos."""

from __future__ import annotations

DOMAIN = "pebs_fritzbox"
NAME = "peBs FRITZ!Box-Infos"
VERSION = "1.15.1"

SPEICHER_SCHLUESSEL = "pebs_fritzbox.daten"
SPEICHER_VERSION = 1

STATIC_URL = "/pebs_fritzbox_dateien"
KARTE_DATEI = "pebs-fritzbox-karte.js"
KARTE_URL = f"{STATIC_URL}/{KARTE_DATEI}?v={VERSION}"

SIGNAL_NEU = f"{DOMAIN}_neu"
WS_DATEN = f"{DOMAIN}/daten"
WS_ABO = f"{DOMAIN}/abonnieren"

EREIGNIS_ANRUF = f"{DOMAIN}_anruf"  # jeder neue Eintrag der Anrufliste
EREIGNIS_KLINGELT = f"{DOMAIN}_klingelt"  # Anrufmonitor: es klingelt gerade
EREIGNIS_APP = "mobile_app_notification_action"
AKTION_PRAEFIX = "PEBS_FRITZBOX"  # Knöpfe in der App-Meldung: PEBS_FRITZBOX|aktion|rückruf|person

# Dienste
DIENST_AKTUALISIEREN = "aktualisieren"
DIENST_DATEN = "daten"
DIENST_EINSTELLUNGEN = "einstellungen"
DIENST_RUECKRUF = "rueckruf"
DIENST_REGEL = "regel"
DIENST_TEST = "test"
DIENST_WAEHLEN = "waehlen"
DIENST_ASSISTENT_OFFEN = "assistent_offen"
DIENST_ASSISTENT_ENTSCHEIDEN = "assistent_entscheiden"
DIENST_AB = "anrufbeantworter"
DIENST_EINTRAG_ERLEDIGT = "eintrag_erledigt"  # ab 1.7.0: Claude hakt einen Rückruf ab (ruft der Assistent auf)
DIENST_SPERRLISTE = "sperrliste"  # ab 1.9.0: Rufsperren der FRITZ!Box lesen, sperren, entsperren
NUR_ANTWORT = {DIENST_DATEN, DIENST_ASSISTENT_OFFEN}
NUR_ADMIN = {DIENST_EINSTELLUNGEN, DIENST_TEST}

# Integrationen, deren Zugang mitbenutzt wird
FRITZ_DOMAIN = "fritz"  # FRITZ!Box Tools: Host, Benutzer, Kennwort
IMAP_DOMAIN = "imap"  # E-Mail-Versand mit dem Konto einer IMAP-Integration
ASSISTENT_DOMAIN = "pebs_assistent"

# Zeiten (Sekunden)
TAKT = 30  # so oft prüft der Kern, was fällig ist
ABFRAGE_MIT_MONITOR = 300  # mit Anrufmonitor reicht ein Abruf alle 5 Minuten als Sicherheitsnetz
NACH_AUFLEGEN_S = 4  # so lange nach dem Auflegen wird die Anrufliste geholt
STAMMDATEN_ABSTAND = 6 * 3600  # Telefonbücher und eigene Nummern
FEHLER_ABSTAND = 120
MONITOR_NEUVERSUCH = 300
ANRUFLISTE_ANZAHL = 60
ANRUFLISTE_NACH_PAUSE = 150  # nach einer Pause (Neustart nach Stunden) mehr Einträge holen
SPAETER_STUNDEN = 2  # „Später erinnern“
AB_ABSTAND = 10 * 60  # Nachrichtenliste der Anrufbeantworter (sonst nach jedem Anruf beim AB)
AB_URL = "/api/pebs_fritzbox/ab"  # Aufnahme: /api/pebs_fritzbox/ab/<tam>/<nachricht> (mit Anmeldung bzw. signiert)
