// Karte ohne Browser durchspielen: alle Reiter mit der Beispiel-Ansicht aus tests/test_kern.py zeichnen und prüfen,
// dass nichts abstürzt und das Wichtigste drinsteht. Aufruf: node tests/karte_test.mjs (nach python -m pytest tests).
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const quelle = fs.readFileSync(new URL("../custom_components/pebs_fritzbox/frontend/pebs-fritzbox-karte.js", import.meta.url), "utf8");
const ansicht = JSON.parse(fs.readFileSync(new URL("./beispiele/ansicht.json", import.meta.url), "utf8"));
// Die Beispiel-Anrufe haben feste Zeiten: Die Uhr der Karte steht eine Stunde nach dem letzten Anruf – sonst fehlt
// „Heute“ an jedem anderen Tag als dem, an dem tests/beispiele/ansicht.json entstanden ist.
const JETZT = Math.max(...ansicht.anrufe.map((a) => Date.parse(a.zeit)).filter((z) => !Number.isNaN(z))) + 3600000;
class FesteUhr extends Date {
  constructor(...a) { if (a.length) super(...a); else super(JETZT); }
  static now() { return JETZT; }
}

class Element {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase();
    this.dataset = {};
    this.attributes = [];
    this._html = "";
    this._teile = {};
    this.style = {};
    this.classList = { add() {}, remove() {}, contains: () => false, toggle() {} };
  }
  set innerHTML(h) { this._html = String(h); this._teile = {}; }
  get innerHTML() { return this._html; }
  querySelector(sel) {
    const m = /\[data-teil="([^"]+)"\]/.exec(sel);
    if (m) return (this._teile[m[1]] ||= new Element());
    return null;
  }
  querySelectorAll() { return []; }
  getElementById() { return null; }
  addEventListener() {}
  removeEventListener() {}
  contains() { return false; }
  closest() { return null; }
  appendChild(c) { return c; }
  setAttribute() {}
  getAttribute() { return null; }
  remove() {}
}

class ShadowRoot extends Element {
  constructor() { super("#shadow"); this.adoptedStyleSheets = []; this.activeElement = null; this.ids = {}; }
  set innerHTML(h) { this._html = String(h); this.ids = { kopf: new Element(), klingelt: new Element(), tabs: new Element(), inhalt: new Element() }; }
  get innerHTML() { return this._html; }
  getElementById(id) { return this.ids[id] || null; }
  querySelector(sel) {
    const m = /#inhalt \[data-teil="([^"]+)"\]/.exec(sel);
    return m ? this.ids.inhalt?.querySelector(`[data-teil="${m[1]}"]`) : null;
  }
  getSelection() { return { rangeCount: 0, isCollapsed: true, toString: () => "" }; }
}

let Karte = null;
const welt = {
  console, setTimeout, clearTimeout, setInterval: () => 1, clearInterval() {}, Promise, Date: FesteUhr, Intl, JSON, Math, Number, String, Array, Object, Set, Map, WeakMap, RegExp, Error, encodeURIComponent, decodeURIComponent, isNaN, parseFloat, parseInt,
  HTMLElement: class { attachShadow() { this.shadowRoot = new ShadowRoot(); return this.shadowRoot; } },
  customElements: { define(name, k) { if (name === "pebs-fritzbox-karte") Karte = k; }, get: () => undefined },
  CSSStyleSheet: class { replaceSync() {} },
  navigator: { userAgent: "node", clipboard: { writeText: async () => {} } },
  location: { pathname: "/", search: "", origin: "http://ha.test" },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  document: { createElement: (t) => new Element(t), addEventListener() {}, getSelection: () => ({ rangeCount: 0, isCollapsed: true, removeAllRanges() {} }), body: new Element("body") },
};
welt.window = welt;
welt.window.addEventListener = () => {};
welt.window.customCards = [];
vm.createContext(welt);
vm.runInContext(quelle, welt, { filename: "pebs-fritzbox-karte.js" });
assert.ok(Karte, "Karte nicht angemeldet");
assert.equal(welt.window.customCards[0].name, "peBs FRITZ!Box-Infos");

const aufrufe = [];
const hass = {
  config: { time_zone: "Europe/Berlin" },
  themes: { darkMode: false },
  services: { pebs_assistent: { frage: {} } },
  connection: { subscribeMessage: async () => () => {} },
  callWS: async (msg) => { aufrufe.push(msg); return msg.type === "pebs_fritzbox/daten" ? ansicht : { response: { ok: true } }; },
};

