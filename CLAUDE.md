# Hinweise für Claude

**Erster Schritt bei jeder Änderung** (Regel des Nutzers vom 2.1.2027): die Prüfliste durchgehen – `docs/pruefliste.md` im Repo
peBs-ha-assistent. Sind alle festen Regeln in dieser Karte enthalten und richtig umgesetzt, und stimmen die Hilfetexte hinter dem
Fragezeichen noch? Was fehlt oder falsch ist, gleich mit ändern und ihm danach sagen. Schnellprüfung (zeigt nur Abweichungen):
`python werkzeuge/karten_pruefen.py <Repo-Ordner>` im Repo peBs-ha-assistent.

## Versionsnummern und Releases

- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein (der Test `tests/test_paket.py` prüft das):
  - `custom_components/pebs_fritzbox/manifest.json` („version“)
  - `custom_components/pebs_fritzbox/const.py` (`VERSION`)
  - `custom_components/pebs_fritzbox/frontend/pebs-fritzbox-karte.js` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release zeigt, dann im Marketplace `update_information` und `download` für dieses Repo. Home Assistant nie selbst neu starten:
  vor der Installation `pebs_logs_auswertung.neustart` mit `aktion: arbeite`, danach `aktion: wunsch` (Neustart-Zentrale).

## Prüfen

- `python -m pytest -q tests` (ohne Home Assistant; `tests/ha_attrappe.py` bildet die genutzten Schnittstellen nach, `tests/test_kern.py` die FRITZ!Box mit der Klasse `Box`) – schreibt dabei `tests/beispiele/ansicht.json`.
- danach `node tests/karte_test.mjs`: zeichnet alle Reiter der Karte mit dieser Ansicht (kleines Ersatz-DOM).
- In `translations/*.json` keine spitzen Klammern (hassfest wertet z. B. „person:<id>“ als HTML) und keine `{…}`
  (HA liest sie als Platzhalter) – Platzhalter in Großbuchstaben schreiben, z. B. `person:PERSONEN-ID`. Der Text
  stand so seit 1.0.0, die GitHub-Prüfung lehnt ihn aber erst seit Ende Dezember 2026 ab (rot von 1.8.1 bis 1.8.4,
  behoben in 1.8.5); `tests/test_paket.py` prüft beides.

## Datenschutz

- Das Repo ist öffentlich: keine echten Namen, Rufnummern, Adressen oder Anruflisten in Code, Tests oder Commits. Beispiele sind erfunden (0711999…, 0170 1110001, „Max Muster“, „Anna“, „Bert“); `tests/test_paket.py` prüft Rufnummern gegen eine Liste erfundener.
- Zugangsdaten werden nicht gespeichert: FRITZ!Box-Zugang aus „FRITZ!Box Tools“, E-Mail-Zugang aus einer IMAP-Integration (beides zur Laufzeit gelesen).

## Aufbau

- Reine Logik ohne Home Assistant: `logik.py` – Anrufliste (`anrufliste_lesen`, Typ 1/2/3/10, AB an Port 40–49, `ab` = Aufnahme rec.<tam>.<nr>), Anrufbeantworter (`ab_liste_lesen`, `ab_nachrichten_lesen`, `ab_zu_anruf`, `wav_fuer_browser`: A-law/µ-law → 16-Bit-PCM, sonst unverändert; `wav_dauer`: Länge aus dem WAV-Kopf), Telefonbücher, eigene Nummern, Zeilen des Anrufmonitors, Nummern vergleichen (`gleiche_nummer`: auch ohne Vorwahl), Zuordnung (`zuordnen`: Regel → angerufene Nummer → Name → Verlauf → Telefonbuch (nur, wenn nicht auch in einem gemeinsamen) → Rückfall), `verarbeiten` (neue Anrufe → Aufträge melden/still/info/weg), `erster_import`, `aufraeumen`, Ruhezeit (`ruhe_ende`), Erinnerungen (`faellig`), Texte (`meldung`, `info_meldung`), `einstellungen_pruefen`, Regeln, `assistent_gruppe`.
- `fritz.py`: `FritzZugang` (blockierend, fritzconnection aus Home Assistant – GetCallList, GetPhonebookList/GetPhonebook, X_AVM-DE_GetNumbers, X_AVM-DE_DialNumber; Anrufbeantworter über X_AVM-DE_TAM1 GetList/GetMessageList/MarkMessage/DeleteMessage, Aufnahme über `download.lua?path=…` mit SID aus X_AVM-DE_CreateUrlSID) und `Anrufmonitor` (TCP 1012, asyncio).
- `melden.py`: App (notify.mobile_app_…, `clear_notification`), WhatsApp (`wa_bridge.send_message`, sonst `notify.whatsapp`), E-Mail (SMTP mit dem Konto einer IMAP-Integration: imap.x → smtp.x, 465 SSL, sonst 587 STARTTLS).
- Abruf immer mit `&max=` (60, nach einer Pause 150). Anrufe, die älter sind als der erste Abruf (`basis_zeit` − 10 min) und damals nicht in der Liste standen, kommen nur in die Anrufliste. Daten aus 1.0.0 werden beim Laden neu aufgebaut (Einstellungen, Regeln, Verlauf bleiben).
- Anrufbeantworter: Nachrichtenliste alle 10 min und nach jedem Anruf beim AB; die Aufnahme erst beim Abspielen (`kern.async_ab_audio`, 10 min im Speicher, nie auf die Platte), dabei in der Box als gehört markiert. Ausgeliefert von `AbAufnahme` in `__init__.py` unter `/api/pebs_fritzbox/ab/<tam>/<nr>` (Anmeldung oder `auth/sign_path`). Löschen usw. über den Dienst `anrufbeantworter`. Rückrufe mit Nachricht bekommen im Assistenten `datei` + `datei_text` „Nachricht anhören“ (+ `datei_icon`). An einer echten FRITZ!Box 6660 Cable mit FRITZ!OS 8.54 geprüft (Dez 2026): Die Aufnahme kommt als WAV mit 16-Bit-PCM und 16 kHz und wird unverändert durchgereicht; die Umwandlung greift nur bei A-law/µ-law (andere Boxen). Prüfen ohne Browser: „Diagnose herunterladen“ (`aufnahme_test` mit Format, Größe, Dauer).
- Home-Assistant-Teil: `kern.py` (Takt alle 30 s, Abruf, Stammdaten alle 6 h, Meldungen, Knöpfe der App über das Ereignis `mobile_app_notification_action` mit `PEBS_FRITZBOX|aktion|rückruf|person`, Dienste, Ansicht), `__init__.py` (Dienste, Websocket `pebs_fritzbox/daten` und `pebs_fritzbox/abonnieren`, Karte als extra_js_url), `sensor.py`, `todo.py`, `config_flow.py` (nichts einzugeben; bricht ab ohne FRITZ!Box Tools), `diagnostics.py` („Diagnose herunterladen“ über `kern.async_diagnose`: ohne Namen, Nummern, Adressen; lädt zur Probe eine schon abgehörte Aufnahme, ohne sie zu markieren).
- Knöpfe der App-Meldung: „Zurückrufen“ als URI – Android `intent:<nummer>#Intent;action=android.intent.action.DIAL;scheme=tel;end`, iPhone `tel:` (Plattform aus dem mobile_app-Eintrag).
- peBs Assistent: „Zu entscheiden“ zeigt jede Integration mit `assistent_offen`/`assistent_entscheiden` (Aufbau der Antwort siehe README des Assistenten). Hier Gruppe `rueckrufe`, Aktionen `erledigt`, `person:<id>`, `spaeter`, `ignorieren`, `sperren`, `box_sperren`, `wiederherstellen`. Ändert der Assistent das Format, hier mitziehen.
- Karte `frontend/pebs-fritzbox-karte.js`: Reiter Anrufliste, Anrufbeantworter (Spieler mit `<audio>` und signierter Adresse), Sperrliste; Einstellungen und Erklärungen seit 1.12.0 hinter Zahnrad und Fragezeichen über der Karte (siehe „Zahnrad und Fragezeichen“). Offene Rückrufe zeigt die Karte nicht – sie werden im peBs Assistent bearbeitet; der Knopf „… Rückrufe offen“ springt mit `window.pebsAssistent.oeffnen` (Ansicht „entscheiden“, Gruppe `rueckrufe`) dorthin. Aufbau: oben Hilfen, dann die Bausteine „gleich in allen peBs-Karten“ (Rückmeldung beim Speichern, animierter Aktualisieren-Knopf, ✕ zum Leeren, Markieren und kopieren, Weitergeben) – unverändert aus den anderen peBs-Karten übernehmen, wenn sie sich dort ändern –, dann die Klasse `PebsFritzKarte`. Einstellungen werden als Entwurf bearbeitet und mit einem „Speichern“ übergeben. Einstellung `link` = Ziel beim Tipp auf die Handy-Meldung; der Knopf „Rückrufe im peBs Assistent eintragen“ (nur mit Assistent) liest den Websocket `pebs_assistent/ort` (`pfad`) und setzt `<pfad>?pebs=entscheiden&pebs_ziel=pebs_fritzbox&pebs_gruppe=rueckrufe` – ändert der Assistent Websocket oder diese Parameter, hier mitziehen. Jeder Reiter liefert zugeklappte Erklärungen (`_erkl…`, Teil `erkl`) – neue Funktionen dort beschreiben; gezeigt werden sie seit 1.12.0 hinter dem Fragezeichen.

