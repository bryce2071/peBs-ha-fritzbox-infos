# peBs FRITZ!Box-Infos

Home-Assistant-Integration: holt die **Anrufliste deiner FRITZ!Box** und erinnert **die passende Person** an
verpasste Anrufe – per **Home-Assistant-App** (mit Knöpfen *Zurückrufen*, *Erledigt*, *Mache ich*), **WhatsApp**,
**E-Mail** und im **peBs Assistent** unter „Zu entscheiden“. Lässt sich nicht ableiten, für wen der Anruf war, bekommen
es beide (bzw. alle mit Haken bei „bekommt Unklares“).

> **Start von Home Assistant (ab 1.8.1):** Neu geholt wird erst, wenn Home Assistant fertig gestartet ist – so hält das
> Einlesen den Start nicht auf. Ein paar Minuten danach ist alles aktuell.

## Was sie kann

- **Rückrufe**: Jeder verpasste Anruf (und auf Wunsch jeder beim Anrufbeantworter oder abgewiesene) wird ein offener
  Rückruf – mit Anzahl der Anrufe, ob jemand auf den AB gesprochen hat, für wen und warum. Ruft dieselbe Nummer
  innerhalb von 30 Minuten wieder an, wird nur die App-Meldung still ersetzt („2 verpasste Anrufe“).
- **Zuordnung zur passenden Person** – der Reihe nach, das Erste, das passt, gilt:
  1. festgelegt für diese Nummer („immer an …“ bzw. „nie melden“),
  2. die angerufene eigene Rufnummer, wenn sie nur einer Person gehört,
  3. ein Stichwort der Person im Namen des Anrufers (z. B. „Arbeit Anna“, „Annas Eltern“),
  4. frühere Gespräche mit dieser Nummer auf dem Telefon (Mobilteil) einer Person,
  5. ein Telefonbuch der FRITZ!Box, das einer Person gehört – wenn der Anrufer nicht auch in einem gemeinsamen steht,
  6. sonst an alle mit „bekommt Unklares“.
- **Meldungen**: App-Meldung mit *Zurückrufen* (öffnet die Telefon-App), *Erledigt* und *Mache ich* (bei „an beide“:
  wer tippt, übernimmt – beim anderen verschwindet die Meldung) bzw. *In 2 Std.*; WhatsApp über die Integration
  WhatsApp Bridge; E-Mail mit dem Konto einer IMAP-Integration (z. B. Gmail mit App-Passwort).
- **Ruhezeit** (Standard 22–7 Uhr): Meldungen kommen danach, mit allen Anrufen der Nacht.
- **Erinnerung**: ist ein Rückruf nach 3 Stunden (einstellbar) noch offen, kommt eine Erinnerung aufs Handy.
- **Von selbst erledigt**: Wird über die FRITZ!Box zurückgerufen und jemand geht ran – oder ruft die Nummer wieder an und
  jemand nimmt ab –, ist der Rückruf erledigt und die Meldungen verschwinden.
- **Anrufmonitor**: Mit eingeschaltetem Anrufmonitor (an einem Telefon `#96*5*` wählen) kommt die Meldung Sekunden nach
  dem Auflegen; dazu das Ereignis `pebs_fritzbox_klingelt`, solange es klingelt. Ohne ihn wird die Anrufliste
  regelmäßig geholt (Standard jede Minute).
- **Über die FRITZ!Box wählen** (Wählhilfe): die Box klingelt dein Telefon an und wählt nach dem Abnehmen.
- **Nachricht als Text** (ab 1.11.0): Was auf den Anrufbeantworter gesprochen wurde, steht als Text unter der
  Nachricht – mitgeschrieben von der Spracherkennung von Home Assistant (z. B. Home Assistant Cloud; die Aufnahme geht
  dafür an diesen Dienst, abschaltbar in den Einstellungen). Im peBs Assistent (ab 1.111.0) stehen die Nachrichten
  damit ganz oben: Text lesen, anhören, in der FRITZ!Box löschen.
