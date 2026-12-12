# Hinweise für Claude

## Versionsnummern und Releases

- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein (der Test `tests/test_paket.py` prüft das):
  - `custom_components/pebs_fritzbox/manifest.json` („version“)
  - `custom_components/pebs_fritzbox/const.py` (`VERSION`)
  - `custom_components/pebs_fritzbox/frontend/pebs-fritzbox-karte.js` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release zeigt, dann im Marketplace `update_information` und `download` für dieses Repo, danach Home Assistant neu starten.

## Prüfen

- `python -m pytest -q tests` (ohne Home Assistant; `tests/ha_attrappe.py` bildet die genutzten Schnittstellen nach, `tests/test_kern.py` die FRITZ!Box mit der Klasse `Box`) – schreibt dabei `tests/beispiele/ansicht.json`.
- danach `node tests/karte_test.mjs`: zeichnet alle Reiter der Karte mit dieser Ansicht (kleines Ersatz-DOM).

## Datenschutz

- Das Repo ist öffentlich: keine echten Namen, Rufnummern, Adressen oder Anruflisten in Code, Tests oder Commits. Beispiele sind erfunden (0711999…, 0170 1110001, „Max Muster“, „Anna“, „Bert“); `tests/test_paket.py` prüft Rufnummern gegen eine Liste erfundener.
- Zugangsdaten werden nicht gespeichert: FRITZ!Box-Zugang aus „FRITZ!Box Tools“, E-Mail-Zugang aus einer IMAP-Integration (beides zur Laufzeit gelesen).

## Aufbau

- Reine Logik ohne Home Assistant: `logik.py` – Anrufliste (`anrufliste_lesen`, Typ 1/2/3/10, AB an Port 40–49), Telefonbücher, eigene Nummern, Zeilen des Anrufmonitors, Nummern vergleichen (`gleiche_nummer`: auch ohne Vorwahl), Zuordnung (`zuordnen`: Regel → angerufene Nummer → Name → Verlauf → Telefonbuch (nur, wenn nicht auch in einem gemeinsamen) → Rückfall), `verarbeiten` (neue Anrufe → Aufträge melden/still/info/weg), `erster_import`, `aufraeumen`, Ruhezeit (`ruhe_ende`), Erinnerungen (`faellig`), Texte (`meldung`, `info_meldung`), `einstellungen_pruefen`, Regeln, `assistent_gruppe`.
- `fritz.py`: `FritzZugang` (blockierend, fritzconnection aus Home Assistant – GetCallList, GetPhonebookList/GetPhonebook, X_AVM-DE_GetNumbers, X_AVM-DE_DialNumber) und `Anrufmonitor` (TCP 1012, asyncio).
- `melden.py`: App (notify.mobile_app_…, `clear_notification`), WhatsApp (`wa_bridge.send_message`, sonst `notify.whatsapp`), E-Mail (SMTP mit dem Konto einer IMAP-Integration: imap.x → smtp.x, 465 SSL, sonst 587 STARTTLS).
- Abruf immer mit `&max=` (60, nach einer Pause 150). Anrufe, die älter sind als der erste Abruf (`basis_zeit` − 10 min) und damals nicht in der Liste standen, kommen nur in die Anrufliste. Daten aus 1.0.0 werden beim Laden neu aufgebaut (Einstellungen, Regeln, Verlauf bleiben).
- Home-Assistant-Teil: `kern.py` (Takt alle 30 s, Abruf, Stammdaten alle 6 h, Meldungen, Knöpfe der App über das Ereignis `mobile_app_notification_action` mit `PEBS_FRITZBOX|aktion|rückruf|person`, Dienste, Ansicht), `__init__.py` (Dienste, Websocket `pebs_fritzbox/daten` und `pebs_fritzbox/abonnieren`, Karte als extra_js_url), `sensor.py`, `todo.py`, `config_flow.py` (nichts einzugeben; bricht ab ohne FRITZ!Box Tools).
- Knöpfe der App-Meldung: „Zurückrufen“ als URI – Android `intent:<nummer>#Intent;action=android.intent.action.DIAL;scheme=tel;end`, iPhone `tel:` (Plattform aus dem mobile_app-Eintrag).
- peBs Assistent: „Zu entscheiden“ zeigt jede Integration mit `assistent_offen`/`assistent_entscheiden` (Aufbau der Antwort siehe README des Assistenten). Hier Gruppe `rueckrufe`, Aktionen `erledigt`, `person:<id>`, `spaeter`, `ignorieren`, `sperren`, `wiederherstellen`. Ändert der Assistent das Format, hier mitziehen.
- Karte `frontend/pebs-fritzbox-karte.js`: oben Hilfen, dann die Bausteine „gleich in allen peBs-Karten“ (Rückmeldung beim Speichern, animierter Aktualisieren-Knopf, ✕ zum Leeren, Markieren und kopieren, Weitergeben) – unverändert aus den anderen peBs-Karten übernehmen, wenn sie sich dort ändern –, dann die Klasse `PebsFritzKarte`. Einstellungen werden als Entwurf bearbeitet und mit einem „Speichern“ übergeben. Jeder Reiter endet mit zugeklappten Erklärungen (`_erkl…`) – neue Funktionen dort beschreiben.