## Position halten (gemeinsamer Baustein)

- `PebsPosition` steht vor den übrigen gemeinsamen Bausteinen und ist in allen peBs-Karten gleich (zuletzt aus peBs
  Kostenaufstellung 1.6.0) – Änderungen in allen Karten mitziehen. Eingebunden mit `PebsPosition.anbinden(this.shadowRoot)`
  direkt nach `attachShadow`: Was angetippt wurde, bleibt beim Neuzeichnen an seiner Stelle (verschwindet es, rückt das
  Nächste nach); ohne Tippen bleibt stehen, was oben im Bild ist. Eigenes Rollen, Mausrad, Tasten und eine Größenänderung
  des Bildes (Handy-Tastatur) beenden den Halt.
- Von selbst rollt die Karte nur über `PebsPosition.zeigen(el)`: nur so weit, dass der Anfang zu sehen ist
  (`{ ganz: true }`: das ganze Element, wenn es passt) – kein `scrollIntoView` mit `block: "start"`/`"center"`, nie von
  selbst ganz nach oben. `{ oben: true }` nur für Sprünge aus einer anderen Karte (Link mit Parameter).
- `PebsPosition` ab 1.5.1: fängt `wurzel.innerHTML = …` ab und hält die Höhe der Karte, bis die neue `ha-card` ihren
  Inhalt zeigt (Lit zeichnet erst im nächsten Microtask – vorher rollte die Seite beim Tippen ganz nach oben); beim
  Tippen gelten zuerst Elemente mit `data-…`/`id`, dann erst Klassen. Gleich in allen peBs-Karten (seit 24.12.2026).

## ✕ zum Leeren (gemeinsamer Baustein)

- Regel für alle peBs-Karten (Wunsch des Nutzers vom 8.12.2026): in jedem Eingabe- und Suchfeld ein ✕ zum Löschen des
  Eingetippten. `PebsLeeren` in `custom_components/pebs_fritzbox/frontend/pebs-fritzbox-karte.js` steht vor „Markieren
  und kopieren“ und ist in allen peBs-Karten mit Eingabefeldern gleich – Änderungen in allen Karten mitziehen; für
  neue Karten unverändert aus einer bestehenden nehmen. Eingebunden mit `PebsLeeren.anbinden(this.shadowRoot)` in
  `PebsFritzKarte`. Neue Felder brauchen nichts: Der Baustein kennzeichnet sie selbst (MutationObserver, Attribut
  `data-pebs-x`).
- Verhalten: Steht etwas im Feld, zeigt es rechts ein ✕ – in Suchfeldern immer (`type="search"` oder „such“, „search“,
  „filter“ in Name, Klasse, Platzhalter bzw. `data-*` → `data-pebs-x="suche"`), in anderen Feldern nur mit Fokus, am
  Rechner auch beim Darüberfahren. Schmale Felder (unter 110 px, `data-pebs-x-eng`) bekommen ein kleineres ✕,
  mehrzeilige eins oben rechts (links vom Rollbalken). Tipp aufs ✕: Feld leer, `input` sofort, `change` beim Verlassen
  des Felds wie beim Tippen – oder sofort, wenn es nicht ausgewählt war; ein nicht ausgewähltes Suchfeld bekommt dabei
  keinen Fokus (am Handy geht keine Tastatur auf). Strg+Z gleich danach holt den Text zurück.
- Technik: Das ✕ ist ein Hintergrundbild im Feld (kein zusätzliches Element, das Layout bleibt); der Tipp in seinen
  Bereich wird in der Capture-Phase der Wurzel abgefangen (`pointerdown`, `mousedown`, `click`). Felder ohne
  Platzhalter bekommen `placeholder=" "`, damit `:placeholder-shown` „leer“ erkennt. Seit 28.12.2026 (Version 1.8.2)
  prüft auch `mousedown` den Tipp, wenn kein `pointerdown` ankam – am Handy schluckt der Griff zum Vergrößern
  niedriger Textfelder (unten rechts, für Finger rund 30 px groß) sonst die Berührung, nur `mousedown` und `click`
  kommen an.