- **Anrufbeantworter – mit oder ohne Nachricht** (ab 1.10.1): Geht der Anrufbeantworter ran und der Anrufer legt bei
  der Ansage auf, steht am Anruf „keine Nachricht hinterlassen“ – als Nachricht zählt nur, was wirklich als Aufnahme
  in der FRITZ!Box liegt (die FRITZ!Box schreibt auch ohne Aufnahme „1 Min.“).
- **Anrufbeantworter**: Nachrichten der FRITZ!Box in Home Assistant **anhören** (die Aufnahme wird erst beim Abspielen
  geholt, für den Browser in WAV umgewandelt und nicht gespeichert), als gehört oder neu markieren und **in der
  FRITZ!Box löschen** – einzeln oder alle abgehörten. Beim Anhören wird die Nachricht auch in der Box als gehört
  markiert. Bei einem Rückruf mit Nachricht gibt es „Nachricht anhören“ auch im peBs Assistent.
- **Sperrliste** (ab 1.9.0): Nummern auf die Rufsperren der FRITZ!Box setzen und wieder freigeben – am Anruf, beim
  Rückruf im peBs Assistent oder von Hand. Bei gesperrten Nummern klingelt es nicht mehr.
- **peBs Assistent**: offene Rückrufe stehen dort unter „Zu entscheiden“ (Erledigt, Übernimmt …, Später, kein Rückruf
  nötig, nie mehr melden, Nachricht anhören) – über die Dienste `assistent_offen` und `assistent_entscheiden`. Dort
  werden Rückrufe bearbeitet; die Karte springt mit „… Rückrufe offen“ hin.

## Karte

`type: custom:pebs-fritzbox-karte` (wird automatisch geladen, keine Ressource nötig) mit den Reitern

- **Anrufliste** – alle Anrufe der letzten 14 Tage mit Filter und Suche, je Anruf wer die Meldung bekommt und warum,
  „immer an …“ bzw. „nie melden“ für die Nummer und bei Anrufen mit Nachricht *Nachricht anhören*.
- **Anrufbeantworter** – Nachrichten der FRITZ!Box mit *Anhören* (Spieler oben im Reiter), *Als gehört/neu markieren*,
  *Löschen* (in der FRITZ!Box) und *Alle abgehörten löschen*.
- **Sperrliste** – die Rufsperren für ankommende Anrufe mit *Aufheben*, dazu ein Feld zum Sperren einer Nummer. Bei einem
  gesperrten Anruf klappt „Sperrliste zeigen“ sie gleich in der Anrufliste auf (ab 1.16.0).
- **Einstellungen** (seit 1.12.0 hinter dem Zahnrad oben rechts über der Karte, kein Reiter mehr; Erklärungen hinter dem Fragezeichen links daneben; seit 1.13.0 dort Überschriften als durchgehender Balken (seit 1.13.2 deutlich dunkler), jede aufklappbare Zeile mit Doppelpfeil, auf ganzer Breite antippbar und unten mit „Zuklappen“) – Personen mit ihren Kanälen und Testmeldung, Zuordnung (eigene Rufnummern, Telefonbücher, Telefone,
  festgelegte Nummern), was gemeldet wird, Erinnerung und Ruhezeit, Verbindung, zuletzt gesendete Meldungen.

Offene Rückrufe zeigt die Karte nicht selbst: oben führt der Knopf „… Rückrufe offen“ in den peBs Assistent
(„Zu entscheiden“, nur die Rückrufe). Ohne den Assistenten öffnet er die Adresse aus *Einstellungen → Link*.

Optionen: `tab` (`anrufe` | `ab` | `sperrliste` | `einstellungen`), `titel`. Jeder Reiter hat unten zugeklappte Erklärungen.

## Einrichtung

1. Voraussetzung: die Integration **FRITZ!Box Tools** – deren Zugang (Adresse, Benutzer, Kennwort) wird mitbenutzt.
   Der Benutzer braucht das Recht „Sprachnachrichten, Faxnachrichten, FRITZ!App Fon und Anrufliste“.