const karte = new Karte();
karte.setConfig({});
karte.hass = hass;
await new Promise((r) => setTimeout(r, 20));
assert.ok(karte._d, "Daten nicht geladen");

const html = (teile) => teile.map(([, h]) => h).join("\n");
const pruefen = (tab, worte) => {
  karte._tab = tab;
  const teile = karte._inhalt();
  assert.ok(Array.isArray(teile) && teile.length, `Reiter ${tab}: keine Teile`);
  const text = html(teile);
  for (const w of worte) assert.ok(text.includes(w), `Reiter ${tab}: „${w}“ fehlt`);
  assert.ok(!text.includes("undefined"), `Reiter ${tab}: „undefined“ im HTML`);
  assert.ok(!text.includes("[object Object]"), `Reiter ${tab}: Objekt im HTML`);
  assert.ok(!/>null</.test(text), `Reiter ${tab}: „null“ im HTML`);
  karte._render();
  return text;
};
const offen = ansicht.offen;
assert.ok(offen.length >= 1, "Beispiel ohne offene Rückrufe");
const abAnruf = ansicht.anrufe.find((x) => x.ab_nachricht);
assert.ok(abAnruf, "Beispiel ohne Anruf mit Nachricht");
pruefen("anrufe", ["Heute", "Verpasst", "Ausgehend", "Oma", "→ Anna &amp; Bert", "Rückruf offen", "wird nicht gemeldet", "neue Nachricht", "Was steht in der Anrufliste?", "Wer bekommt die Meldung?", "Persönlichen Assistenten"]);
karte._auf.add(abAnruf.schluessel);
pruefen("anrufe", ["Diese Nummer", "nie melden", "Meldung an", "Nachricht anhören", "Rückruf im Assistenten"]);
karte._art = "ausgehend";
const nurAus = karte._anrufListe();
assert.ok(nurAus.includes("Oma") && !nurAus.includes("Max Muster"), "Filter Ausgehend");
karte._art = "alle";
karte._suche = "max";
assert.ok(karte._anrufListe().includes("Max Muster") && !karte._anrufListe().includes(">Oma<"), "Suche Name");
karte._suche = "9998";
assert.ok(karte._anrufListe().includes("0152 9998877"), "Suche Nummer");
karte._suche = "";
// Anrufbeantworter
pruefen("ab", ["Anrufbeantworter 1: an", "Max Muster", "neu", "Anhören", "Als gehört markieren", "Als neu markieren", "Löschen", "Alle abgehörten löschen (1)", "So funktioniert der Anrufbeantworter hier", "Rückruf offen"]);
karte._spieler = { tam: 0, index: 3, wer: "Max Muster (0170 1110001)", zeit: abAnruf.zeit, url: "/api/pebs_fritzbox/ab/0/3?authSig=x", fehler: "" };
pruefen("ab", ["<audio", "authSig=x", "In der FRITZ!Box löschen", "Läuft oben"]);
karte._abFrage = "0-3";
pruefen("ab", ["Nachricht in der FRITZ!Box löschen?"]);
karte._spieler = { tam: 0, index: 3, wer: "Max", zeit: "", url: "", fehler: "" };
pruefen("ab", ["Aufnahme wird von der FRITZ!Box geholt"]);
karte._spieler = null;
karte._abFrage = "alle";
pruefen("ab", ["abgehörte Nachricht in der FRITZ!Box löschen?"]);
karte._abFrage = null;
karte._auf.add(ansicht.anrufe.find((x) => x.gesperrt).schluessel);
const sperrbar = ansicht.anrufe.find((x) => x.sperrbar && !x.gesperrt && x.art !== "ausgehend");
karte._auf.add(sperrbar.schluessel);
pruefen("anrufe", ["In der FRITZ!Box sperren", "in der FRITZ!Box gesperrt", "Zur Sperrliste"]);
karte._sperrFrage = `anruf:${sperrbar.schluessel}`;
pruefen("anrufe", ["in der FRITZ!Box sperren?", "Abbrechen"]);
pruefen("sperrliste", ["Nummer sperren", "0152 9998877", "Werbung", "Aufheben", "So funktioniert die Sperrliste"]);
karte._sperrFrage = `liste:${ansicht.sperrliste[0].uid}`;
pruefen("sperrliste", ["Sperre für 0152 9998877 aufheben?"]);
karte._sperrFrage = null;
pruefen("einstellungen", ["Wer bekommt Meldungen?", "AnnasHandy", "★", "WhatsApp", "E-Mail", "Eigene Rufnummern", "Arbeit B", "Mobilteil Anna", "Festgelegte Nummern", "nie melden", "Erinnern nach", "Ruhezeit", "Anrufmonitor", "anna@example.org", "Zuletzt gesendet", "Speichern", "#96*5*", "Rückrufe im peBs Assistent eintragen"]);
// Einstellungen bearbeiten
karte._setzeEnt("ruhe_von", "21:30");
assert.ok(karte._geaendert, "Änderung gemerkt");
assert.ok(karte._tabsHtml().includes("•"), "Punkt am Reiter");
assert.equal(karte._ent().ruhe_von, "21:30");
const daten = karte._speicherDaten();
assert.equal(daten.personen.length, 2);
assert.equal(daten.ruhe_von, "21:30");
assert.ok(!("personen_ha" in daten));
pruefen("einstellungen", ["Nicht gespeicherte Änderungen", "Verwerfen", "erst speichern"]);
// Kopf: Rückrufe springen in den Assistenten; Reiter mit Zahl neuer Nachrichten
const kopf = karte._kopf();
assert.ok(kopf.includes("Rückrufe offen") || kopf.includes("Rückruf offen"), "Rückrufe im Kopf");
assert.ok(kopf.includes('data-aktion="assistent"') && kopf.includes("neue Nachricht") && kopf.includes("FRITZ!Box Beispiel") && kopf.includes("data-pebs-ak"), "Kopf");
assert.ok(karte._klingeltHtml().includes("Es klingelt") && karte._klingeltHtml().includes("Max Muster"), "Klingeln");
assert.ok(karte._tabsHtml().includes(`<span class="zahl warn" title="neue Nachrichten">${ansicht.ab.neu}</span>`), "Zahl am Reiter Anrufbeantworter");
assert.ok(!karte._tabsHtml().includes("Rückrufe"), "kein Reiter Rückrufe mehr");
let sprung = null;
welt.window.pebsAssistent = { oeffnen: async (h, auftrag) => { sprung = auftrag; return true; } };
assert.equal(await karte._zumAssistenten(), true);
assert.equal(sprung.ansicht, "entscheiden");
assert.equal(sprung.ziel, "pebs_fritzbox");
assert.equal(sprung.gruppe, "rueckrufe");
const alt = new Karte();
alt.setConfig({ tab: "rueckrufe" });
assert.equal(alt._tab, "anrufe", "alte Einstellung tab: rueckrufe");
// Ohne Daten und mit Fehler
const leer = new Karte();
leer.setConfig({ tab: "anrufe" });
leer._hass = hass; leer._uhr = karte._uhr;
leer._d = { ...ansicht, offen: [], erledigt: [], anrufe: [], regeln: [], protokoll: [], eigene_nummern: [], telefonbuecher: [], geraete: [], klingelt: null, ab: { tams: [], nachrichten: [], neu: 0, fehler: "Nachrichtenliste nicht lesbar" }, einstellungen: { ...ansicht.einstellungen, personen: [] }, status: { fritz: { fehler: "FRITZ!Box nicht erreichbar" }, monitor: { an: true, verbunden: false, fehler: "Anrufmonitor der FRITZ!Box ist aus" } }, zaehler: { offen: 0, heute: 0, verpasst_heute: 0 } };
for (const tab of ["anrufe", "ab", "sperrliste", "einstellungen"]) {
  leer._tab = tab;
  const t = html(leer._inhalt());
  assert.ok(!t.includes("undefined"), `leer ${tab}`);
}
leer._tab = "anrufe";
assert.ok(html(leer._inhalt()).includes("Noch niemand bekommt Meldungen") && html(leer._inhalt()).includes("Die FRITZ!Box antwortet nicht"));
leer._tab = "ab";
assert.ok(html(leer._inhalt()).includes("Keine Nachrichten") && html(leer._inhalt()).includes("Nachrichtenliste nicht lesbar"));
assert.ok(leer._kopf().includes("Anrufmonitor aus") && !leer._kopf().includes("undefined") && !leer._kopf().includes('data-aktion="assistent"'));
console.log("Karte: alle Reiter ok");