- Ohne ✕ bleiben Datum und Uhrzeit, Haken, Schieber und Dateiauswahl, schreibgeschützte Felder und Felder mit
  `data-pebs-x="aus"` – für Felder mit eigenem Knopf zum Leeren (hier keins).
- Erklärt zugeklappt unter „Bedienung der Karte“ (Punkt „✕ zum Leeren“, seit 1.8.4).

## peBs-Verbund (ab 1.5.0)

- Zentrale im peBs Assistenten (ab 1.69.0, Beschreibung dort in `docs/verbund.md`). Keine eigenen Einträge und kein
  `verbund_suchen` (Rufnummern bleiben hier). `logik.wg_schluessel` = `PebsWeitergeben.schluessel` der Karte (Quelle
  `VERBUND_QUELLE` = `HERKUNFT` der Karte), `logik.anruf_schluessel` = Schlüssel aus „Weitergeben“ eines Anrufs (id
  `fritz-anruf-<Schlüssel des Anrufs>` – ändert sich die id in der Karte, hier mitziehen). Einträge in „Zu entscheiden“
  tragen `schluessel` (letzter Anruf des Rückrufs; der Assistent zeigt ab 1.73.3 Aufgaben und Claude-Fragen darunter).
  `kern._verbund_pruefen` (in `_fertig`) vergleicht den Stand der Rückrufe mit `_vb_stand` (beim Laden gesetzt) und
  meldet erledigt / ignoriert / wieder offen (`logik.verbund_meldungen`, je einer der letzten `VERBUND_ANRUFE` Anrufe,
  nicht „abgelaufen“) an `pebs_assistent.verbund_status` – die Zentrale hakt Aufgaben ab und legt Claude-Fragen ab.
  Erklärung unter „Was steht in der Anrufliste?“. Tests: `test_verbund_schluessel_und_meldungen`,
  `test_dienste_assistent_todo_und_regeln`.

## Weitere zeigen: Ansicht bleibt stehen (ab 1.5.2)

- Jeder Knopf, der Zeilen nachlädt („Weitere zeigen“, „Alle … zeigen“), bekommt das Attribut `data-pebs-weiter` (bei
  Umschaltern nur zugeklappt). `PebsPosition` hält dann fest, was über dem Knopf steht; die neuen Zeilen wachsen nach unten.

## Dubletten (Regel für alle peBs-Integrationen, festgelegt am 27.12.2026)

- Wunsch des Nutzers: Vor jedem automatischen Anlegen oder Übernehmen prüfen, ob es das schon gibt.
  - Sicher doppelt: das neue Exemplar von selbst weg, das ältere bleibt mit allem, was daran hängt. Nur eine Meldung
    „… war eine Dublette“ – keine Aufgabe, zählt nirgends mit –, mit „Zurückholen“, wo es geht.
  - Unsicher: eine Frage „Ist das doppelt?“ mit Ja und Nein und beiden Dokumenten bzw. Einträgen direkt darunter
    (nebeneinander, am Handy untereinander). Nur dann eine Aufgabe.
  - Anderes Datum, anderer Betrag, andere Nummer oder eine andere Person im Haushalt: kein Doppel, keine Frage.
- Dokumente (Paperless, Synology Drive) prüft und löscht nur peBs Assistent; hier geht es um die eigenen Einträge.
  Vorbild: Repo peBs-ha-assistent, `dubletten_logik.py`, `dubletten.py`, in der Karte `_dublettenHtml` und
  `_dubletteFrageHtml` (dort in der CLAUDE.md: „Dubletten ab“).
- Diese Regel ist hier nur festgehalten. Was es in dieser Integration schon gegen Doppeltes gibt, steht oben; bei der
  nächsten passenden Änderung angleichen. Verlangt eine Regel oben ausdrücklich ein OK vor dem Löschen, vorher fragen.

## Aktualisieren-Knopf und „Zuletzt aktualisiert“ (feste Regel für alle peBs-Karten, 27.12.2026)

- Jeder Knopf, der Daten neu holt, nutzt den gemeinsamen Baustein `PebsAktualisieren` (Attribut `data-pebs-ak`, unverändert
  aus den anderen Karten): Solange es läuft, dreht sich das ⟳; danach kurz ✓ (grün) oder rot mit dem Grund. Holt die
  Integration von selbst Daten, setzt die Karte `data-pebs-ak="laeuft"`.
- Beim Knopf steht immer `pebsStand(zeit)`: „Zuletzt aktualisiert: TT.MM.JJJJ, HH:MM Uhr“ – mit Datum, nicht „Stand“,
  „heute“ oder „vor 5 Min.“. `zeit` ist der letzte gelungene Abruf der Integration; lädt der Knopf nur die Ansicht neu,
  der Zeitpunkt dieses Ladens. Nach dem Aktualisieren muss dort die neue Zeit stehen.
- `pebsStand` steht direkt hinter `PebsAktualisieren` und ist in allen peBs-Karten gleich.

## „Antworten“ im Baustein „Weitergeben“ (gemeinsamer Baustein, ab 1.4.0)

- Wunsch des Nutzers (20.12.2026): direkt unter Claudes Antwort antworten können, ohne woandershin zu springen.
- Unter der letzten beantworteten Rückfrage aus „Claude fragen“ steht „Antworten“ – das Feld öffnet sich genau dort
  (`fragenFormular(karte, k, auf)`), gesendet über `pebs_assistent.frage` mit `antwort_auf`; Claude sieht dabei Frage
  und Antwort davor. Erklärung zugeklappt in der Hilfe („Claude antworten (neu in 1.4)“). Abhaken durch Claude
  (`erledigen` → `<domain>.eintrag_erledigt`, peBs Assistent ab 1.68.0) gibt diese Karte ab 1.7.0 an Anrufen mit
  offenem Rückruf mit (siehe „Claude hakt Rückrufe ab“). Den Baustein in allen peBs-Karten gleich halten (Vorlage:
  eine aktuelle Karte, z. B. peBs Kontoauszüge).
- `tests/karte_test.mjs` rechnet ab 1.4.0 mit fester Uhr (eine Stunde nach dem letzten Beispielanruf) – sonst fehlte
  „Heute“ an jedem anderen Tag als dem der Beispieldaten.

## Claude hakt Rückrufe ab (ab 1.7.0)

- Wunsch des Nutzers (20./27.12.2026): Rückfragen und Einträge in anderen Bereichen soll Claude selbst als erledigt
  markieren, nicht er. Dienst `eintrag_erledigt` (`kern.eintrag_erledigt`, über `async_dienst`; ziel `rueckruf:<id>`,
  auftrag, grund, antwort, rueckgaengig, ziele → ok, text, ziele), aufgerufen nur vom peBs Assistenten
  (`kern._eintrag_erledigen`, ab 1.68.0), wenn Claude eine Rückfrage aus „Claude fragen“ unter einem Anruf mit
  `erledigt: true` speichert.