2. Im Marketplace dieses Repository als benutzerdefiniertes Repository (Integration) hinzufügen und herunterladen,
   Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **peBs FRITZ!Box-Infos** (nichts einzugeben).
4. Die Karte auf ein Dashboard legen und über das Zahnrad oben rechts (*Einstellungen*) festlegen, wer Meldungen bekommt und wie.

Beim ersten Abruf werden verpasste Anrufe der letzten 24 Stunden ohne Meldung übernommen.

## Entitäten, Ereignisse, Dienste

- `sensor.pebs_fritzbox_offene_rueckrufe` (Anzahl, Attribut `rueckrufe`), `sensor.pebs_fritzbox_letzter_anruf`
- `todo.pebs_fritzbox_rueckrufe` – abhaken = erledigt, löschen = kein Rückruf nötig
- Ereignisse `pebs_fritzbox_anruf` (jeder neue Eintrag der Anrufliste, mit `fuer`) und `pebs_fritzbox_klingelt`
- Aufnahme einer Nachricht: `GET /api/pebs_fritzbox/ab/<anrufbeantworter>/<nachricht>` (angemeldet oder mit
  `auth/sign_path` signiert) liefert WAV
- **Diagnose herunterladen** (Geräte & Dienste → peBs FRITZ!Box-Infos): Stand ohne Namen und Rufnummern, dazu ein
  Ladeversuch einer schon abgehörten Aufnahme (Format, Größe) – die Nachricht bleibt dabei unverändert

| Dienst | Zweck |
|---|---|
| `pebs_fritzbox.aktualisieren` | Anrufliste (und Telefonbücher, Nummern) jetzt holen |
| `pebs_fritzbox.daten` | alles für die Karte |
| `pebs_fritzbox.einstellungen` | Personen, Kanäle, Zuordnung, Erinnerung, Ruhezeit (nur Administratoren) |
| `pebs_fritzbox.rueckruf` | erledigt, ignorieren, wieder_oeffnen, uebernehmen, immer, zuordnen, spaeter, sperren (nie melden), box_sperren (in der FRITZ!Box sperren), notiz |
| `pebs_fritzbox.regel` | Nummer immer bestimmten Personen melden, nie melden oder Regel löschen |
| `pebs_fritzbox.sperrliste` | ab 1.9.0: Rufsperren der FRITZ!Box neu lesen, Nummer sperren, Sperre aufheben |
| `pebs_fritzbox.test` | Testmeldung an eine Person (App, WhatsApp, E-Mail) |
| `pebs_fritzbox.waehlen` | über die Wählhilfe der FRITZ!Box anrufen |
| `pebs_fritzbox.anrufbeantworter` | Nachrichten neu lesen, löschen, als gehört/neu markieren, alle abgehörten löschen |
| `pebs_fritzbox.assistent_offen` / `assistent_entscheiden` | für „Zu entscheiden“ im peBs Assistent |
| `pebs_fritzbox.eintrag_erledigt` | ab 1.7.0, ruft der peBs Assistent auf: Claude hakt einen Rückruf ab, wenn du unter dem Anruf in „Claude fragen“ sagst, dass er erledigt oder nicht nötig ist (`rueckgaengig`: wieder offen) |

## Entwicklung

`python -m pytest -q tests` (ohne Home Assistant, `tests/ha_attrappe.py`), danach `node tests/karte_test.mjs`.
Hinweise für Änderungen: [CLAUDE.md](CLAUDE.md).

## Lizenz

MIT – siehe [LICENSE](LICENSE).

## Haftungsausschluss

Privates Hobbyprojekt – kostenlos und ohne Gewähr. Die Nutzung erfolgt auf eigene Gefahr; prüfe Ergebnisse und
Einstellungen selbst, bevor du dich darauf verlässt.

*Private hobby project, provided free of charge and without any warranty – use at your own risk.*