- Abhaken = `logik.schliessen(r, "erledigt", …, "Claude", "Von Claude abgehakt – deine Antwort: …", von="claude",
  auftrag=…)` und `_entfernen` (Handy-Meldungen weg); `_fertig` meldet wie sonst an die Zentrale. `erledigt_von`/
  `erledigt_auftrag` setzt `schliessen` bei jedem Schließen neu (von Hand: leer), `wieder_oeffnen` leert sie – zurück nur,
  solange beide passen. Nach „Rückgängig“ ist der Rückruf offen, die Meldungen kommen nicht neu.
- Karte: die Anrufzeile (`_anrufHtml`) gibt bei offenem Rückruf `erledigen` mit; Hilfe „Claude hakt mit ab (neu in 1.7)“
  unter „Bedienung der Karte“. Test: `test_claude_hakt_rueckruf_ab`.

## Fragen an Claude als orange Zahl (ab 1.8.0, Regel für alle peBs-Karten mit „Claude fragen“)

- Wunsch des Nutzers (27.12.2026): Alles, was er in Home Assistant in ein Claude-Feld eingibt, bekommt eine orange Zahl
  und zählt in jedem Bereich mit, wo das geht – vom Absenden, bis die Antwort gesehen ist.
- Der Baustein „Weitergeben“ (gleich in allen peBs-Karten, Stand peBs Assistent 1.97.0) schickt beim Fragen den Reiter
  mit (`pebsReiter()` der Karte) und hat die Helfer `claudeAnzahl` (je Eintrag, Schlüssel wie bei
  `PebsWeitergeben.knoepfe`), `claudeJeReiter` (Fragen ohne oder mit unbekanntem Reiter zählen beim angegebenen Reiter,
  so ergeben die Reiter zusammen alle Fragen der Karte), `claudeZahl` (orange mit Sprechblase, `.pebs-claude-zahl`) und
  `claudeNeu` (in `set hass`: neu zeichnen, wenn sich die Zahlen ändern). Daten: `sensor.pebs_assistent_in_arbeit`,
  Attribute `claude_schluessel` und `claude_reiter`. peBs Menü-Zahlen färbt die Zahl grau, wenn „Fragen an Claude“ der
  Karte nicht mitzählt.
- Hier: Zahl an den Reitern (`claudeJeReiter` in der Reiterleiste, ältere Fragen ohne Reiter beim ersten Reiter), an jeder Nachricht auf dem Anrufbeantworter (`fritz-ab-<key>-<zeit>`), `pebsReiter()` = `this._tab`, `set hass` zeichnet bei `claudeNeu` neu. Anrufe tragen die Zahl am Knopf „Claude fragen“ (peBs Menü-Zahlen). Hilfe: Punkt in den Erklärungen.
- Neue Einträge mit „Claude fragen“ bekommen die Zahl ebenso, neue Bereiche die Summe ihrer Einträge.

## Anrufbeantworter: Nachricht ja oder nein (ab 1.10.1)

- Anlass (30.12.2026): Die Anrufliste zeigte einen Anruf als „Anrufbeantworter, 1 Min.“ mit „Nachricht“, der Reiter
  „Anrufbeantworter“ war aber leer. Der Anrufer hatte bei der Ansage aufgelegt. Bis 1.10.0 galt jeder Anruf beim AB
  mit Dauer über 0 als Nachricht – die FRITZ!Box schreibt aber schon für die Ansage „0:01“.
- Regel jetzt: `nachricht` am Anruf nur, wenn die Anrufliste eine Aufnahme nennt (`Path` → `ab`) **oder** die
  Nachrichtenliste eine passende Nachricht hat (`logik.ab_zu_anruf`: gleiche Aufnahme oder gleiche Nummer ±3 Minuten).
- `logik.ab_abgleichen(daten, nachrichten)` setzt das bei jedem Abruf für alle Anrufe der Art `ab` und für deren
  Rückrufe (nur, wenn alle Anrufe des Rückrufs noch in der Liste stehen – sonst bleibt er, wie er ist). Läuft in
  `kern._abrufen` nach `_ab_holen` und **vor** dem Melden, damit Titel und Text stimmen („📞 Anruf beim
  Anrufbeantworter“ statt „📼 Nachricht auf dem Anrufbeantworter“). Nicht, wenn die Nachrichtenliste einen Fehler hatte.
- Kommt die Nachricht erst nach der Meldung dazu, wird die Handy-Meldung leise berichtigt (Auftrag `still`).
- Der Abgleich berichtigt auch den alten Stand im Speicher (Einträge von vor 1.10.1) beim ersten Abruf.
- Karte: Anruf beim AB ohne Aufnahme = „Anrufbeantworter – keine Nachricht hinterlassen“, graues Zeichen
  `mdi:voicemail-off`, Chip „keine Nachricht“; mit Aufnahme, die nicht mehr in der Box liegt = Chip „Nachricht
  gelöscht“. Im leeren Reiter „Anrufbeantworter“ steht dann ein Hinweis. Erklärt in „Was steht in der Anrufliste?“.
- Tests: `test_anrufbeantworter_ohne_nachricht` in `tests/test_logik.py` und `tests/test_kern.py`.

## Nachricht als Text und ganz oben im Assistenten (ab 1.11.0)

- Wunsch des Nutzers (30.12.2026): Im Persönlichen Assistenten soll „immer ganz oben als Erstes“ stehen, was auf den
  Anrufbeantworter gesprochen wurde – als kurzer Text, daneben ein Knopf zum Anhören und einer zum Löschen.
- Text: `kern._ab_texte_planen` (nach jedem Abruf) startet für Nachrichten ohne Text `_ab_texte_lesen` als
  Hintergrundaufgabe: Aufnahme holen (`zugang.ab_datei`, **ohne** sie als gehört zu markieren), `logik.wav_fuer_browser`
  → `logik.wav_fuer_sprache` (mono, 16 kHz, höchstens `SPRACHE_MAX_S` = 58 s) → `_sprache_zu_text`: Spracherkennung von
  Home Assistant (`stt`, `stt.home_assistant_cloud` zuerst, sonst die erste Entität; erst rohe Töne wie die
  Sprachassistenten, bei Misserfolg noch einmal mit WAV-Kopf). Es ist der Wortlaut, keine Zusammenfassung – dafür
  bräuchte es einen KI-Dienst (der Nutzer will dafür vorerst nichts extra zahlen).
- Stand je Nachricht in `daten["ab_texte"]` (Schlüssel `logik.ab_text_schluessel` = `<tam>-<index>|<zeit>`, weil die
  FRITZ!Box Nummern neu vergibt): `stand` ok | leer | fehler | ohne (keine Spracherkennung da), `text`, `zeit`,
  `versuche` (höchstens `AB_TEXT_VERSUCHE`, Abstand `AB_TEXT_PAUSE_MIN`), `gekuerzt`. Ist die Nachricht weg, wird der
  Text vergessen. Die Aufnahme selbst wird nie gespeichert; der Text steht nicht in der Diagnose.
- Datenschutz: Die Aufnahme geht an den Spracherkennungs-Dienst (bei Home Assistant Cloud außer Haus). Einstellung
  `ab_text` (Standard an, Karte › Einstellungen); in der Karte und im Assistenten erklärt.
- Ansicht: jede Nachricht in `ansicht["ab"]["nachrichten"]` trägt `text`, `text_stand`, `text_hinweis`
  (`logik.ab_text_anzeige`); die Karte zeigt den Text unter der Nachricht (`.ab-text`).
- Assistent: `assistent_offen` liefert neben `rueckrufe` die Gruppe `ab` (`logik.ab_gruppe`) mit `oben: true` – der
  peBs Assistent ab 1.111.0 zeigt sie als Allererstes in „Zu tun“ (dort `_entsHtml(null, "oben")`). Je Nachricht
  `hinweis` = Text, `datei` = Aufnahme („Nachricht anhören“ – markiert beim Abspielen als gehört), Aktionen `loeschen`
  (mit `frage`), `gelesen` bzw. `neu`. `assistent_entscheiden` mit `gruppe: "ab"` → `_assistent_ab` (id =
  `<tam>-<index>|<zeit>`; passt die Zeit nicht mehr, wird nichts gelöscht). `anzahl` hat jetzt auch `ab`. Ändert der
  Assistent `oben`, `datei_text` oder `frage`, hier mitziehen.
- An der echten FRITZ!Box noch nicht erprobt (am 30.12.2026 lag keine Nachricht auf dem Anrufbeantworter): Beim
  ersten echten Anruf prüfen, ob der Text kommt; sonst im Log nach „Text der Nachricht … nicht erkannt“ suchen
  (Debug) und `_sprache_zu_text` ansehen.
- In den Tests ist `ab_text` aus (Fixture `nachbauten`), außer in `test_nachricht_als_text_*` – dort wird
  `FritzKern._sprache_zu_text` ersetzt.

## Sperrliste der FRITZ!Box (ab 1.9.0)

- Wunsch des Nutzers (29.12.2026): eine Nummer aus der Integration auf die Sperrliste der FRITZ!Box übernehmen.
- `fritz.py`: X_AVM-DE_OnTel1 `GetCallBarringList` (→ `NewPhonebookURL`, XML wie ein Telefonbuch), `SetCallBarringEntry`
  (`NewPhonebookEntryData` = `logik.sperre_xml`, ohne `uniqueid` = neu; fritzconnection maskiert das XML selbst),
  `DeleteCallBarringEntryUID` (`NewPhonebookEntryUniqueID`). Nur Rufsperren für ankommende Anrufe.
- `logik.py`: `sperrliste_lesen`, `sperre_finden` (genaue Nummer vor Bereich „…*“), `sperrbar` (mit Vorwahl, keine eigene
  Nummer). `kern.py`: `_box_sperren` liest vorher (nichts doppelt) und nachher (Kontrolle), legt eine Regel „nie melden“
  mit `sperrliste: True` an und schließt offene Rückrufe; `_box_entsperren` prüft Nummer und Kennung am frischen Stand
  und nimmt nur Regeln mit `sperrliste` weg. Gelesen wird mit den Stammdaten (alle 6 h, ⟳) und nach jeder Änderung.
- Dienst `sperrliste` (aktualisieren, sperren, entsperren); Aktion `box_sperren` bei `rueckruf` und im peBs Assistenten.
  `sperren` heißt weiter nur „nie mehr melden“. Karte: Reiter „Sperrliste“, Knopf am aufgeklappten Anruf mit Rückfrage.
- Stand 29.12.2026: an einer echten FRITZ!Box noch nicht erprobt (nur mit dem Nachbau `Box`). Offen: Reicht das Recht des
  Benutzers aus FRITZ!Box Tools zum Sperren, und wie liefert die Box Bereiche in der Liste? Ergebnis hier nachtragen.
- Prüfen ohne Browser: „Diagnose herunterladen“ (`sperrliste` mit ok, fehler, Anzahl). Tests: `test_sperrliste…`.

## Zeitgeber erst nach dem Start (ab 1.8.1, gemeinsamer Baustein)

- `nach_start.py` ist in allen Integrationen mit diesem Baustein gleich (Änderungen überall mitziehen): `async_call_later`
  und `async_track_time_interval` von dort statt aus `homeassistant.helpers.event` nehmen – `tests/test_nach_start.py`
  prüft das. Die Zeit läuft erst ab dem fertigen Start. Grund: Home Assistant wartet am Ende des Starts auf alle
  angemeldeten Aufgaben, höchstens 5 Minuten; das Einlesen hielt den Start so lange auf. Auch der erste Lauf beim Start
  gehört dahin – kein `hass.async_create_task` in `async_start`.
  Eingebaut in (Stand 27.12.2026): Assistent, Kostenaufstellung, Versicherungen, Strom & Wasser, Gehaltsabrechnungen,
  Kontoauszüge, Krankenkassenleistungen, Diabetes-Live, Hausanalyse, Garantieablaufliste, Google Play, Laborwerte,
  Einkäufe, Update-Überwachung, Grundlast, YouTube-Serien, FRITZ!Box-Infos, BVB-Infos, Geräteverwaltung. Bewusst nicht:
  YourLoops und Medikamente (Alarme und Erinnerungen sollen nach einem Neustart nicht später kommen), Warmwasser und
  Aquarium (Steuerung), Logs-Auswertung (misst den Start selbst); Fahrtenbuch und Dawarich warten schon selbst mit
  `async_at_started`; die übrigen haben beim Start keine solche Aufgabe.

## Veröffentlichung: Lizenz, Haftungsausschluss, keine echten Daten

Das Repo ist öffentlich. Seit 6.12.2026 gilt (so für alle peBs-Repos festgelegt):

- Lizenz MIT (Datei `LICENSE`). Die README endet mit dem Abschnitt „Haftungsausschluss“ (privates Hobbyprojekt,
  kostenlos und ohne Gewähr, Nutzung auf eigene Gefahr, darunter eine englische Zeile) – beim Überarbeiten der
  README stehen lassen.
- Tests, Beispiele und Kommentare nur mit erfundenen Namen und Orten (z. B. „Musterstadt“): keine echten Namen,
  Adressen, Koordinaten, Kennzeichen, Vertrags- oder Versichertennummern, Zugangsdaten oder Messwerte.

## Auswahllisten von A bis Z (gemeinsamer Baustein, ab 1.10.0)

- Regel für alle peBs-Karten (Wunsch des Nutzers vom 30.12.2026): alle Pull-Down-Felder alphabetisch von A bis Z – deutsch
  sortiert, Groß/klein egal, Umlaute beim Grundbuchstaben, Zahlen nach ihrem Wert.
- Baustein `PebsAz` (steht vor „✕ zum Leeren“, in allen peBs-Karten gleich – Änderungen überall mitziehen), eingebunden mit
  `PebsAz.anbinden(…)` direkt nach `PebsLeeren.anbinden(…)`. Er sortiert nach jedem Zeichnen jede `<datalist>` und jedes
  `<select>` mit dem Attribut `data-pebs-az`; die Auswahl bleibt erhalten. Oben bleiben Einträge mit leerem Wert („alle“,
  „automatisch“, „bitte wählen“), unten Einträge zum Neuanlegen (Wert beginnt mit „+“ oder „__“, oder ist „-“).
- Kein `data-pebs-az` bekommen Listen mit eigener Reihenfolge: Zeiträume, Jahre, Sortierung, Zustand, Einheiten, Stufen,
  Ja/Nein. Eine `<datalist>` mit eigener Reihenfolge bekommt `data-pebs-az="aus"`.
- Hier gekennzeichnet – `pebs-fritzbox-karte.js`: `class="auswahl" data-feld="neue-person"`, `class="auswahl" data-e="fritz_eintrag"`, `class="auswahl" data-e="mail_konto"`.
- Neue Auswahllisten mit Namen (Personen, Kategorien, Konten, Gruppen …) immer mit `data-pebs-az` anlegen. Vorbild für
  Sortieren schon beim Erzeugen: peBs Geräteverwaltung (`az`, `azPaare`). Erklärt zugeklappt in der Hilfe der Karte
  („Auswahllisten von A bis Z“).

## Zahnrad und Fragezeichen (ab 1.12.0, Muster für alle peBs-Karten)

- Wunsch des Nutzers (30.12.2026, Regel für alle seine Karten, diese Karte ist das Muster): Einstellungen nur hinter einem
  Zahnrad rechts außen, Erklärungen nur hinter einem Fragezeichen links daneben. Nur die Zeichen öffnen (nicht die ganze
  Zeile, kein Pfeil nach unten). Der Bereich geht direkt darunter auf; oben und unten je eine schmale, etwas dunklere
  Zeile mit Pfeil nach oben, die auf ganzer Breite schließt. Einstellungen: hellgrau, 2 px oranger Rand. Erklärungen:
  zartes Grün, 2 px grüner Rand (Farbvorschlag von Claude, vom Nutzer noch nicht bestätigt).
- Den Reiter „Einstellungen“ gibt es nicht mehr – nicht wieder einbauen. `tab: einstellungen` in der Kartenkonfiguration
  und Links mit `data-tab="einstellungen"` öffnen den Bereich.
- Aufbau im Schattenbaum, vor `ha-card`: `#leiste` (`_leisteHtml`: Fragezeichen, Zahnrad, Punkt bei ungespeicherten
  Änderungen), `#hilfe` und `#einst` (Klasse `.pl`, Gerüst steht fest in `_render`), Inhalt in `#hilfe-inhalt` bzw.
  `#einst-inhalt` über `_bereichZeichnen` (setzt Teile nur bei Änderung, nie, während darin getippt wird).
- Erklärungen (`_hilfeTeile`): bei offenen Einstellungen zuerst `_erklEinstellungen()`, dann der Teil `erkl` des offenen
  Reiters, dann `_erklBedienung()` (allgemein). `_render` nimmt den Teil `erkl` aus dem Reiter heraus. Neue Erklärungen
  weiter im `_erkl…` des Reiters schreiben.
- peBs Menü-Zahlen (ab 2.14.0): `pebsEinstellungenPlatz()` gibt bei offenen Einstellungen `#einst-mz` zurück, sonst
  `null`. Menü-Zahlen hängt dort seine Schalter „Im Menü mitzählen“ ein und zeigt für diese Karte kein eigenes Zahnrad.
  Ohne Menü-Zahlen fehlen nur diese Schalter.
- Tests: Block „Fragezeichen und Zahnrad“ am Ende von `tests/karte_test.mjs`. Im Test-Browser geprüft (30.12.2026).

## Überschriften als Balken und Auf-/Zuklappen (ab 1.13.0)

- Wunsch des Nutzers (30.12.2026, zum Muster 1.12.0): In den Erklärungen sollen die Überschriften („Zu den
  Einstellungen“, „Zum Reiter …“, „Allgemein“) etwas dunkler hinterlegt sein und über die ganze Breite gehen, damit
  man die Abschnitte sieht. Die aufklappbaren Zeilen bekommen den Doppelpfeil, reagieren auf ganzer Breite und lassen
  sich oben und unten schließen.
- Überschriften: `.pl-titel` ist ein Balken von Rand zu Rand (`margin: … -12px`, hebt den Innenabstand von `.pl-inhalt`
  auf), Farbe `--pl-kopf` – seit 1.13.2 in den Erklärungen 46 % Grün, im grauen Bereich 28 % Schrift (siehe „Kräftigere
  Balken“). Die erste Überschrift schließt ohne Lücke an die Zeile oben an.
- Auf- und Zuklappen: gemeinsamer Baustein `PebsKlappen` (unverändert aus peBs News 1.10.0, steht vor „Auswahllisten von
  A bis Z“), eingebunden mit `PebsKlappen.anbinden(this.shadowRoot)`. Er gilt von selbst für jedes `<details>` – hier
  die Erklärungen (`_erkl`) und „Zuletzt gesendet“ (`details.abschnitt`): Doppelpfeil rechts (`summary::after`), Zeile
  „Zuklappen“ am Ende des offenen Bereichs (`details[open]::after`). Die Karte merkt sich offen/zu weiter über `toggle`
  (`_erklAuf`). Keine eigene `summary::after`-Gestaltung in der Karte; ausnehmen mit `data-pebs-klapp="aus"`.
- In `.pl` haben die Zeilen 8 px Abstand oben und unten (größere Fläche zum Tippen) und eine dünne Linie dazwischen.
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Tests: Block „Überschriften und Auf-/Zuklappen“ in
  `tests/karte_test.mjs`. Im Test-Browser geprüft (30.12.2026: ganz rechts tippen öffnet, „Zuklappen“ unten und Tipp auf
  die offene Überschrift schließen, Handy-Breite); im echten Home Assistant vom Nutzer noch nicht angesehen.

## Einstellungen übersichtlicher (ab 1.13.1)

- Wunsch des Nutzers (30.12.2026, mit zwei Bildschirmfotos der Einstellungen): Der Rahmen um jede Person war kaum zu
  sehen – 1 Pixel dicker und dunkler, damit man sieht, wo eine Person anfängt und aufhört. Die Überschriften („Wer
  bekommt Meldungen?“, „Zuordnung“ …) dunkler hinterlegt und über die ganze Breite. In der Zuordnung stand die
  zweite Spalte („gehört“, „Kontakte von“) weit rechts und in jeder Tabelle woanders – sie soll deutlich näher an
  der ersten Spalte stehen.
- Überschriften: jedes `h4` in `#einst-inhalt` ist ein Balken von Rand zu Rand (`margin: … -12px`, Farbe `--pl-kopf`
  wie `.pl-titel` in den Erklärungen). `h4` außerhalb der Einstellungen (Reiter „Sperrliste“) bleibt, wie es ist.
- Personen: `.pl-einst .person-karte` mit 2 px Rahmen, 38 % der Schriftfarbe (vorher 1 px `--rand`).
- Zuordnung: die Tabellen tragen `tbl zu`; die Spaltenbreite von 1.13.1 (`min(300px, 46%)`) wirkte im Browser nicht –
  seit 1.13.5 feste Spalten, siehe „Zuordnung in zwei festen Spalten“. Neue Tabellen in der Zuordnung ebenso
  kennzeichnen.
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Tests: Block „Einstellungen übersichtlicher“ in
  `tests/karte_test.mjs`. Nur mit den Tests geprüft, im echten Home Assistant vom Nutzer noch nicht angesehen.
- Beim Umbau der übrigen Karten auf Zahnrad/Fragezeichen gleich so übernehmen (Regel für alle peBs-Karten).

## Kräftigere Balken (ab 1.13.2)

- Wunsch des Nutzers (30.12.2026, mit Bildschirmfoto der Erklärungen in 1.13.1, „Zum Reiter „Anrufliste““ und
  „Allgemein“ eingekreist): Die Überschriften „deutlich dunkler“, damit es „wirklich richtige Balken sind, die den
  Bereich so richtig unterbrechen“. 17 % Grün hob sich vom Grund (9 %) kaum ab.
- `--pl-kopf` jetzt: Erklärungen 46 % Grün (vorher 17 %), Einstellungen 28 % Schriftfarbe (vorher 11 %) – beides mit
  dem Kartenhintergrund gemischt, damit helles und dunkles Design passen. Die Schrift bleibt `--ink`, jetzt fett (700).
- Stufen in den Erklärungen: Grund 9 %, Überschrift 46 %; Kopf- und Fußzeile seit 1.13.3 in der vollen Rahmenfarbe
  (siehe unten). Test „Kräftigere Balken“.
- Gilt über dieselbe Variable auch für die Überschriften der Einstellungen (`h4` in `#einst-inhalt`).
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Nur mit den Tests geprüft; ob die Stärke passt, sagt der Nutzer.
- Beim Umbau der übrigen Karten auf Zahnrad/Fragezeichen gleich mit diesen Werten übernehmen.

## Kopf- und Fußzeile in der Rahmenfarbe (ab 1.13.3)

- Wunsch des Nutzers (30.12.2026, mit Bildschirmfoto, Kopf- und Fußzeile beider Bereiche eingekreist): Die Zeile oben
  („Erklärungen“ / „Einstellungen“) und die Zeile unten zum Schließen sollen dieselbe Farbe haben wie die 2 px
  Rahmenlinie – dann gehören sie sichtbar zum Rahmen, und die Balken der Überschriften heben sich besser ab.
- `.pl-zu` hat `background: var(--pl-farbe)` (grün bei den Erklärungen, orange bei den Einstellungen) und weiße Schrift
  (`#fff`, 600; unten 500) – fest weiß, weil `--ink` im hellen Design auf der vollen Farbe zu dunkel wirkt und im
  dunklen ohnehin hell ist. Die Variable `--pl-zeile` gibt es nicht mehr.
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Nur mit den Tests geprüft; ob Weiß auf Orange gut lesbar ist,
  sagt der Nutzer (Ausweg: dunkle Schrift nur in `.pl-einst .pl-zu`).
- Beim Umbau der übrigen Karten auf Zahnrad/Fragezeichen gleich so übernehmen; „peBs Menü-Zahlen“ (www) hat noch die
  alte, etwas dunklere Zeile.

## Einstellungen in Blau (ab 1.13.4)

- Wunsch des Nutzers (30.12.2026, mit Bildschirmfoto der Einstellungen in 1.13.3): Umrahmung, Kopf- und Fußzeile der
  Einstellungen nicht orange, sondern blau. Wo oben „orange“ für den Einstellungsbereich steht, gilt jetzt Blau.
- `.pl { --pl-farbe: #1976d2 }` (vorher `--accent-color`), ebenso das offene Zahnrad (`.pl-knopf.einst.an`). Fester
  Wert statt `--primary-color`: Weiß bleibt darauf in hellem und dunklem Design gut lesbar, und der Bereich hebt sich
  von Links und Knöpfen in der Designfarbe ab. Die Erklärungen bleiben grün.
- Orange bleibt: Punkt am Zahnrad (ungespeicherte Änderungen, `.pl-punkt`), Speicherleiste, orange Zahlen.
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Nur mit den Tests geprüft, das Urteil des Nutzers steht aus.
- Beim Umbau der übrigen Karten auf Zahnrad/Fragezeichen gleich Blau nehmen; „peBs Menü-Zahlen“ (www) hat noch Orange.

## Zuordnung in zwei festen Spalten (ab 1.13.5)

- Wunsch des Nutzers (30.12.2026, 19:06, mit Bildschirmfoto der Zuordnung in 1.13.3): Die Spalten stimmten noch nicht –
  „gehört“, „Kontakte von“ und die Angaben der festgelegten Nummern begannen in jeder Tabelle weiter rechts
  (treppenartig). Links soll die Überschrift bzw. Bezeichnung stehen, rechts der Inhalt, in jeder Reihe linksbündig
  an derselben Stelle der zweiten Spalte.
- Ursache: Die Regel aus 1.13.1 hatte keine Wirkung. Im Browser gilt eine Spaltenbreite mit `min()`/`calc()` und
  Prozent als `auto`, und `td.zuord` war selbst ein Flex-Kasten (`display: flex`) und damit keine Tabellenzelle mehr.
  Die Tests mit dem Ersatz-DOM konnten das nicht sehen.
- Jetzt: `table.tbl.zu { table-layout: fixed }`, erste Spalte fest `300px` (bis 700 px Bildbreite `44%`), die zweite
  nimmt den Rest. Der Inhalt der zweiten Zelle steht in `<div class="zuord">` (Flex-Kasten **in** der Zelle). Alle vier
  Tabellen haben genau zwei Spalten; „Festgelegte Nummern“ hat die Überschrift „Meldung“, der Papierkorb steht direkt
  hinter dem Text in derselben Zelle (`zu3` gibt es nicht mehr).
- Regel für weitere Tabellen dieser Art (auch in anderen peBs-Karten): nie `display: flex` auf `td`/`th`, keine
  Spaltenbreite mit `min()`/`calc()` + Prozent; feste Spalten mit `table-layout: fixed`.
- Erklärt zugeklappt unter „Fragezeichen und Zahnrad“. Tests: Block „Einstellungen übersichtlicher“ in
  `tests/karte_test.mjs`. Zusätzlich im echten Browser (Chrome) mit dem Stil der Karte nachgemessen: zweite Spalte in
  allen vier Tabellen an derselben Stelle (Breite 2100 und 1000: 300 px, Breite 400: 44 %), kein Überlauf. Im echten
  Home Assistant vom Nutzer noch nicht angesehen.

## Volle Breite (ab 1.14.0)

Regel des Nutzers (30.12.2026) für alle peBs-Karten: Die Karte nutzt immer die ganze Breite (100 %), passend zum Gerät.
Keine feste Höchstbreite (`max-width` in Pixeln) und kein `margin: 0 auto` am äußeren Rahmen der Karte (`:host`, `ha-card`,
äußerster Behälter). Begrenzt werden dürfen nur einzelne Teile im Inneren (Fenster, Hinweiszettel, Fließtext, einzelne Felder).
Im Dashboard steht eine Karte, die allein auf einer Ansicht ist, in einer Ansicht vom Typ `panel` – eine Abschnitts-Ansicht
(`sections`) begrenzt die Breite selbst. In der Karte zugeklappt erklärt („Volle Breite“).

## Aussehen wie der gemeinsame Baustein (ab 1.15.0)

- Wunsch des Nutzers (31.12.2026): Fragezeichen und Zahnrad überall gleich. Die übrigen Karten nutzen den Baustein `PebsLeiste`
  (Vorlage peBs-ha-update-ueberwachung, Stand peBs YouTube-Serien 1.26.5). Diese Karte war das Muster und behält ihre eigene
  Umsetzung (`#leiste`, `#hilfe`, `#einst`, `_bereichZeichnen` – zeichnet in Teilen, die Tests hängen daran); angeglichen ist
  das Aussehen: aufklappbare Zeilen hinterlegt (`--pl-zeile`, `--pl-zeile-offen`) und schmaler, keine feinen Trennlinien,
  kein Leerraum vor den Überschriften-Balken, Versionsnummer in der Kopfzeile (`.pl-version`; die Zeile unter „Stand“ ist weg).
- Ändert sich das Aussehen im Baustein `PebsLeiste`, die Stilregeln hier von Hand nachziehen (Block „ab 1.15.0“ in `_css`).
  Ein Wechsel auf den Baustein selbst ist offen – nur nötig, wenn er Funktionen bekommt, die es hier nicht gibt.
- Nur mit den Tests geprüft (`pytest`, `node tests/karte_test.mjs`), nicht im Bild.

## Signierte Links gelten mindestens eine Stunde (ab 1.15.1, Regel für alle peBs-Karten)

- Anlass 2.1.2027: Vorschauen luden mit `auth/sign_path` und `expires: 120`; die Abrufe kamen erst nach Ablauf an. Home
  Assistant zählt jeden abgelaufenen Link als falsche Anmeldung (`http.ban`) und sperrte die Internet-Adresse des Hauses
  (403 in der App, für alle Geräte im WLAN über Nabu Casa). Deshalb nie kürzer als `expires: 3600`.
- Die Sperre steht in `/config/ip_bans.yaml` und bleibt über einen Neustart bestehen; aufgehoben ist sie erst, wenn der
  Eintrag dort gelöscht und Home Assistant danach neu gestartet ist.

## Aufklappen statt Springen, Doppelpfeil an jeder Zeile (ab 1.16.0)

- Regeln des Nutzers (2.1.2027) für alle peBs-Karten: (1) „So wenig wie möglich rumspringen“ – was er antippt, öffnet sich
  genau dort als aufklappender Bereich; springen darf nur der Weg in den Persönlichen Berater. (2) Jede aufklappbare Zeile
  hat rechts einen Doppelpfeil (kein einfacher Pfeil links – der sieht aus wie ein Haken), reagiert auf ganzer Breite und
  hat unten eine Zeile „Zuklappen“, ebenfalls auf ganzer Breite.
- Baustein `PebsKlappen` (Stand 02.01.2027, gleich in allen Karten) kann das auch für Bereiche mit eigenem Verfahren:
  `${PebsKlappen.kopf(offen)}` in die Zeile oben (`kopf(offen, true)` mit dem Wort „aufklappen“, `kopf(offen, false, true)`,
  wenn der Inhalt in derselben Zeile steckt), `${PebsKlappen.fuss('data-aktion="…"')}` ans Ende mit denselben data-Angaben,
  `${PebsKlappen.kopfKlein(offen)}` an kleine Knöpfe. Keine eigenen `mdi:chevron-up/down` mehr in solche Zeilen.
- Gesperrter Anruf: „Sperrliste zeigen“ (Aktion `sperr-auf`, Zustand `this._sperrAuf` = Schlüssel des Anrufs) klappt die Liste am Anruf auf.
  `_sperrTabelle(norm)` zeichnet sie dort und im Reiter; mit `norm` steht der Eintrag oben, der diese Nummer sperrt (genaue Nummer vor
  Bereich, wie `logik.sperre_finden`). Der Reiter „Sperrliste“ bleibt für die ganze Liste und das Sperren von Hand.

## Rückweg aus dem peBs Assistenten (Erklärung ab 1.16.1)

- Regel des Nutzers vom 2.1.2027 für alle peBs-Karten: Ein Sprung in den Berater endet genau beim Eintrag, „Zurück zu …“ und die
  Zurück-Geste führen wieder an dieselbe Stelle hier – ist der Eintrag dort erledigt, zum nächsten.
- Das macht allein `pebs-rueckweg.js` im Repo peBs-ha-assistent (ab 1.126.0, Abschnitt „Sprung direkt zum Eintrag“ in dessen
  CLAUDE.md); hier ist dafür kein Code nötig. Voraussetzung: Der Knopf trägt die Kennung in einem `data-`Merkmal, und dieselbe geht
  als `eintrag` an `oeffnen`. Neue Felder für Reiter oder Filter dort in `FELDER` aufnehmen oder in `pebsZustand()` nennen.
- Erklärt hinter dem Fragezeichen („Sprung in den Berater – und genau dorthin zurück“); `werkzeuge/karten_pruefen.py` prüft das.
