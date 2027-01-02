/* peBs FRITZ!Box-Infos – Karte
 * Wird von der Integration ausgeliefert und auf allen Dashboards geladen: type: custom:pebs-fritzbox-karte
 * Reiter: Anrufliste (alle Anrufe der letzten 14 Tage mit Filter und Suche, je Anruf wer die Meldung bekommt und warum,
 * Regeln für eine Nummer, Nachricht abspielen), Anrufbeantworter (Nachrichten der FRITZ!Box abspielen, als gehört bzw.
 * neu markieren, in der FRITZ!Box löschen), Einstellungen (Personen mit App, WhatsApp, E-Mail und peBs Assistent,
 * Zuordnung über eigene Nummern, Telefonbücher und Telefone, was gemeldet wird, Erinnerung, Ruhezeit, Verbindung,
 * zuletzt gesendete Meldungen). Offene Rückrufe stehen im peBs Assistent unter „Zu entscheiden“ – oben springt ein
 * Knopf dorthin (window.pebsAssistent.oeffnen). Oben auch „Es klingelt“ (Anrufmonitor) und der Stand der FRITZ!Box.
 * Daten über den Websocket-Befehl pebs_fritzbox/daten, Änderungen über pebs_fritzbox/abonnieren, Aktionen über die
 * Dienste aktualisieren, regel, sperrliste, einstellungen, test, waehlen und anrufbeantworter; Aufnahmen über
 * /api/pebs_fritzbox/ab/<tam>/<nachricht> (signiert mit auth/sign_path). Jeder Reiter hat unten zugeklappte
 * Erklärungen.
 * Optionen: tab (anrufe | ab | sperrliste; einstellungen öffnet den Einstellungsbereich), titel.
 * Ab 1.12.0: Über der Karte stehen rechts ein Fragezeichen und ein Zahnrad. Das Zahnrad öffnet direkt darunter die
 * Einstellungen (früher ein Reiter), das Fragezeichen alle Erklärungen zum offenen Reiter (früher unten im Reiter).
 */
const VERSION = "1.16.1";
const DOMAIN = "pebs_fritzbox";
const HERKUNFT = "peBs FRITZ!Box-Infos";
const TABS = [
  ["anrufe", "Anrufliste", "mdi:phone-log"],
  ["ab", "Anrufbeantworter", "mdi:voicemail"],
  ["sperrliste", "Sperrliste", "mdi:phone-lock"],
];
const ART = {
  verpasst: ["Verpasst", "mdi:phone-missed", "rot"],
  ab: ["Anrufbeantworter", "mdi:voicemail", "orange"],
  abgewiesen: ["Abgewiesen", "mdi:phone-cancel", "grau"],
  angenommen: ["Angenommen", "mdi:phone-incoming", "gruen"],
  ausgehend: ["Ausgehend", "mdi:phone-outgoing", "blau"],
};
const KANAL = { app: ["App", "mdi:cellphone"], whatsapp: ["WhatsApp", "mdi:whatsapp"], mail: ["E-Mail", "mdi:email-outline"], start: ["Start", "mdi:information-outline"] };
const MELDEN = [
  ["verpasst", "Verpasste Anrufe", "Rückruf mit Erinnerung"],
  ["ab", "Anrufe beim Anrufbeantworter", "Rückruf mit Erinnerung – mit Hinweis, ob jemand draufgesprochen hat"],
  ["abgewiesen", "Abgewiesene Anrufe", "von der FRITZ!Box gesperrt oder abgelehnt – meist Werbung"],
  ["anonym", "Unterdrückte Nummern", "nur eine Info, ein Rückruf ist nicht möglich"],
  ["angenommen", "Angenommene Anrufe", "nur eine Info an die zugeordnete Person"],
];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const norm = (s) => String(s ?? "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
const ziffern = (s) => String(s ?? "").replace(/\D/g, "");
const slug = (s) => norm(s).replace(/ß/g, "ss").replace(/[^a-z0-9]+/g, "").slice(0, 20);
const namen = (liste) => { const l = (liste || []).filter(Boolean); return l.length < 2 ? (l[0] || "") : `${l.slice(0, -1).join(", ")} & ${l[l.length - 1]}`; };

/* Zeiten immer in der Zeitzone von Home Assistant anzeigen */
class Uhr {
  constructor(zone) { this.zone = zone || undefined; this.f = {}; }
  _fmt(name, opt) {
    if (!this.f[name]) this.f[name] = new Intl.DateTimeFormat("de-DE", { timeZone: this.zone, ...opt });
    return this.f[name];
  }
  teile(iso) {
    if (!iso) return null;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return null;
    const t = {};
    for (const p of this._fmt("alles", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", weekday: "short", hourCycle: "h23" }).formatToParts(d)) t[p.type] = p.value;
    return t;
  }
  tag(iso) { const t = this.teile(iso); return t ? `${t.year}-${t.month}-${t.day}` : ""; }
  uhrzeit(iso) { const t = this.teile(iso); return t ? `${t.hour}:${t.minute}` : ""; }
  tagText(iso) {
    const t = this.teile(iso);
    if (!t) return "";
    const heute = this.tag(new Date().toISOString());
    const gestern = this.tag(new Date(Date.now() - 86400000).toISOString());
    const tag = `${t.year}-${t.month}-${t.day}`;
    if (tag === heute) return "heute";
    if (tag === gestern) return "gestern";
    return `${t.weekday.replace(".", "")} ${t.day}.${t.month}.`;
  }
  wann(iso) { const t = this.tagText(iso); return t ? `${t} ${this.uhrzeit(iso)}` : ""; }
  vor(iso) {
    if (!iso) return "";
    const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
    if (Number.isNaN(s)) return "";
    if (s < 0) return `in ${Math.max(1, Math.round(-s / 60))} Min.`;
    if (s < 60) return "gerade eben";
    if (s < 3600) return `vor ${Math.round(s / 60)} Min.`;
    if (s < 86400) return `vor ${Math.round(s / 3600)} Std.`;
    return this.wann(iso);
  }
}

// ------------------------------------------------------------------ Position halten (gleich in allen peBs-Karten)
// Was man antippt, bleibt beim Neuzeichnen der Karte genau an seiner Stelle auf dem Bildschirm – auch wenn sie kurz
// nachlädt (solange hält die Karte ihre Höhe). Verschwindet es (z. B. ein erledigter Eintrag), rückt das Nächste an
// seine Stelle. Zeichnet die Karte ohne Tippen neu (neue Daten), bleibt stehen, was oben im Bild ist. Rollt man selbst
// (Wischen, Mausrad, Tasten), tippt man außerhalb der Karte oder ändert sich die Größe des Bildes (Tastatur auf dem
// Handy), hält der Baustein nichts mehr fest; Elemente in einem Fenster über der Seite hält er nie. Von selbst rollt
// eine Karte nie mehr ganz nach oben: PebsPosition.zeigen(el) bringt Aufgeklapptes nur so weit ins Bild, dass sein
// Anfang zu sehen ist ({ ganz: true }: das ganze Element, wenn es passt); nur Sprünge aus einer anderen Karte dürfen
// mit { oben: true } an den oberen Rand. Erkannt werden Elemente am Merkmal (data-…, id, name, for, href; sonst Tag und
// Klassen) und ihrer Nummer darunter – so übersteht der Halt das Neuzeichnen (innerHTML).
// „Weitere zeigen“ (Attribut data-pebs-weiter am Knopf, bei Umschaltern nur im zugeklappten Zustand): gehalten wird,
// was über dem Knopf steht, nicht der Knopf oder das Nächste – neue Zeilen wachsen nach unten, die Ansicht bleibt stehen.
// Einbinden: PebsPosition.anbinden(this.shadowRoot) direkt nach attachShadow; mehrfaches Anbinden schadet nicht.
class PebsPosition {
  static anbinden(wurzel) {
    if (!wurzel || typeof MutationObserver === "undefined" || typeof wurzel.addEventListener !== "function") return null;
    let p = PebsPosition.gebunden.get(wurzel);
    if (!p) {
      try {
        p = new PebsPosition(wurzel);
      } catch (_e) {
        return null; // Tests ohne echtes DOM: ohne Halt
      }
      PebsPosition.gebunden.set(wurzel, p);
    }
    return p;
  }

  // Element ins Bild bringen, ohne zu springen: nur wenn sein Anfang nicht zu sehen ist, und nur so weit wie nötig.
  static zeigen(el, { oben = false, ganz = false, glatt = true } = {}) {
    if (!el?.isConnected || typeof el.getBoundingClientRect !== "function") return;
    for (const w of [el.shadowRoot, el.getRootNode?.()]) {
      const p = w && PebsPosition.gebunden.get(w);
      if (!p) continue;
      p.loslassen(); // die Karte will selbst dorthin – nichts mehr festhalten …
      p.frei = Date.now() + 1200; // … auch nicht beim gleich folgenden Neuzeichnen
    }
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return;
    const kopf = PebsPosition.kopf(el);
    const hoehe = window.innerHeight || document.documentElement.clientHeight || 0;
    let dy = 0;
    if (oben || r.top < kopf) dy = r.top - kopf - 8;
    else {
      // so viel vom Anfang soll zu sehen sein: ein Drittel des Bildes – mit ganz das ganze Element, wenn es passt
      const passt = ganz && r.height <= hoehe - kopf - 16;
      const anfang = passt ? r.height : Math.min(r.height, Math.max(80, (hoehe - kopf) * 0.33));
      if (r.top + anfang > hoehe) dy = Math.min(r.top + anfang - hoehe + 8, r.top - kopf - 8);
    }
    if (Math.abs(dy) >= 1) PebsPosition.rollen(el, dy, glatt);
  }

  // Unterkante der Kopfleiste von Home Assistant (Titel und Tabs) – darunter beginnt das Sichtbare
  static kopf(start) {
    let n = start;
    for (let i = 0; i < 40 && n; i += 1) {
      const host = n.getRootNode?.()?.host;
      if (!host) break;
      if (host.localName === "hui-root") {
        const r = host.shadowRoot?.querySelector(".header")?.getBoundingClientRect();
        if (r) return r.height > 0 ? Math.max(0, r.bottom) : 0;
        break;
      }
      n = host;
    }
    try {
      const h = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-height"));
      return Number.isFinite(h) && h > 0 ? h : 56;
    } catch (_e) {
      return 56;
    }
  }

  // Der Bereich, in dem die Karte rollt (in Home Assistant meist die ganze Seite)
  static rollbar(start) {
    for (let n = start; n;) {
      n = n.assignedSlot || n.parentElement || n.parentNode?.host || null;
      if (!n || n === document.body || n === document.documentElement) break;
      let oy = "";
      try {
        oy = getComputedStyle(n).overflowY;
      } catch (_e) {
        oy = "";
      }
      if (["auto", "scroll", "overlay"].includes(oy) && n.scrollHeight > n.clientHeight + 1) return n;
    }
    return document.scrollingElement || document.documentElement;
  }

  // Rollen; gibt den Bereich zurück und wie weit er sich (sofort) bewegt hat
  static rollen(start, dy, glatt = false) {
    const s = PebsPosition.rollbar(start);
    const vorher = s.scrollTop;
    let ruhig = false;
    try {
      ruhig = matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch (_e) {
      ruhig = false;
    }
    try {
      s.scrollBy({ top: dy, behavior: glatt && !ruhig ? "smooth" : "instant" });
    } catch (_e) {
      s.scrollTop += dy;
    }
    return { s, bewegt: s.scrollTop - vorher };
  }

  // Merkmal eines Elements, das das Neuzeichnen übersteht (leer: keins)
  static merkmal(el) {
    if (!el || el.nodeType !== 1 || !el.attributes) return "";
    const teile = [];
    for (const a of el.attributes) {
      const stark = (a.name.startsWith("data-") && !a.name.startsWith("data-pebs")) ||
        ["id", "name", "for", "href"].includes(a.name);
      if (stark && a.value.length <= 300) teile.push(`[${a.name}="${window.CSS.escape(a.value)}"]`);
    }
    if (teile.length) return el.localName + teile.join("");
    const klassen = [...(el.classList || [])].filter((k) => !/^(auf|zu|offen|aktiv|an|aus|busy|laeuft|neu|gewaehlt|markiert)$/.test(k));
    return klassen.length ? el.localName + klassen.map((k) => `.${window.CSS.escape(k)}`).join("") : "";
  }

  static global() {
    if (PebsPosition.angemeldet) return;
    PebsPosition.angemeldet = true;
    const nutzer = () => {
      const t = Date.now();
      for (const p of PebsPosition.alle) {
        if (!p.wurzel.host?.isConnected) PebsPosition.alle.delete(p); // kommt beim nächsten Tippen wieder dazu
        p.bewegt = t;
        p.loslassen();
      }
    };
    let startY = null;
    window.addEventListener("wheel", nutzer, { passive: true, capture: true });
    window.addEventListener("touchstart", (ev) => { startY = ev.touches?.[0]?.clientY ?? null; }, { passive: true, capture: true });
    window.addEventListener("touchmove", (ev) => {
      const y = ev.touches?.[0]?.clientY;
      if (startY === null || y === undefined || Math.abs(y - startY) > 10) nutzer(); // kleines Zittern beim Tippen zählt nicht
    }, { passive: true, capture: true });
    window.addEventListener("keydown", (ev) => {
      const t = ev.composedPath?.()[0];
      if (t && (t.isContentEditable || ["input", "textarea", "select"].includes(t.localName))) return;
      if (["PageDown", "PageUp", "ArrowDown", "ArrowUp", "Home", "End", " "].includes(ev.key)) nutzer();
    }, true);
    // Ein Tipp außerhalb einer Karte (auch auf die Bildlaufleiste) beendet ihren Halt
    window.addEventListener("pointerdown", (ev) => {
      const pfad = ev.composedPath?.() || [];
      for (const p of PebsPosition.alle) if (!pfad.includes(p.wurzel)) p.loslassen();
    }, { passive: true, capture: true });
    // Tastatur auf dem Handy, Drehen, anderes Fenster: das Bild ändert sich – der Browser rollt dann selbst
    window.addEventListener("resize", nutzer, { passive: true });
    window.visualViewport?.addEventListener("resize", nutzer, { passive: true });
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.halt = null; // nach dem Tippen: { kette, seit, ende, max, hoehe }
    this.oben = null; // ohne Tippen: was oben im Bild ist
    this.bewegt = 0;
    this.gerollt = 0;
    this.min = null;
    this.box = null;
    this.uhr = null;
    this.bild = 0;
    this.frei = 0; // bis dahin hält der Baustein nichts fest (die Karte rollt selbst, zeigen)
    const merken = (ev) => this.tippen(ev);
    wurzel.addEventListener("pointerdown", merken, true);
    wurzel.addEventListener("click", merken, true);
    wurzel.addEventListener("change", merken, true);
    wurzel.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") merken(ev); }, true);
    PebsPosition.global();
    this.zeichnenAbfangen();
    this.beob = new MutationObserver(() => this.neu());
    this.beob.observe(wurzel, { childList: true, subtree: true });
  }

  // Zeichnet die Karte alles neu (wurzel.innerHTML = …), ist die neue ha-card einen Moment lang leer. Der Browser
  // rollte dann ganz nach oben. Deshalb vorher die Höhe festhalten; neu() gibt sie wieder frei.
  zeichnenAbfangen() {
    const art = typeof ShadowRoot === "undefined" ? null : Object.getOwnPropertyDescriptor(ShadowRoot.prototype, "innerHTML")
      || Object.getOwnPropertyDescriptor(window.Element?.prototype || {}, "innerHTML");
    if (!art?.set || !(this.wurzel instanceof ShadowRoot)) return;
    const p = this;
    Object.defineProperty(this.wurzel, "innerHTML", {
      configurable: true,
      get() { return art.get.call(this); },
      set(html) {
        const host = this.host;
        if (!p.min && host?.isConnected && host.style) {
          const h = host.getBoundingClientRect().height;
          if (h && PebsPosition.rollbar(host).scrollTop >= 1) {
            p.min = { alt: host.style.minHeight };
            host.style.minHeight = `${Math.round(h)}px`;
          }
        }
        art.set.call(this, html);
      },
    });
  }

  // Die neue ha-card, solange sie ihren Inhalt noch nicht zeigt (Lit zeichnet erst im nächsten Schritt)
  unfertig() {
    const k = this.wurzel.querySelector("ha-card");
    return k?.shadowRoot && !k.shadowRoot.querySelector("slot") ? k : null;
  }

  tippen(ev) {
    const jetzt = Date.now();
    if (ev.type !== "pointerdown" && this.halt && jetzt - this.halt.seit < 800) return; // schon gemerkt
    const host = this.wurzel.host;
    if (!host?.isConnected) return;
    const pfad = ev.composedPath?.() || [];
    const ziel = pfad.find((n) => n?.nodeType === 1 && n.getRootNode?.() === this.wurzel);
    const kette = [];
    for (let el = ziel; el && kette.length < 8; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) kette.push(k);
    }
    // Eindeutige Merkmale (data-…, id) zuerst: Klassen allein treffen nach dem Aufklappen leicht die nächste Zeile
    kette.sort((a, b) => b.sel.includes("[") - a.sel.includes("["));
    const oben = this.obenFinden();
    if (oben) kette.push(oben); // zur Not: was oben im Bild ist
    const weiter = pfad.find((n) => n?.nodeType === 1 && n.hasAttribute?.("data-pebs-weiter"));
    const fest = weiter ? this.darueber(weiter) : null;
    if (fest) kette.splice(0, kette.length, fest);
    if (!kette.length) return;
    PebsPosition.alle.add(this);
    this.anschliessen();
    this.mindestEnde();
    this.halt = { kette, seit: jetzt, ende: jetzt + PebsPosition.FENSTER, max: jetzt + PebsPosition.MAX,
      hoehe: host.getBoundingClientRect().height || 0 };
    this.wecker();
  }

  // Was über einem Knopf „Weitere zeigen“ steht (am Knopf hochsteigen, bis davor etwas mit Merkmal kommt)
  darueber(knopf) {
    for (let n = knopf; n && n.getRootNode?.() === this.wurzel; n = n.parentElement) {
      const oben = n.getBoundingClientRect().top;
      for (let v = n.previousElementSibling; v; v = v.previousElementSibling) {
        const k = v.getBoundingClientRect().bottom <= oben + 1 ? this.eintrag(v) : null;
        if (k) return { ...k, danach: null, davor: null };
      }
    }
    return null;
  }

  eintrag(el) {
    const sel = PebsPosition.merkmal(el);
    if (!sel) return null;
    const r = el.getBoundingClientRect();
    if (!r.height && !r.width) return null;
    return { sel, nr: this.nummer(el, sel), top: r.top, danach: this.nachbar(el, "nextElementSibling"),
      davor: this.nachbar(el, "previousElementSibling") };
  }

  nachbar(el, richtung) {
    let n = el[richtung];
    for (let i = 0; n && i < 6; i += 1, n = n[richtung]) {
      const sel = PebsPosition.merkmal(n);
      const r = n.getBoundingClientRect();
      if (sel && (r.height || r.width)) return { sel, nr: this.nummer(n, sel), top: r.top };
    }
    return null;
  }

  nummer(el, sel) {
    try {
      return Math.max(0, [...this.wurzel.querySelectorAll(sel)].indexOf(el));
    } catch (_e) {
      return 0;
    }
  }

  finden(sel, nr) {
    try {
      return this.wurzel.querySelectorAll(sel)[nr] || null;
    } catch (_e) {
      return null;
    }
  }

  // Nach dem Neuzeichnen (MutationObserver – noch vor dem nächsten Bild)
  neu(versuch = 0) {
    const jetzt = Date.now();
    if (this.halt && jetzt > this.halt.ende) this.loslassen(false);
    const host = this.wurzel.host;
    if (!host?.isConnected) {
      this.mindestEnde();
      return;
    }
    const karte = versuch < 5 ? this.unfertig() : null;
    if (karte) { // erst messen, wenn die ha-card fertig ist – noch vor dem nächsten Bild, notfalls im nächsten
      const weiter = () => this.neu(versuch + 1);
      if (versuch < 4) Promise.resolve(karte.updateComplete).then(weiter, weiter);
      else requestAnimationFrame(weiter);
      return;
    }
    PebsPosition.alle.add(this);
    this.anschliessen(); // ab jetzt merkt sich der Baustein beim Rollen, was oben im Bild ist
    if (jetzt < this.frei) {
      // die Karte rollt gerade selbst (zeigen) – nichts festhalten
    } else if (this.halt) {
      this.halt.ende = Math.min(this.halt.max, Math.max(this.halt.ende, jetzt + PebsPosition.NACHLAUF));
      this.mindestHalten(); // erst die Höhe halten, dann messen – sonst rollt der Browser schon nach oben
      if (this.halten(this.halt.kette, true)) this.mindestEnde();
      this.wecker();
    } else if (this.oben && jetzt - this.bewegt > 400 && jetzt - this.gerollt > 200) {
      this.halten([this.oben], false); // nicht, während die Seite noch rollt (Schwung nach dem Wischen)
    }
    if (!this.halt) this.mindestEnde();
    this.oben = this.obenFinden();
  }

  halten(kette, tipp) {
    for (const k of kette) {
      let el = this.finden(k.sel, k.nr);
      let soll = k.top;
      if (!el && k.danach) el = this.finden(k.danach.sel, k.danach.nr); // das Nächste rückt an die Stelle
      if (!el && k.davor) {
        el = this.finden(k.davor.sel, k.davor.nr);
        soll = k.davor.top;
      }
      if (!el) continue;
      const r = el.getBoundingClientRect();
      if (!r.height && !r.width) continue;
      const dy = r.top - soll;
      if (Math.abs(dy) < 1) return true;
      const { s, bewegt } = PebsPosition.rollen(this.wurzel.host, dy, false);
      if (Math.abs(bewegt) >= 1 && Math.abs(el.getBoundingClientRect().top - r.top) < 0.5) {
        // bleibt beim Rollen stehen (z. B. in einem Fenster über der Seite): zurück, das Nächste versuchen
        try {
          s.scrollBy({ top: -bewegt, behavior: "instant" });
        } catch (_e) {
          s.scrollTop -= bewegt;
        }
        continue;
      }
      return true;
    }
    return !tipp;
  }

  // Was oben im Bild ist (nur wenn die Karte oben aus dem Bild ragt)
  obenFinden() {
    const host = this.wurzel.host;
    if (!host?.isConnected || typeof this.wurzel.elementFromPoint !== "function") return null;
    const kopf = PebsPosition.kopf(host);
    const h = host.getBoundingClientRect();
    if (h.top >= kopf || h.bottom <= kopf + 20) return null;
    const x = Math.min(Math.max(h.left + h.width / 2, 1), (window.innerWidth || 1) - 1);
    let el = this.wurzel.elementFromPoint(x, kopf + 12);
    for (; el && el.getRootNode?.() === this.wurzel; el = el.parentElement) {
      const k = this.eintrag(el);
      if (k) return k;
    }
    return null;
  }

  anschliessen() {
    const s = PebsPosition.rollbar(this.wurzel.host);
    if (s === this.box) return;
    const auf = s === document.scrollingElement || s === document.documentElement ? window : s;
    if (this.box) (this.box === document.scrollingElement || this.box === document.documentElement ? window : this.box)
      .removeEventListener("scroll", this.beimRollen);
    this.beimRollen = this.beimRollen || (() => {
      this.gerollt = Date.now();
      if (this.bild) return;
      this.bild = requestAnimationFrame(() => {
        this.bild = 0;
        if (!this.halt) this.oben = this.obenFinden();
      });
    });
    auf.addEventListener("scroll", this.beimRollen, { passive: true });
    this.box = s;
  }

  mindestHalten() {
    const host = this.wurzel.host;
    if (this.min || !host?.style || !this.halt?.hoehe) return;
    this.min = { alt: host.style.minHeight };
    host.style.minHeight = `${Math.round(this.halt.hoehe)}px`;
  }

  mindestEnde() {
    const host = this.wurzel.host;
    if (!this.min) return;
    if (host?.style) host.style.minHeight = this.min.alt;
    this.min = null;
  }

  wecker() {
    clearTimeout(this.uhr);
    const h = this.halt;
    if (!h) return;
    this.uhr = setTimeout(() => {
      if (this.halt === h && Date.now() >= h.ende) this.loslassen();
      else if (this.halt === h) this.wecker();
    }, Math.max(50, h.ende - Date.now() + 20));
  }

  loslassen(freigeben = true) {
    this.halt = null;
    clearTimeout(this.uhr);
    if (freigeben) this.mindestEnde();
  }
}
PebsPosition.gebunden = new WeakMap();
PebsPosition.alle = new Set();
PebsPosition.angemeldet = false;
PebsPosition.FENSTER = 2500; // so lange nach dem Tippen hält der Baustein fest …
PebsPosition.NACHLAUF = 1500; // … und nach jedem Neuzeichnen noch so lange (die Antwort des Diensts kommt später) …
PebsPosition.MAX = 10000; // … höchstens aber so lange

// ------------------------------------------------------------------ Rückmeldung beim Speichern (gleich in allen peBs-Karten)
// Der gedrückte Knopf blinkt „Wird gespeichert …“, danach steht dort „✓ Gespeichert“ oder „✗ Nicht gespeichert“ mit dem
// Grund darunter. Der Zustand hängt am Merkmal des Knopfs (Aktion, Formular, Kennung, Beschriftung) und übersteht so
// das Neuzeichnen der Karte. arbeit() meldet: false = nicht gespeichert, Text = nicht gespeichert mit Grund,
// Fehler werfen = nicht gespeichert mit Fehlertext, null = abgebrochen bzw. Rückfrage (keine Anzeige),
// alles andere = gespeichert.
class PebsSpeichern {
  constructor(wurzel) {
    this.wurzel = wurzel;
    this.stand = null;
    this.geaendert = new Set();
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsSpeichern.STIL);
      wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
    } catch (e) {
      /* ohne eigenen Stil: nur der Text am Knopf wechselt */
    }
    this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
  }

  static merkmal(knopf) {
    const attr = (el) => [...el.attributes]
      .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name))
      .map((a) => `${a.name}=${a.value}`).join(",");
    const teile = [`${knopf.tagName}[${attr(knopf)}]`];
    const form = knopf.closest("form");
    if (form) {
      teile.push(`form[${attr(form)}]`);
      form.querySelectorAll('input[type="hidden"]').forEach((i) => teile.push(`${i.name}=${i.value}`));
    }
    for (let el = knopf.parentElement; el; el = el.parentElement) {
      const d = el.dataset || {};
      if (el !== form && (d.id || d.key || d.uid)) {
        teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
        break;
      }
    }
    teile.push(knopf._pebsSp ? knopf._pebsSp.text : (knopf.textContent || "").trim());
    return teile.join("|");
  }

  // arbeit ausführen und den Stand am Knopf zeigen; texte: {laeuft, ok, fehler} ersetzt die Standardtexte
  async speichern(knopf, arbeit, texte = {}) {
    if (!knopf || !knopf.isConnected) return arbeit();
    const merkmal = PebsSpeichern.merkmal(knopf);
    if (this.stand && this.stand.merkmal === merkmal && this.stand.phase === "laeuft") return undefined; // läuft schon
    this.beenden();
    const s = {
      merkmal, phase: "laeuft", grund: "",
      texte: { laeuft: "Wird gespeichert …", ok: "✓ Gespeichert", fehler: "✗ Nicht gespeichert", ...texte },
    };
    this.stand = s;
    this.anwenden();
    const beginn = Date.now();
    let ergebnis;
    let grund = "";
    try {
      ergebnis = await arbeit();
    } catch (e) {
      ergebnis = false;
      grund = String(e?.message || e || "");
    }
    if (ergebnis === null && !grund) {
      if (this.stand === s) this.beenden();
      return null;
    }
    if (typeof ergebnis === "string") grund = ergebnis;
    const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
    const rest = 450 - (Date.now() - beginn); // „Wird gespeichert …“ kurz sichtbar lassen
    if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
    if (this.stand !== s) return ergebnis;
    s.phase = ok ? "ok" : "fehler";
    s.grund = ok ? "" : grund;
    this.anwenden();
    clearTimeout(this.uhr);
    this.uhr = setTimeout(() => {
      if (this.stand === s) this.beenden();
    }, ok ? 2500 : 6000);
    return ergebnis;
  }

  anwenden() {
    const s = this.stand;
    if (!s || !this.wurzel) return;
    this.beobachter?.disconnect();
    try {
      for (const k of this.wurzel.querySelectorAll("button")) {
        const merk = k._pebsSp ? k._pebsSp.merkmal : PebsSpeichern.merkmal(k);
        if (merk === s.merkmal) this.zeigen(k, s);
      }
    } finally {
      this.beobachter?.observe(this.wurzel, { childList: true, subtree: true });
    }
  }

  zeigen(k, s) {
    if (!k._pebsSp) {
      k._pebsSp = { merkmal: s.merkmal, html: k.innerHTML, text: (k.textContent || "").trim(), phase: "" };
      this.geaendert.add(k);
    }
    if (k._pebsSp.phase === s.phase) return;
    k._pebsSp.phase = s.phase;
    k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
    k.classList.add(`pebs-sp-${s.phase}`);
    k.textContent = s.texte[s.phase];
    if (s.phase === "laeuft") k.setAttribute("aria-busy", "true");
    else k.removeAttribute("aria-busy");
    // Liegt der Knopf nach dem Neuzeichnen in einem zugeklappten Bereich, steht der Stand an dessen Überschrift
    let zu = null;
    for (let el = k.parentElement; el && el !== this.wurzel; el = el.parentElement) {
      if (el.tagName === "DETAILS" && !el.open) zu = el;
    }
    const ueberschrift = zu && zu.querySelector(":scope > summary");
    k._pebsSpMarke?.remove();
    k._pebsSpMarke = null;
    if (ueberschrift) {
      const m = document.createElement("span");
      m.className = `pebs-sp-marke pebs-sp-${s.phase}`;
      m.textContent = s.texte[s.phase];
      ueberschrift.appendChild(m);
      k._pebsSpMarke = m;
    }
    k._pebsSpGrund?.remove();
    if (s.phase === "fehler" && s.grund) {
      const g = document.createElement("span");
      g.className = "pebs-sp-grund";
      g.setAttribute("role", "alert");
      g.textContent = s.grund;
      if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
      else k.insertAdjacentElement("afterend", g);
      k._pebsSpGrund = g;
    }
  }

  beenden() {
    clearTimeout(this.uhr);
    this.stand = null;
    this.beobachter?.disconnect();
    for (const k of this.geaendert) {
      k._pebsSpGrund?.remove();
      k._pebsSpMarke?.remove();
      if (k.isConnected && k._pebsSp) {
        k.innerHTML = k._pebsSp.html;
        k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
        k.removeAttribute("aria-busy");
      }
      delete k._pebsSp;
      delete k._pebsSpGrund;
      delete k._pebsSpMarke;
    }
    this.geaendert.clear();
  }
}
PebsSpeichern.STIL = `
  .pebs-sp-laeuft { pointer-events:none; cursor:progress; animation:pebs-sp-blinken .9s ease-in-out infinite; }
  .pebs-sp-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
  .pebs-sp-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important; }
  .pebs-sp-marke { display:inline-block; margin-left:8px; padding:1px 8px; border-radius:10px; font-size:.78rem; font-weight:600; vertical-align:middle; }
  .pebs-sp-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
  @keyframes pebs-sp-blinken { 50% { opacity:.35; } }
  @media (prefers-reduced-motion: reduce) { .pebs-sp-laeuft { animation:none; opacity:.6; } }
`;

// ------------------------------------------------------------------ Animierter Aktualisieren-Knopf (gleich in allen peBs-Karten)
// Knöpfe, die Daten neu holen, tragen data-pebs-ak. Gedrückt dreht sich das ⟳, ein Lichtstreifen läuft über den Knopf und
// dort steht „Wird aktualisiert …“; danach steht kurz „Aktualisiert“ mit ✓ (grün) oder „Nicht aktualisiert“ (rot, Grund
// darunter). Läuft eine Aktualisierung im Hintergrund (Zeitplan, anderes Gerät), setzt die Karte data-pebs-ak="laeuft" –
// dann dreht sich der Knopf ebenso (ohne ✓ am Ende). Der Zustand hängt am Merkmal des Knopfs (Aktion,
// Kennung, Beschriftung) und übersteht das Neuzeichnen der Karte; die Drehung läuft dabei ohne Sprung weiter. Eigene
// Texte: data-pebs-ak-text="Wird eingelesen …|Eingelesen|Nicht eingelesen" am Knopf oder optionen beim Drücken.
// Einbinden: PebsAktualisieren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
// Drücken: PebsAktualisieren.anbinden(wurzel).aktualisieren(knopf, arbeit, optionen). arbeit() meldet: false = nicht
// aktualisiert, Text = nicht aktualisiert mit Grund, Fehler werfen = nicht aktualisiert mit Fehlertext, null = abgebrochen
// (keine Anzeige), alles andere = aktualisiert. optionen: { laeuft, ok, fehler } ersetzt die Texte; warten (ms, Standard
// 15 s): so lange weiterdrehen, wie die Karte den Knopf danach noch als laufend zeigt.
class PebsAktualisieren {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let a = PebsAktualisieren.gebunden.get(wurzel);
    if (!a) {
      a = new PebsAktualisieren(wurzel);
      PebsAktualisieren.gebunden.set(wurzel, a);
    }
    return a;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.staende = new Map(); // Merkmal → { phase, beginn, texte, grund }
    this.extern = new Map(); // Merkmal → Beginn einer Aktualisierung, die die Karte als laufend zeigt
    this.geaendert = new Set();
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsAktualisieren.STIL);
      wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
    } catch (e) {
      /* ohne eigenen Stil: nur Symbol und Text wechseln */
    }
    this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
    this.anwenden();
  }

  static merkmal(knopf) {
    if (knopf._pebsAk) return knopf._pebsAk.merkmal;
    const attr = (el) => [...el.attributes]
      .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name) && !a.name.startsWith("data-pebs-"))
      .map((a) => `${a.name}=${a.value}`).join(",");
    const teile = [`${knopf.tagName}[${attr(knopf)}]`];
    for (let el = knopf.parentElement; el; el = el.parentElement) {
      const d = el.dataset || {};
      if (d.id || d.key || d.uid) {
        teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
        break;
      }
    }
    teile.push((knopf.textContent || "").trim());
    return teile.join("|");
  }

  static texte(knopf, s) {
    const [laeuft, ok, fehler] = String(knopf.getAttribute("data-pebs-ak-text") || "").split("|");
    const eigen = Object.fromEntries(Object.entries({ laeuft, ok, fehler }).filter(([, t]) => t));
    return { ...PebsAktualisieren.TEXTE, ...eigen, ...(s ? s.texte : {}) };
  }

  // Zeigt die Karte den Knopf (nach dem Neuzeichnen) als laufend?
  laeuftExtern(merkmal) {
    if (typeof this.wurzel.querySelectorAll !== "function") return false;
    return [...this.wurzel.querySelectorAll('[data-pebs-ak="laeuft"]')].some((k) => PebsAktualisieren.merkmal(k) === merkmal);
  }

  // arbeit ausführen und den Stand am Knopf zeigen
  async aktualisieren(knopf, arbeit, optionen = {}) {
    if (!knopf || !knopf.isConnected) return arbeit();
    if (!knopf.hasAttribute("data-pebs-ak")) knopf.setAttribute("data-pebs-ak", "");
    const merkmal = PebsAktualisieren.merkmal(knopf);
    const alt = this.staende.get(merkmal);
    if (alt && alt.phase === "laeuft") return undefined; // läuft schon
    clearTimeout(alt?.uhr);
    const { warten = 15000, ...texte } = optionen || {};
    const s = { merkmal, phase: "laeuft", beginn: this.extern.get(merkmal) ?? Date.now(), grund: "", texte };
    this.staende.set(merkmal, s);
    this.anwenden();
    const start = Date.now();
    let ergebnis;
    let grund = "";
    try {
      ergebnis = await arbeit();
    } catch (e) {
      ergebnis = false;
      grund = String(e?.message || e || "");
    }
    if (ergebnis === null && !grund) {
      if (this.staende.get(merkmal) === s) this.loesen(merkmal);
      return null;
    }
    if (typeof ergebnis === "string") grund = ergebnis;
    const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
    const rest = 1000 - (Date.now() - start); // mindestens eine Umdrehung – man sieht, dass der Druck ankam
    if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
    // Zeigt die Karte noch „läuft“ (Arbeit im Hintergrund), weiterdrehen, bis sie fertig meldet
    const bis = Date.now() + warten;
    while (ok && this.staende.get(merkmal) === s && Date.now() < bis && this.laeuftExtern(merkmal)) {
      await new Promise((fertig) => setTimeout(fertig, 250));
    }
    if (this.staende.get(merkmal) !== s) return ergebnis;
    this.extern.delete(merkmal); // das ✓ kommt von hier, nicht noch einmal vom Ende im Hintergrund
    s.phase = ok ? "ok" : "fehler";
    s.grund = ok ? "" : grund;
    this.anwenden();
    s.uhr = setTimeout(() => {
      if (this.staende.get(merkmal) === s) this.loesen(merkmal);
    }, ok ? 2200 : 6000);
    return ergebnis;
  }

  loesen(merkmal) {
    clearTimeout(this.staende.get(merkmal)?.uhr);
    this.staende.delete(merkmal);
    this.anwenden();
  }

  anwenden() {
    if (!this.wurzel || typeof this.wurzel.querySelectorAll !== "function") return;
    this.beobachter?.disconnect();
    try {
      const jetzt = Date.now();
      const knoepfe = [...this.wurzel.querySelectorAll("[data-pebs-ak]")];
      const gesehen = new Map(); // Merkmal → läuft laut Karte
      for (const k of knoepfe) {
        const m = PebsAktualisieren.merkmal(k);
        gesehen.set(m, gesehen.get(m) || k.getAttribute("data-pebs-ak") === "laeuft");
      }
      // Lauf im Hintergrund zu Ende (oder Knopf nicht mehr zu sehen): einfach wieder normal – das ✓ gibt es nur nach dem Drücken
      for (const m of this.extern.keys()) {
        if (!gesehen.get(m)) this.extern.delete(m);
      }
      for (const [m, laeuft] of gesehen) {
        if (laeuft && !this.extern.has(m)) this.extern.set(m, this.staende.get(m)?.beginn ?? jetzt);
      }
      for (const k of this.geaendert) {
        if (!k.isConnected) {
          k._pebsAkGrund?.remove();
          this.geaendert.delete(k);
        }
      }
      for (const k of knoepfe) {
        const m = PebsAktualisieren.merkmal(k);
        const s = this.staende.get(m);
        const phase = s ? s.phase : this.extern.has(m) ? "laeuft" : "";
        this.zeigen(k, phase, s, s?.beginn ?? this.extern.get(m) ?? jetzt);
      }
    } finally {
      this.beobachter?.observe(this.wurzel, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-pebs-ak"] });
    }
  }

  zeigen(k, phase, s, beginn) {
    if (!phase) {
      if (k._pebsAk) this.zuruecksetzen(k);
      return;
    }
    const grund = phase === "fehler" && s ? s.grund : "";
    if (!k._pebsAk) {
      k._pebsAk = {
        merkmal: PebsAktualisieren.merkmal(k), html: k.innerHTML, phase: "", grund: "",
        titel: k.getAttribute("title"), aria: k.getAttribute("aria-label"),
      };
      this.geaendert.add(k);
    }
    if (k._pebsAk.phase === phase && k._pebsAk.grund === grund) return;
    if (phase === "laeuft" && k._pebsAk.phase !== "laeuft") {
      k.style.setProperty("--pebs-ak-phase", `-${(Date.now() - beginn) % 1000}ms`); // Drehung ohne Sprung fortsetzen
    }
    k._pebsAk.phase = phase;
    k._pebsAk.grund = grund;
    const texte = PebsAktualisieren.texte(k, s);
    const vorlage = document.createElement("template");
    vorlage.innerHTML = k._pebsAk.html;
    const inhalt = vorlage.content;
    const symbol = { laeuft: "mdi:refresh", ok: "mdi:check", fehler: "mdi:alert-circle-outline" }[phase];
    let ikon = inhalt.querySelector("ha-icon");
    if (!ikon) {
      ikon = document.createElement("ha-icon");
      const anderes = inhalt.querySelector("ha-svg-icon, svg");
      if (anderes) anderes.replaceWith(ikon);
      else inhalt.prepend(ikon);
    }
    ikon.setAttribute("icon", symbol);
    ikon.classList.add("pebs-ak-ikon");
    // Beschriftung: der erste Text außerhalb des Symbols bekommt den neuen Text (Leerzeichen davor und danach bleiben),
    // weitere Texte werden leer
    let beschriftet = false;
    const gang = document.createTreeWalker(inhalt, NodeFilter.SHOW_TEXT);
    for (let t = gang.nextNode(); t; t = gang.nextNode()) {
      if (ikon.contains(t) || !t.nodeValue.trim()) continue;
      const [, vor, , nach] = t.nodeValue.match(/^(\s*)([\s\S]*?)(\s*)$/);
      t.nodeValue = beschriftet ? "" : vor + texte[phase] + nach;
      beschriftet = true;
    }
    k.replaceChildren(inhalt);
    k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler");
    k.classList.add(`pebs-ak-${phase}`);
    k.classList.toggle("pebs-ak-rund", !beschriftet);
    if (phase === "laeuft") k.setAttribute("aria-busy", "true");
    else k.removeAttribute("aria-busy");
    const titel = grund ? `${texte[phase]}: ${grund}` : texte[phase];
    k.setAttribute("title", titel);
    if (!beschriftet) k.setAttribute("aria-label", titel);
    k._pebsAkGrund?.remove();
    k._pebsAkGrund = null;
    if (grund && beschriftet) {
      const g = document.createElement("span");
      g.className = "pebs-ak-grund";
      g.setAttribute("role", "alert");
      g.textContent = grund;
      if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
      else k.insertAdjacentElement("afterend", g);
      k._pebsAkGrund = g;
    }
  }

  zuruecksetzen(k) {
    const a = k._pebsAk;
    k._pebsAkGrund?.remove();
    k.innerHTML = a.html;
    k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler", "pebs-ak-rund");
    k.removeAttribute("aria-busy");
    k.style.removeProperty("--pebs-ak-phase");
    if (a.titel === null) k.removeAttribute("title");
    else k.setAttribute("title", a.titel);
    if (a.aria === null) k.removeAttribute("aria-label");
    else k.setAttribute("aria-label", a.aria);
    delete k._pebsAk;
    delete k._pebsAkGrund;
    this.geaendert.delete(k);
  }
}
PebsAktualisieren.gebunden = new WeakMap();
PebsAktualisieren.TEXTE = { laeuft: "Wird aktualisiert …", ok: "Aktualisiert", fehler: "Nicht aktualisiert" };
PebsAktualisieren.STIL = `
  [data-pebs-ak] { transition:transform .12s ease, background-color .25s ease, border-color .25s ease, color .25s ease; }
  [data-pebs-ak]:active { transform:scale(.94); }
  [data-pebs-ak] ha-icon { display:inline-flex; transition:transform .45s ease; }
  @media (hover: hover) {
    [data-pebs-ak]:not(.pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler, :disabled):hover ha-icon { transform:rotate(180deg); }
  }
  .pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler { position:relative; overflow:hidden; opacity:1 !important; }
  .pebs-ak-laeuft { pointer-events:none; cursor:progress; }
  .pebs-ak-laeuft .pebs-ak-ikon { animation:pebs-ak-drehen 1s linear infinite; animation-delay:var(--pebs-ak-phase, 0ms); }
  .pebs-ak-laeuft:not(.pebs-ak-rund)::after {
    content:""; position:absolute; inset:0; border-radius:inherit; pointer-events:none;
    background:linear-gradient(105deg, transparent 30%, rgba(255,255,255,.5) 50%, transparent 70%) no-repeat;
    background:linear-gradient(105deg, transparent 30%, color-mix(in srgb, currentColor 40%, transparent) 50%, transparent 70%) no-repeat;
    background-size:250% 100%; animation:pebs-ak-streifen 1.4s ease-in-out infinite;
  }
  .pebs-ak-laeuft.pebs-ak-rund { color:var(--primary-color, #03a9f4) !important; animation:pebs-ak-puls 1.2s ease-out infinite; }
  .pebs-ak-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
  .pebs-ak-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important;
    animation:pebs-ak-wackeln .45s ease-in-out; }
  .pebs-ak-ok .pebs-ak-ikon { animation:pebs-ak-hupf .5s cubic-bezier(.3, 1.6, .5, 1) both; }
  .pebs-ak-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
  @keyframes pebs-ak-drehen { to { transform:rotate(360deg); } }
  @keyframes pebs-ak-streifen { from { background-position:130% 0; } to { background-position:-30% 0; } }
  @keyframes pebs-ak-puls {
    from { box-shadow:0 0 0 0 rgba(3, 169, 244, .45); box-shadow:0 0 0 0 color-mix(in srgb, var(--primary-color, #03a9f4) 45%, transparent); }
    to { box-shadow:0 0 0 10px rgba(3, 169, 244, 0); box-shadow:0 0 0 10px color-mix(in srgb, var(--primary-color, #03a9f4) 0%, transparent); }
  }
  @keyframes pebs-ak-hupf { from { transform:scale(.2) rotate(-120deg); opacity:0; } to { transform:none; opacity:1; } }
  @keyframes pebs-ak-wackeln { 20%, 60% { transform:translateX(-3px); } 40%, 80% { transform:translateX(3px); } }
  @media (prefers-reduced-motion: reduce) {
    .pebs-ak-laeuft .pebs-ak-ikon { animation-duration:2.5s; }
    .pebs-ak-laeuft::after, .pebs-ak-laeuft.pebs-ak-rund, .pebs-ak-ok .pebs-ak-ikon, .pebs-ak-fehler { animation:none; }
  }
`;

// ------------------------------------------------------------------ Zeile „Zuletzt aktualisiert“ (gleich in allen peBs-Karten)
// Steht neben jedem Aktualisieren-Knopf: immer mit Datum und Uhrzeit, z. B. „Zuletzt aktualisiert: 27.12.2026, 17:13 Uhr“.
// zeit: ISO-Text, Millisekunden oder leer (dann „noch nie“). Reiner Text ohne HTML.
const pebsStand = (zeit) => {
  const d = new Date(typeof zeit === "string" ? zeit.trim().replace(/^(\d{4}-\d{2}-\d{2}) (?=\d)/, "$1T") : zeit || NaN);
  if (Number.isNaN(d.getTime())) return "Zuletzt aktualisiert: noch nie";
  const z = (n) => String(n).padStart(2, "0");
  return `Zuletzt aktualisiert: ${z(d.getDate())}.${z(d.getMonth() + 1)}.${d.getFullYear()}, ${z(d.getHours())}:${z(d.getMinutes())} Uhr`;
};
// ------------------------------------------------------------------ Ende „Animierter Aktualisieren-Knopf“

// ------------------------------------------------------------------ Auf- und Zuklappen (gleich in allen peBs-Karten)
// Jeder aufklappbare Bereich (<details>) zeigt rechts in seiner Überschrift einen Doppelpfeil als Markierung: nach unten =
// lässt sich aufklappen, nach oben = ist offen. Die ganze Zeile der Überschrift reagiert auf Tipp und Klick, ein Tipp auf
// eine offene Überschrift klappt den Bereich wieder zu. Ist ein Bereich offen, steht an seinem Ende die Zeile „Zuklappen“
// mit Doppelpfeil nach oben – auch sie reagiert auf ganzer Breite. Danach rollt die Überschrift wieder ins Bild, falls sie
// nach oben hinausgeschoben war. Am Aufbau der Karte ändert sich nichts: Pfeil und Zeile unten sind reine Gestaltung
// (::after), der Tipp auf die Zeile unten wird an der Wurzel abgefangen; die Karte erfährt das Zuklappen wie gewohnt über
// „toggle“. Ausnehmen: <details data-pebs-klapp="aus"> (z. B. Menüs, die nur wie ein Aufklapp-Bereich gebaut sind).
// Bereiche mit eigenem Verfahren (die Karte merkt sich selbst, was offen ist, und zeichnet neu; ab 02.01.2027): In die Zeile
// oben kommt ${PebsKlappen.kopf(offen)} – Doppelpfeil rechts, mit kopf(offen, true) steht davor „aufklappen“ bzw.
// „zuklappen“, mit kopf(offen, false, true) sitzt der Pfeil oben (der aufgeklappte Inhalt steckt in derselben Zeile). Ans
// Ende des offenen Bereichs kommt ${PebsKlappen.fuss(`data-aktion="…"`)} mit genau den data-Angaben der Zeile oben: eine
// Zeile über die ganze Breite, die dasselbe auslöst; danach rollt die Zeile oben wieder ins Bild. Ein kleiner Knopf oder Link,
// der darunter etwas aufklappt, bekommt ${PebsKlappen.kopfKlein(offen)}: kleiner Doppelpfeil hinter dem Text.
// Einbinden: PebsKlappen.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsKlappen {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let k = PebsKlappen.gebunden.get(wurzel);
    if (!k) {
      k = new PebsKlappen(wurzel);
      PebsKlappen.gebunden.set(wurzel, k);
    }
    return k;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsKlappen.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      return; // ältere Browser oder Tests ohne echtes DOM: ohne Pfeil und ohne Zeile unten
    }
    if (typeof wurzel.addEventListener !== "function") return;
    wurzel.addEventListener("click", (e) => this.klick(e));
    wurzel.addEventListener("click", (e) => this.fussKlick(e), true);
    wurzel.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || (e.key !== "Enter" && e.key !== " ") || !e.target?.classList?.contains("pebs-klapp-fuss")) return;
      e.preventDefault();
      e.target.click();
    });
  }

  // Angaben für die Zeile oben eines Bereichs mit eigenem Verfahren
  static kopf(auf, wort = false, innen = false) {
    return ` data-pebs-kopf="${auf ? "auf" : "zu"}"${wort ? " data-pebs-wort" : ""}${innen ? " data-pebs-innen" : ""}`;
  }

  // kleiner Doppelpfeil hinter einem Knopf oder Link, der darunter etwas aufklappt
  static kopfKlein(auf) {
    return ` data-pebs-auf="${auf ? "auf" : "zu"}"`;
  }

  // Zeile „Zuklappen“ unten; angaben = dieselben data-Angaben wie in der Zeile oben
  static fuss(angaben, text = "Zuklappen") {
    return `<div class="pebs-klapp-fuss" role="button" tabindex="0" ${angaben}>${text}</div>`;
  }

  // Tipp auf „Zuklappen“ unten: Die Karte klappt selbst zu (gleiche data-Angaben) – hier rollt nur die Zeile oben ins Bild
  fussKlick(e) {
    const f = e.target?.closest?.(".pebs-klapp-fuss");
    if (!f || typeof requestAnimationFrame !== "function") return;
    const daten = [...f.attributes].filter((a) => a.name.startsWith("data-") && !/^data-pebs-(kopf|auf|wort|innen|weiter)$/.test(a.name));
    if (!daten.length) return;
    const passt = (el) => daten.every((a) => el.getAttribute(a.name) === a.value);
    const wahl = daten.map((a) => `[${a.name}]`).join("");
    const zeigen = (rest) => {
      const kopf = [...this.wurzel.querySelectorAll(`[data-pebs-kopf]${wahl}, [data-pebs-auf]${wahl}`)].find(passt);
      if (kopf && (kopf.getAttribute("data-pebs-kopf") || kopf.getAttribute("data-pebs-auf")) === "zu") {
        if (typeof PebsPosition !== "undefined" && PebsPosition.zeigen) return PebsPosition.zeigen(kopf);
        const r = kopf.getBoundingClientRect();
        const hoehe = window.innerHeight || document.documentElement.clientHeight;
        if (r.top < 64 || r.top > hoehe - 40) kopf.scrollIntoView({ block: "center", behavior: "auto" });
      } else if (rest) setTimeout(() => zeigen(rest - 1), 120);
    };
    requestAnimationFrame(() => requestAnimationFrame(() => zeigen(5)));
  }

  // Ein Klick, der den Bereich selbst trifft (nicht seinen Inhalt), und zwar in der Zeile ganz unten
  klick(e) {
    const d = e.target;
    if (!d || d.localName !== "details" || !d.open || d.getAttribute("data-pebs-klapp") === "aus") return;
    if (!PebsKlappen.inZeileUnten(d, e.clientY)) return;
    e.preventDefault();
    d.open = false;
    const kopf = d.querySelector(":scope > summary") || d;
    const zeigen = () => {
      const r = kopf.getBoundingClientRect();
      const hoehe = window.innerHeight || document.documentElement.clientHeight;
      if (r.top < 64 || r.bottom > hoehe) kopf.scrollIntoView({ block: "center", behavior: "auto" });
    };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(zeigen);
    else zeigen();
  }

  static inZeileUnten(d, y) {
    const r = d.getBoundingClientRect();
    let hoehe = 40, rand = 0;
    try {
      const zeile = getComputedStyle(d, "::after"), eigen = getComputedStyle(d);
      const px = (v) => parseFloat(v) || 0;
      hoehe = (px(zeile.height) || 20) + px(zeile.paddingTop) + px(zeile.paddingBottom) + px(zeile.borderTopWidth);
      rand = px(eigen.paddingBottom) + px(eigen.borderBottomWidth);
    } catch (e) {
      /* dann mit den üblichen Maßen */
    }
    return y >= r.bottom - rand - hoehe - 1 && y <= r.bottom;
  }

  static pfeil(pfad) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#8a8a8a" d="${pfad}"/></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  }

  static stil() {
    const K = `details:not([data-pebs-klapp="aus"])`;
    const runter = PebsKlappen.pfeil("M16.59,5.59L18,7L12,13L6,7L7.41,5.59L12,10.17L16.59,5.59M16.59,11.59L18,13L12,19L6,13L7.41,11.59L12,16.17L16.59,11.59Z");
    const hoch = PebsKlappen.pfeil("M7.41,18.41L6,17L12,11L18,17L16.59,18.41L12,13.83L7.41,18.41M7.41,12.41L6,11L12,5L18,11L16.59,12.41L12,7.83L7.41,12.41Z");
    return `
      ${K} > summary { cursor: pointer; list-style: none; position: relative; box-sizing: border-box; padding-right: 30px;
        min-height: 28px; -webkit-tap-highlight-color: transparent; }
      ${K} > summary::-webkit-details-marker { display: none; }
      ${K} > summary::marker { content: ""; }
      ${K} > summary::after { content: ""; position: absolute; right: 4px; top: 50%; width: 22px; height: 22px;
        margin: -11px 0 0; padding: 0; border: 0; transform: none; background: ${runter} center / 22px 22px no-repeat; }
      ${K}[open] > summary::after { background-image: ${hoch}; }
      ${K}[open]::after { content: "Zuklappen"; display: block; box-sizing: content-box; height: 20px; line-height: 20px;
        margin: 8px 0 0; padding: 10px 30px 10px 4px; border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.3));
        color: var(--secondary-text-color, #727272); font-size: 13px; font-weight: 400; text-align: left; cursor: pointer;
        background: ${hoch} right 4px center / 22px 22px no-repeat; -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf] { position: relative; box-sizing: border-box; cursor: pointer; padding-right: 34px !important;
        -webkit-tap-highlight-color: transparent; }
      [data-pebs-kopf][data-pebs-innen] { padding-right: 0 !important; }
      [data-pebs-kopf]::after { content: ""; position: absolute; right: 6px; top: 50%; width: 22px; height: 22px; margin: -11px 0 0;
        padding: 0; border: 0; transform: none; background: #8a8a8a; pointer-events: none;
        -webkit-mask: ${runter} center / 22px 22px no-repeat; mask: ${runter} center / 22px 22px no-repeat; }
      [data-pebs-kopf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      [data-pebs-kopf][data-pebs-innen]::after { top: 10px; margin: 0; }
      [data-pebs-kopf][data-pebs-wort] { padding-right: 112px !important; }
      [data-pebs-kopf][data-pebs-wort]::before { content: "aufklappen"; position: absolute; right: 31px; top: 50%; height: 20px;
        margin: -10px 0 0; line-height: 20px; font-size: 12px; font-weight: 600; color: var(--primary-color, #03a9f4);
        white-space: nowrap; pointer-events: none; }
      [data-pebs-kopf="auf"][data-pebs-wort]::before { content: "zuklappen"; }
      [data-pebs-kopf][data-pebs-wort]::after { background: var(--primary-color, #03a9f4); }
      [data-pebs-auf]::after { content: ""; display: inline-block; flex: none; width: 16px; height: 16px; margin: 0 -2px 0 4px; padding: 0;
        border: 0; vertical-align: -3px; background: currentColor; -webkit-mask: ${runter} center / 16px 16px no-repeat;
        mask: ${runter} center / 16px 16px no-repeat; }
      [data-pebs-auf="auf"]::after { -webkit-mask-image: ${hoch}; mask-image: ${hoch}; }
      :is(.kpi, .kachel)[data-pebs-auf] { position: relative; }
      :is(.kpi, .kachel)[data-pebs-auf]::after { position: absolute; top: 7px; right: 8px; margin: 0; background: #8a8a8a; }
      .pebs-klapp-fuss { display: block; box-sizing: border-box; width: 100%; margin: 8px 0 2px; padding: 8px 34px 8px 10px;
        min-height: 36px; line-height: 20px; border: 0; border-radius: 8px; font-size: 13px; font-weight: 600; text-align: left;
        color: var(--secondary-text-color, #727272); cursor: pointer; user-select: none; -webkit-user-select: none;
        background: ${hoch} right 6px center / 22px 22px no-repeat rgba(127, 127, 127, 0.14);
        -webkit-tap-highlight-color: transparent; }
      @media (max-width: 480px) {
        [data-pebs-kopf][data-pebs-wort] { padding-right: 34px !important; }
        [data-pebs-kopf][data-pebs-wort]::before { display: none; }
      }
    `;
  }
}
PebsKlappen.gebunden = new WeakMap();
// ------------------------------------------------------------------ Ende „Auf- und Zuklappen“

// ------------------------------------------------------------------ Auswahllisten von A bis Z (gleich in allen peBs-Karten)
// Regel des Nutzers (30.12.2026): Auswahllisten sind alphabetisch von A bis Z sortiert – deutsch, Groß/klein egal, Umlaute
// beim Grundbuchstaben, Zahlen nach ihrem Wert. Sortiert werden alle <datalist> (Vorschläge beim Tippen) und jedes
// <select> mit dem Attribut data-pebs-az. Oben bleiben Einträge mit leerem Wert („alle“, „automatisch“, „bitte wählen“),
// unten Einträge zum Neuanlegen (Wert beginnt mit „+“ oder „__“, oder ist „-“). Die Auswahl bleibt erhalten. Kein
// data-pebs-az bekommen Listen mit eigener Reihenfolge: Zeiträume, Jahre, Sortierung, Zustand, Einheiten, Stufen.
// Eine <datalist> mit eigener Reihenfolge bekommt data-pebs-az="aus".
// Einbinden: PebsAz.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsAz {
  static vergleich(a, b) {
    return String(a ?? "").localeCompare(String(b ?? ""), "de", { sensitivity: "base", numeric: true });
  }

  static ordnen(wurzel) {
    for (const liste of wurzel.querySelectorAll("select[data-pebs-az], datalist")) {
      if (liste.getAttribute("data-pebs-az") === "aus") continue;
      const wahl = liste.tagName === "SELECT";
      const vorher = wahl ? liste.value : null;
      let bewegt = false;
      for (const eltern of [liste, ...liste.querySelectorAll("optgroup")]) {
        const alt = [...eltern.children].filter((o) => o.tagName === "OPTION");
        if (alt.length < 2) continue;
        const neu = alt.map((o, i) => {
          const wert = o.hasAttribute("value") ? o.getAttribute("value") : o.textContent.trim();
          const rang = !wahl ? 1 : wert === "" ? 0 : /^(\+|__)|^-$/.test(wert) ? 2 : 1;
          return { o, i, rang, text: (wahl ? o.textContent : wert || o.textContent).trim() };
        }).sort((a, b) => a.rang - b.rang || (a.rang === 1 ? PebsAz.vergleich(a.text, b.text) : 0) || a.i - b.i).map((x) => x.o);
        if (neu.every((o, i) => o === alt[i])) continue;
        const platz = alt.map((o) => { const p = document.createComment(""); eltern.replaceChild(p, o); return p; });
        platz.forEach((p, i) => eltern.replaceChild(neu[i], p));
        bewegt = true;
      }
      if (bewegt && wahl && liste.value !== vorher) liste.value = vorher;
    }
  }

  static anbinden(wurzel) {
    if (!wurzel || PebsAz.gebunden.has(wurzel) || typeof MutationObserver === "undefined") return;
    PebsAz.gebunden.add(wurzel);
    const beobachter = new MutationObserver(() => lauf());
    const lauf = () => {
      beobachter.disconnect(); // das eigene Umsortieren nicht wieder beobachten
      try { PebsAz.ordnen(wurzel); } catch (_e) { /* eine Liste, die sich nicht sortieren lässt, bleibt, wie sie ist */ }
      beobachter.observe(wurzel, { childList: true, subtree: true });
    };
    lauf();
  }
}
PebsAz.gebunden = new WeakSet();
// ------------------------------------------------------------------ Ende „Auswahllisten von A bis Z“

// ------------------------------------------------------------------ ✕ zum Leeren (gleich in allen peBs-Karten)
// Jedes Eingabe- und Suchfeld (Text, Zahl, Suche, E-Mail, Telefon, Passwort, mehrzeilig) zeigt rechts ein ✕, sobald etwas
// drinsteht: in Suchfeldern immer, in den anderen Feldern, solange man darin schreibt (am Rechner auch beim Darüberfahren).
// Ein Tipp aufs ✕ leert das Feld und meldet das der Karte wie getippt: „input“ sofort, „change“ beim Verlassen des Felds –
// oder sofort, wenn das Feld nicht ausgewählt war. Ein Suchfeld, das nicht ausgewählt war, wird dabei nicht ausgewählt
// (am Handy geht keine Tastatur auf). Strg+Z direkt danach holt den Text zurück. Am Aufbau der Karte ändert sich nichts:
// Das ✕ ist ein Hintergrundbild im Feld, ein Tipp in seinen Bereich wird abgefangen. Ohne ✕ bleiben Datum und Uhrzeit,
// schreibgeschützte Felder und Felder mit data-pebs-x="aus" (z. B. mit eigenem Knopf zum Leeren).
// Einbinden: PebsLeeren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
class PebsLeeren {
  static anbinden(wurzel) {
    if (!wurzel) return null;
    let l = PebsLeeren.gebunden.get(wurzel);
    if (!l) {
      l = new PebsLeeren(wurzel);
      PebsLeeren.gebunden.set(wurzel, l);
    }
    return l;
  }

  constructor(wurzel) {
    this.wurzel = wurzel;
    this.treffer = null;
    this.ueber = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsLeeren.stil());
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
    } catch (e) {
      return; // ältere Browser oder Tests ohne echtes DOM: ohne ✕
    }
    if (typeof wurzel.addEventListener !== "function") return;
    this.markieren(wurzel);
    if (typeof MutationObserver !== "undefined") {
      new MutationObserver((liste) => {
        for (const m of liste) for (const n of m.addedNodes) if (n.nodeType === 1) this.markieren(n);
      }).observe(wurzel, { childList: true, subtree: true });
    }
    const an = (art, f) => wurzel.addEventListener(art, f, true);
    an("pointerdown", (e) => this.runter(e));
    an("mousedown", (e) => {
      // Ohne frisches pointerdown hier prüfen: Am Handy schluckt der Griff zum Vergrößern niedriger Textfelder (unten rechts,
      // für Finger größer) die Berührung, nur mousedown und click kommen an (seit 28.12.2026).
      const t = this.treffer;
      if (!t || t.el !== e.target || Date.now() - t.zeit > 2500) this.runter(e);
      if (this.treffer && this.treffer.el === e.target) e.preventDefault(); // Fokus und Einfügemarke bleiben, wo sie sind
    });
    an("click", (e) => this.klick(e));
    an("pointerover", (e) => {
      if (e.pointerType === "mouse") this.breite(e.target);
    });
    an("pointermove", (e) => this.zeiger(e));
    an("pointerout", (e) => {
      if (e.target === this.ueber) this.zeiger(null);
    });
    an("focusin", (e) => this.breite(e.target));
    an("focusout", (e) => this.verlassen(e.target));
    an("input", (e) => {
      if (e.isTrusted && e.target) delete e.target._pebsLeerAlt; // danach selbst getippt: Strg+Z wie gewohnt
      if (e.target && e.target.localName === "textarea") this.breite(e.target); // Rollbalken kann dazukommen
    });
    an("change", (e) => {
      if (e.target) delete e.target._pebsLeerOffen;
    });
    an("keydown", (e) => this.taste(e));
  }

  static feld(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.localName === "textarea") return true;
    return el.localName === "input" && PebsLeeren.TYPEN.includes(el.type);
  }

  static suche(el) {
    if (el.type === "search" || el.getAttribute("role") === "searchbox") return true;
    const d = el.dataset ? Object.values(el.dataset) : [];
    const text = [el.name, el.getAttribute("class"), el.getAttribute("aria-label"), el.getAttribute("placeholder"), ...d].join(" ");
    return /such|search|filter/i.test(text);
  }

  // Felder kennzeichnen; ohne Platzhalter bekommen sie einen leeren, damit :placeholder-shown „leer“ anzeigt
  markieren(knoten) {
    const liste = PebsLeeren.feld(knoten) ? [knoten] : knoten.querySelectorAll ? knoten.querySelectorAll("input, textarea") : [];
    for (const el of liste) {
      if (!PebsLeeren.feld(el) || el.hasAttribute("data-pebs-x")) continue;
      const suche = PebsLeeren.suche(el);
      el.setAttribute("data-pebs-x", suche ? "suche" : "");
      if (!(el.getAttribute("placeholder") || "").trim()) el.setAttribute("placeholder", " ");
      if (suche && el.isConnected) this.breite(el);
    }
  }

  aktiv(el) {
    const a = el && el.getAttribute("data-pebs-x");
    return a !== null && a !== undefined && a !== "aus";
  }

  // Schmale Felder bekommen ein kleineres ✕; in mehrzeiligen Feldern rückt es links neben den Rollbalken
  breite(el) {
    if (!PebsLeeren.feld(el) || !this.aktiv(el)) return;
    if (el.localName === "textarea") {
      const st = getComputedStyle(el);
      const rb = el.offsetWidth - el.clientWidth - (parseFloat(st.borderLeftWidth) || 0) - (parseFloat(st.borderRightWidth) || 0);
      const neu = rb > 0 ? `${rb}px` : "";
      if (el.style.getPropertyValue("--pebs-x-rb") !== neu) {
        if (neu) el.style.setProperty("--pebs-x-rb", neu);
        else el.style.removeProperty("--pebs-x-rb");
      }
      return;
    }
    const w = el.offsetWidth;
    if (w) el.toggleAttribute("data-pebs-x-eng", w < 110);
  }

  leer(el) {
    try {
      return el.matches(":placeholder-shown");
    } catch (e) {
      return !el.value;
    }
  }

  // Ist das ✕ gerade zu sehen?
  sichtbar(el, e) {
    if (!this.aktiv(el) || el.readOnly || el.disabled || this.leer(el)) return false;
    if (el.getAttribute("data-pebs-x") === "suche" || this.wurzel.activeElement === el) return true;
    if (!e || e.pointerType !== "mouse") return false;
    try {
      return matchMedia("(any-hover: hover)").matches;
    } catch (x) {
      return true;
    }
  }

  // Liegt der Zeiger auf dem ✕? Rechts im Feld, bei mehrzeiligen Feldern oben rechts
  imX(el, e) {
    const r = el.getBoundingClientRect();
    if (!r.width) return false;
    const st = getComputedStyle(el);
    const rechts = el.localName === "textarea" // mehrzeilig: links vom Rollbalken
      ? r.left + (parseFloat(st.borderLeftWidth) || 0) + el.clientWidth
      : r.right - (parseFloat(st.borderRightWidth) || 0);
    const breite = el.hasAttribute("data-pebs-x-eng") ? 26 : 34;
    if (e.clientX < rechts - breite || e.clientX > rechts + 1) return false;
    if (el.localName === "textarea") return e.clientY <= r.top + (parseFloat(st.borderTopWidth) || 0) + 34;
    return true;
  }

  runter(e) {
    this.treffer = null;
    const el = e.target;
    if (e.button || !PebsLeeren.feld(el) || !this.sichtbar(el, e) || !this.imX(el, e)) return;
    this.treffer = { el, fokus: this.wurzel.activeElement === el, zeit: Date.now() };
  }

  klick(e) {
    const t = this.treffer;
    this.treffer = null;
    if (!t || t.el !== e.target || e.button || Date.now() - t.zeit > 2500 || !this.imX(t.el, e)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    this.leeren(t.el, t.fokus);
  }

  leeren(el, fokus) {
    el._pebsLeerAlt = el.value;
    el.value = "";
    this.melden(el, fokus);
    if (fokus && !el.isConnected) this.wiederfinden(el); // die Karte hat das Feld neu gezeichnet: dort weiterschreiben
  }

  // input sofort; change beim Verlassen des Felds wie beim Tippen – oder sofort, wenn es nicht ausgewählt ist
  melden(el, fokus) {
    let ereignis;
    try {
      ereignis = new InputEvent("input", { bubbles: true, composed: true, inputType: "deleteContentBackward" });
    } catch (x) {
      ereignis = new Event("input", { bubbles: true, composed: true });
    }
    el.dispatchEvent(ereignis);
    if (fokus && el.isConnected && this.wurzel.activeElement === el) el._pebsLeerOffen = true;
    else el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  verlassen(el) {
    if (!el || !el._pebsLeerOffen) return;
    delete el._pebsLeerOffen;
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  wiederfinden(alt) {
    const merkmal = (el) => [el.localName, el.type, el.name, el.getAttribute("class"),
      ...[...el.attributes].filter((a) => a.name.startsWith("data-") && !a.name.startsWith("data-pebs-x")).map((a) => `${a.name}=${a.value}`)].join("|");
    const m = merkmal(alt);
    const gleich = [...this.wurzel.querySelectorAll("input, textarea")].filter((el) => merkmal(el) === m);
    if (gleich.length === 1) {
      try {
        gleich[0].focus({ preventScroll: true });
      } catch (x) {
        /* nichts */
      }
    }
  }

  // Strg+Z gleich nach dem Leeren holt den Text zurück
  taste(e) {
    const el = e.target;
    if (!el || el._pebsLeerAlt === undefined || el.value !== "") return;
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || String(e.key).toLowerCase() !== "z") return;
    e.preventDefault();
    const alt = el._pebsLeerAlt;
    delete el._pebsLeerAlt;
    el.value = alt;
    const offen = el._pebsLeerOffen;
    delete el._pebsLeerOffen;
    el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    if (!offen) el.dispatchEvent(new Event("change", { bubbles: true })); // war das Leeren schon gemeldet, auch das Zurückholen
  }

  // Maus über dem ✕: Hand als Zeiger, ✕ dunkler
  zeiger(e) {
    const el = e && e.pointerType === "mouse" && PebsLeeren.feld(e.target) && this.sichtbar(e.target, e) && this.imX(e.target, e)
      ? e.target : null;
    if (el === this.ueber) return;
    if (this.ueber) this.ueber.removeAttribute("data-pebs-x-ueber");
    this.ueber = el;
    if (el) el.setAttribute("data-pebs-x-ueber", "");
  }

  static stil() {
    const bild = (deckung) => `url("data:image/svg+xml,${encodeURIComponent(
      `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><circle cx='12' cy='12' r='10' fill='#7a7a7a' fill-opacity='${deckung}'/>`
      + "<path d='M8.2 8.2l7.6 7.6M15.8 8.2l-7.6 7.6' stroke='#fff' stroke-width='2.2' stroke-linecap='round'/></svg>")}")`;
    const v = '[data-pebs-x]:not([data-pebs-x="aus"]):not(:placeholder-shown):read-write';
    const zu = (z) => [`${v}:is(:focus, [data-pebs-x="suche"])${z}`];
    const ueber = (z) => [`${v}:hover${z}`];
    const regel = (sel, inhalt) => `${sel.join(", ")} { ${inhalt} }`;
    const an = `padding-right:30px !important; background-image:${bild(0.6)} !important; background-repeat:no-repeat !important;
      background-size:18px 18px !important; background-position:right 7px center !important; background-origin:padding-box !important;`;
    const eng = "padding-right:24px !important; background-size:15px 15px !important; background-position:right 5px center !important;";
    const oben = "background-position:right calc(7px + var(--pebs-x-rb, 0px)) top 7px !important;";
    const ohneDreher = "-webkit-appearance:none; appearance:none; margin:0;";
    return `
      ${regel(zu(""), an)}
      ${regel(zu("[data-pebs-x-eng]"), eng)}
      ${regel(zu("").map((s) => `textarea${s}`), oben)}
      ${regel(zu("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
      @media (any-hover: hover) {
        ${regel(ueber(""), an)}
        ${regel(ueber("[data-pebs-x-eng]"), eng)}
        ${regel(ueber("").map((s) => `textarea${s}`), oben)}
        ${regel(ueber("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
        ${v}[data-pebs-x-ueber] { cursor:pointer !important; background-image:${bild(0.9)} !important; }
      }
      textarea[data-pebs-x]:not([data-pebs-x="aus"]):read-write { padding-right:30px !important; }
      input[type="search"][data-pebs-x]:not([data-pebs-x="aus"])::-webkit-search-cancel-button { -webkit-appearance:none; appearance:none; display:none; }
    `;
  }
}
PebsLeeren.TYPEN = ["text", "search", "number", "email", "url", "tel", "password"];
PebsLeeren.gebunden = new WeakMap();
// ------------------------------------------------------------------ Ende „✕ zum Leeren“

// ------------------------------------------------------------------ Markieren und kopieren (gleich in allen peBs-Karten)
// Home Assistant sperrt im Dashboard das Markieren (hui-root: user-select:none). Der Baustein macht Texte und Zahlen der
// Karte wieder markierbar (am Handy lange drücken, am Rechner ziehen oder doppelklicken); Knöpfe, Reiter und Schalter
// bleiben ausgenommen. Solange etwas markiert oder ein Zettel offen ist, hält halten() das Neuzeichnen an und holt es
// danach nach. Der Klick am Ende einer Markierung löst nichts aus. In Diagrammen öffnet ein Tipp auf einen Teil mit
// data-tip (HTML) oder SVG-<title> einen Zettel mit den Werten: Er bleibt stehen, bis woanders getippt wird, lässt sich
// markieren und kopiert mit „Kopieren“ alles. zeigen(html|{text}, ereignis, element[, behaelter]) öffnet ihn auch für eigene Tooltips.
// Optionen: nurIn = nur diese Teile markierbar, tips = eigene Tooltips der Karte (bei offenem Zettel ausgeblendet),
// aktionen = weitere Teile, die selbst etwas tun (dort kein Zettel), titel = auch der Hinweistext (title) von HTML-Teilen.
class PebsMarkieren {
  constructor(wurzel, optionen = {}) {
    this.wurzel = wurzel;
    this.opt = optionen;
    this.wartet = new Map(); // aufgeschobenes Neuzeichnen, je Aufruf nur das letzte
    this.zettelEl = null;
    this.tippsBlatt = null;
    try {
      const blatt = new CSSStyleSheet();
      blatt.replaceSync(PebsMarkieren.stil(optionen));
      const neu = [blatt];
      if (optionen.tips) {
        this.tippsBlatt = new CSSStyleSheet();
        this.tippsBlatt.replaceSync(`${optionen.tips} { visibility:hidden !important; }`);
        this.tippsBlatt.disabled = true;
        neu.push(this.tippsBlatt);
      }
      wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), ...neu];
    } catch (e) {
      /* ältere Browser: ohne eigenen Stil */
    }
    if (!wurzel || typeof wurzel.addEventListener !== "function") return; // ohne echtes DOM (Tests)
    wurzel.addEventListener("pointerdown", (e) => this._runter(e), true);
    wurzel.addEventListener("click", (e) => this._klickVorher(e), true);
    wurzel.addEventListener("click", (e) => this._klickNachher(e));
    PebsMarkieren.global();
  }

  static stil(o) {
    return `${o.nurIn || ":host"} { -webkit-user-select:text; user-select:text; -webkit-touch-callout:default; }
    ${PebsMarkieren.NICHT_MARKIERBAR} { -webkit-user-select:none; user-select:none; }
    input, textarea, [contenteditable]:not([contenteditable="false"]) { -webkit-user-select:text; user-select:text; }
    .pebs-mk-zettel { position:absolute; z-index:30; box-sizing:border-box; min-width:130px; max-width:min(300px, calc(100% - 8px));
      padding:8px 10px 6px; border-radius:10px; border:1px solid var(--divider-color, #ddd); text-align:left; white-space:normal;
      background:var(--card-background-color, var(--ha-card-background, #fff)); color:var(--primary-text-color, #212121);
      box-shadow:0 4px 14px rgba(0,0,0,.22); font-size:.82rem; line-height:1.4; font-weight:normal; letter-spacing:normal;
      -webkit-user-select:text; user-select:text; pointer-events:auto; cursor:auto; }
    .pebs-mk-inhalt { overflow-wrap:anywhere; }
    .pebs-mk-inhalt.pebs-mk-text { white-space:pre-line; }
    .pebs-mk-leiste { display:flex; justify-content:flex-end; gap:6px; margin-top:6px; }
    .pebs-mk-zettel button { all:unset; display:inline-flex; align-items:center; box-sizing:border-box; padding:3px 10px; min-height:26px;
      border-radius:13px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.78rem; line-height:1.2;
      color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
    .pebs-mk-zettel button:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
    .pebs-mk-zettel button.pebs-mk-zu { color:var(--secondary-text-color, #727272); }`;
  }

  // Markierter Text in dieser Karte?
  markiert() {
    let s = null;
    try {
      s = this.wurzel.getSelection ? this.wurzel.getSelection() : document.getSelection();
    } catch (e) {
      s = null;
    }
    if (!s || s.isCollapsed || !s.rangeCount || !String(s).trim()) return false;
    const drin = (n) => !!n && (n === this.wurzel.host || this.wurzel.contains(n));
    if (drin(s.anchorNode) || drin(s.focusNode)) return true;
    try {
      const r = s.getComposedRanges ? s.getComposedRanges({ shadowRoots: [this.wurzel] })[0] : null;
      return !!r && (drin(r.startContainer) || drin(r.endContainer));
    } catch (e) {
      return false;
    }
  }

  belegt() {
    if (this.zettelEl && !this.zettelEl.isConnected) this.zettelZu(false);
    return !!this.zettelEl || this.markiert();
  }

  // Am Anfang des Neuzeichnens: if (this._mk.halten(() => this._render())) return; – später kommt jeder Aufruf einmal dran
  halten(weiter) {
    if (!this.belegt()) return false;
    const k = String(weiter);
    this.wartet.delete(k);
    this.wartet.set(k, weiter);
    PebsMarkieren.wartende.add(this);
    return true;
  }

  nachholen() {
    if (PebsMarkieren.unten || this.belegt()) return;
    PebsMarkieren.wartende.delete(this);
    const alle = [...this.wartet.values()];
    this.wartet.clear();
    alle.forEach((f) => {
      try {
        f();
      } catch (e) {
        console.error(e);
      }
    });
  }

  // Knopf antippen beendet die Markierung, damit er wirkt; in Text tippen erledigt der Browser selbst
  _runter(e) {
    if (e.button || !this.markiert()) return;
    let weg = !!this.opt.nurIn;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) {
        weg = true;
        break;
      }
      const st = getComputedStyle(el);
      const us = st.userSelect || st.webkitUserSelect;
      if (us && us !== "auto") {
        weg = us === "none";
        break;
      }
    }
    if (weg) {
      try {
        document.getSelection().removeAllRanges();
      } catch (e2) {
        /* nichts */
      }
    }
  }

  // Ende einer Markierung (ziehen, doppelt oder dreifach klicken): nicht auf- und zuklappen oder auswählen
  _klickVorher(e) {
    if (e.button || !this.markiert()) return;
    let zusammenfassung = false;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.matches(PebsMarkieren.STEUERUNG)) return;
      if (el.localName === "summary") zusammenfassung = true;
    }
    e.stopImmediatePropagation();
    e.stopPropagation();
    if (zusammenfassung) e.preventDefault();
  }

  _klickNachher(e) {
    if (e.button || this.markiert()) return;
    let quelle = null;
    for (const el of e.composedPath()) {
      if (el === this.wurzel) break;
      if (!el || el.nodeType !== 1) continue;
      if (el.classList.contains("pebs-mk-zettel") || el.matches(PebsMarkieren.AKTION)) return;
      if (this.opt.aktionen && el.matches(this.opt.aktionen)) return;
      if (!quelle) quelle = PebsMarkieren.quelle(el, this.opt.titel);
    }
    if (!quelle) return;
    // erst nach den Klick-Handlern der Karte: zeichnet sie dabei neu, war es eine Aktion – dann kein Zettel
    const pfad = e.composedPath();
    const ort = { clientX: e.clientX, clientY: e.clientY, composedPath: () => pfad };
    setTimeout(() => {
      if (quelle.el.isConnected && !this.markiert()) {
        this.zeigen(quelle.html != null ? quelle.html : { text: quelle.text }, ort, quelle.el);
      }
    }, 0);
  }

  static quelle(el, mitTitel) {
    const tip = el.getAttribute("data-tip");
    if (tip && tip.trim()) return { el, html: tip };
    if (typeof SVGElement !== "undefined" && el instanceof SVGElement) {
      const t = [...el.children].find((k) => k.localName === "title");
      const text = t ? t.textContent.trim() : "";
      if (text) return { el, text };
    }
    const titel = mitTitel ? (el.getAttribute("title") || "").trim() : "";
    return titel ? { el, text: titel } : null;
  }

  // Zettel mit den Werten (html: Text mit HTML der Karte, sonst { text }); behaelter: wohin (auch die Wurzel selbst)
  zeigen(inhaltWert, ereignis, el, behaelter) {
    this.zettelZu(false);
    const pfad = ereignis && ereignis.composedPath ? ereignis.composedPath() : [];
    // Kind ohne eigenes Schatten-DOM (dort würde der Zettel nicht gezeigt), sonst die Wurzel selbst
    const ohne = (x) => x && x.nodeType === 1 && !x.shadowRoot && !/^(style|link|script|template)$/.test(x.localName);
    behaelter = behaelter
      || pfad.find((x) => x && x.localName === "ha-card" && this.wurzel.contains(x))
      || (el && el.closest && el.closest("ha-card"))
      || this.wurzel.querySelector("ha-card")
      || [...this.wurzel.children].find(ohne)
      || this.wurzel;
    const mass = behaelter.host || behaelter; // an der Wurzel selbst: an der Karte messen
    const z = document.createElement("div");
    z.className = "pebs-mk-zettel";
    z.setAttribute("role", "dialog");
    z.setAttribute("aria-label", "Werte");
    z.innerHTML = '<div class="pebs-mk-inhalt"></div><div class="pebs-mk-leiste">'
      + '<button type="button" class="pebs-mk-kopieren">Kopieren</button>'
      + '<button type="button" class="pebs-mk-zu" title="Schließen" aria-label="Schließen">✕</button></div>';
    const inhalt = z.firstElementChild;
    if (typeof inhaltWert === "string") inhalt.innerHTML = inhaltWert;
    else {
      inhalt.textContent = (inhaltWert && inhaltWert.text) || "";
      inhalt.classList.add("pebs-mk-text");
    }
    z.querySelector(".pebs-mk-kopieren").addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const k = ev.currentTarget;
      const ok = await PebsMarkieren.kopieren(inhalt.innerText.trim());
      k.textContent = ok ? "✓ Kopiert" : "✗ Nicht kopiert";
      clearTimeout(k._uhr);
      k._uhr = setTimeout(() => { k.textContent = "Kopieren"; }, 1800);
    });
    z.querySelector(".pebs-mk-zu").addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.zettelZu();
    });
    if (getComputedStyle(mass).position === "static") mass.style.position = "relative";
    behaelter.appendChild(z);
    this.zettelEl = z;
    PebsMarkieren.offen.add(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = false;
    this._legen(z, mass, ereignis, el);
  }

  _legen(z, b, e, el) {
    const er = el && el.getBoundingClientRect ? el.getBoundingClientRect() : b.getBoundingClientRect();
    const x = e && e.clientX ? e.clientX : er.left + er.width / 2;
    const y = e && e.clientY ? e.clientY : er.top + er.height / 2;
    const br = b.getBoundingClientRect();
    const ox = br.left + b.clientLeft;
    const oy = br.top + b.clientTop;
    const zb = z.offsetWidth;
    const zh = z.offsetHeight;
    const bb = b.clientWidth;
    const bh = b.clientHeight;
    const links = Math.max(4, Math.min(x - ox - zb / 2, bb - zb - 4));
    let oben = y - oy + 16;
    if (oben + zh > bh - 4 && y - oy - zh - 16 >= 4) oben = y - oy - zh - 16;
    const st = getComputedStyle(b);
    const schneidet = st.overflowX !== "visible" || st.overflowY !== "visible";
    if (schneidet && (oben + zh > bh - 2 || oben < 2 || zb > bb - 8)) {
      // Karte zu klein und schneidet ab: über allem am Bildschirm festmachen
      z.style.position = "fixed";
      const fl = Math.max(4, Math.min(x - zb / 2, window.innerWidth - zb - 4));
      const fo = y + 16 + zh > window.innerHeight - 4 ? Math.max(4, y - zh - 16) : y + 16;
      z.style.left = `${fl}px`;
      z.style.top = `${fo}px`;
      const ist = z.getBoundingClientRect(); // ein Vorfahr mit transform verschiebt „fixed“ – ausgleichen
      z.style.left = `${2 * fl - ist.left}px`;
      z.style.top = `${2 * fo - ist.top}px`;
      return;
    }
    z.style.left = `${links}px`;
    z.style.top = `${oben}px`;
  }

  zettelZu(nachholen = true) {
    if (this.zettelEl) this.zettelEl.remove();
    this.zettelEl = null;
    PebsMarkieren.offen.delete(this);
    if (this.tippsBlatt) this.tippsBlatt.disabled = true;
    if (nachholen) PebsMarkieren.spaeter();
  }

  static async kopieren(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {
      /* weiter mit dem alten Weg */
    }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(feld);
    feld.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {
      ok = false;
    }
    feld.remove();
    return ok;
  }

  static spaeter(ms = 150) {
    clearTimeout(PebsMarkieren.uhr);
    PebsMarkieren.uhr = setTimeout(() => [...PebsMarkieren.wartende].forEach((m) => m.nachholen()), ms);
  }

  static global() {
    if (PebsMarkieren.bereit || typeof document === "undefined" || typeof document.addEventListener !== "function") return;
    PebsMarkieren.bereit = true;
    document.addEventListener("selectionchange", () => PebsMarkieren.spaeter());
    window.addEventListener("pointerdown", (e) => {
      PebsMarkieren.unten = true;
      const pfad = e.composedPath();
      [...PebsMarkieren.offen].forEach((m) => {
        if (!pfad.includes(m.zettelEl)) m.zettelZu();
      });
      // Tipp außerhalb einer wartenden Karte beendet deren Markierung – wo nichts markierbar ist, hebt der Browser
      // sie sonst nicht auf und die Karte bliebe angehalten
      if (!e.button) {
        [...PebsMarkieren.wartende].forEach((m) => {
          if (!pfad.includes(m.wurzel.host) && m.markiert()) {
            try {
              document.getSelection().removeAllRanges();
            } catch (e2) {
              /* nichts */
            }
          }
        });
      }
    }, true);
    const hoch = () => {
      PebsMarkieren.unten = false;
      PebsMarkieren.spaeter(300);
    };
    window.addEventListener("pointerup", hoch, true);
    window.addEventListener("pointercancel", hoch, true);
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") [...PebsMarkieren.offen].forEach((m) => m.zettelZu());
    }, true);
  }
}
PebsMarkieren.wartende = new Set();
PebsMarkieren.offen = new Set();
PebsMarkieren.unten = false;
PebsMarkieren.LEER = { halten: () => false, zeigen() {}, zettelZu() {}, markiert: () => false };
PebsMarkieren.STEUERUNG = "button, a[href], input, select, textarea, label, option, [role=tab], [role=link], [role=menuitem], "
  + "[role=option], [role=checkbox], [role=switch], [role=slider], [contenteditable]:not([contenteditable=false]), ha-icon-button, "
  + "ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-select, ha-textfield, ha-slider, ha-formfield";
PebsMarkieren.AKTION = `${PebsMarkieren.STEUERUNG}, summary, [role=button], [data-aktion], [data-action], [data-a], [data-tab], [data-pick], [onclick]`;
PebsMarkieren.NICHT_MARKIERBAR = "button, label, select, option, [role=tab], [role=switch], [role=checkbox], [draggable=true], "
  + "ha-icon, ha-svg-icon, ha-state-icon, ha-icon-button, ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-slider, ha-select";
// ------------------------------------------------------------------ Ende „Markieren und kopieren“

// ------------------------------------------------------------------ Weitergeben (gleich in allen peBs-Karten)
// Unter jeder Einschätzung und jedem Eintrag – Befunden, Hinweisen, Empfehlungen, Fristen, Buchungen, Antworten von
// Claude … – stehen vier Knöpfe: „Kopieren“ legt Titel und Text in die Zwischenablage (auch ohne HTTPS). „Teilen“ schickt
// sie an eine App: in der Android-App von Home Assistant über die Android-Auswahl „Teilen mit …“ (ein intent:-Link, den
// die App an Android weiterreicht), im Browser mit HTTPS über die Teilen-Funktion des Systems, sonst wird kopiert.
// „Als Aufgabe“ öffnet das Formular „Neue Aufgabe“ von peBs Familienaufgaben vorausgefüllt über der Seite (ohne
// Familienaufgaben fehlt der Knopf). „Claude fragen“ schickt eine Frage samt Text des Eintrags an den peBs Assistenten
// (Dienst frage); dieselbe Claude-Aufgabe, die dort die Dokumente auswertet, beantwortet sie. Frage, Stand und Antwort
// stehen danach unter dem Eintrag (Websocket pebs_assistent/fragen) – die Antwort wieder mit Kopieren, Teilen, Als
// Aufgabe. Unter der letzten Antwort steht „Antworten“: Das Feld öffnet sich genau dort, die Antwort geht mit
// antwort_auf als weitere Frage zum selben Eintrag (Assistent ab 1.68.0). Mit erledigen = { domain, ziel, was } – nur
// bei Einträgen, die sich abhaken lassen, z. B. offenen Hinweisen – darf Claude den Eintrag abhaken, wenn die Frage
// sagt, dass er erledigt ist: Der Assistent ruft dann <domain>.eintrag_erledigt auf (ziel, auftrag, grund, antwort →
// ok, text, ziele); das Ergebnis steht unter der Antwort, mit „Rückgängig“ (Dienst auftrag, aktion erledigt_zurueck).
// Angelegte Aufgaben merkt sich peBs Familienaufgaben (ab 1.13.0, Feld „verweis“ = Schlüssel des Eintrags,
// Dienst verweise): Unter dem Eintrag steht dann auf jedem Gerät „Als Aufgabe angelegt: …“ mit Link, erledigte mit
// „erledigt“, gelöschte nicht mehr (bei älteren Fassungen nur auf dem Gerät, das sie angelegt hat).
// Karte: PebsWeitergeben.knoepfe(this, { id, titel, text, quelle, tags, aufgabe, notiz, kopieren, betreff, frist,
// geplant, fragen, dom }[, { klasse, kompakt }]) gibt die Leiste als HTML zurück – id = fester Schlüssel des Eintrags
// (sonst der Titel), quelle = Name der Integration, aufgabe = Titel der Aufgabe (sonst titel), notiz = Notiz der Aufgabe
// (sonst Titel, Text und Herkunft), kopieren = nur dieser Text beim Kopieren, frist bzw. geplant = Frist bzw. Termin der
// Aufgabe (JJJJ-MM-TT; vergangene Daten bleiben leer), fragen: false = ohne „Claude fragen“ (z. B. wo die Karte eigene
// Rückfragen hat), dom: true bzw. ein CSS-Selektor = den Text erst beim Tippen aus dem umgebenden Bereich lesen (was
// dort zu sehen ist, ohne Knöpfe und Eingabefelder) – für Abschnitte, deren Text sich schwer zusammensetzen lässt.
// Klicks und Eingaben fängt der Baustein selbst an this.shadowRoot ab, in der Erfassungsphase – so klappt ein
// umgebender Klick-Bereich nichts auf oder zu. PebsWeitergeben.text(...teile) setzt Zeilen ohne leere Teile zusammen.
class PebsWeitergeben {
  static knoepfe(karte, e, opt = {}) {
    if (!karte || !e || !(e.titel || e.text)) return "";
    const k = PebsWeitergeben.schluessel(e);
    PebsWeitergeben.ablegen(karte, k, e);
    PebsWeitergeben.binden(karte);
    if (!PebsWeitergeben.karten) PebsWeitergeben.karten = new Set();
    PebsWeitergeben.karten.add(karte);
    PebsWeitergeben.verweiseLaden(karte);
    const esc = PebsWeitergeben.esc;
    const knopf = (art, icon, text, hinweis) => `<button type="button" class="pebs-wg-knopf" data-pebs-wg="${art}" data-pebs-wg-k="${k}" title="${esc(hinweis)}"><ha-icon icon="${icon}"></ha-icon><span>${text}</span></button>`;
    const fragen = PebsWeitergeben.fragenDa(karte, e);
    if (fragen) PebsWeitergeben.fragenLaden(karte, e.quelle);
    const klassen = ["pebs-wg", opt.klasse || "", opt.kompakt ? "pebs-wg-kompakt" : ""].filter(Boolean).join(" ");
    return `<div class="${esc(klassen)}" data-pebs-wg-leiste="${k}">`
      + knopf("kopieren", "mdi:content-copy", "Kopieren", "Text in die Zwischenablage kopieren")
      + knopf("teilen", "mdi:share-variant", "Teilen", "An eine App senden, z. B. WhatsApp oder E-Mail")
      + (PebsWeitergeben.aufgabenDa(karte) ? knopf("aufgabe", "mdi:clipboard-plus-outline", "Als Aufgabe", "Als Aufgabe in peBs Familienaufgaben anlegen – das Formular öffnet sich vorausgefüllt") : "")
      + (fragen ? knopf("fragen", "mdi:chat-question-outline", "Claude fragen", "Frage zu diesem Eintrag an Claude – die Antwort erscheint hier") : "")
      + `<div class="pebs-wg-unten" data-pebs-wg-unten="${k}">${PebsWeitergeben.untenHtml(karte, k, e)}</div></div>`;
  }

  // Zeilen zusammensetzen: leere Teile fallen weg, Listen werden aufgelöst
  static text(...teile) {
    return teile.flat(3).map((t) => (t === null || t === undefined || t === false ? "" : String(t).trim())).filter(Boolean).join("\n");
  }

  static schluessel(e) {
    const s = `${e.quelle || ""}|${e.id || e.titel || e.text || ""}`;
    let h = 0x811c9dc5;
    for (let i = 0; i < s.length; i += 1) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return `w${h.toString(36)}`;
  }

  static ablegen(karte, k, e) {
    if (!karte.__pebsWg) karte.__pebsWg = new Map();
    const m = karte.__pebsWg;
    m.delete(k);
    m.set(k, e);
    if (m.size > 800) [...m.keys()].slice(0, 400).forEach((alt) => m.delete(alt));
  }

  static binden(karte) {
    const w = karte.shadowRoot;
    if (!w || typeof w.addEventListener !== "function") return;
    if (!w.__pebsWgBlatt) {
      try {
        w.__pebsWgBlatt = new CSSStyleSheet();
        w.__pebsWgBlatt.replaceSync(PebsWeitergeben.STIL);
      } catch (x) {
        w.__pebsWgBlatt = "ohne"; // ältere Browser: ohne eigenen Stil
      }
    }
    // Setzt eine Karte ihre Stile später neu, den eigenen wieder dazunehmen
    if (w.__pebsWgBlatt !== "ohne" && Array.isArray(w.adoptedStyleSheets) && !w.adoptedStyleSheets.includes(w.__pebsWgBlatt)) {
      try {
        w.adoptedStyleSheets = [...w.adoptedStyleSheets, w.__pebsWgBlatt];
      } catch (x) {
        /* ohne eigenen Stil */
      }
    }
    if (w.__pebsWgAn) return;
    w.__pebsWgAn = true;
    w.addEventListener("click", (ev) => {
      const el = ev.target && ev.target.closest ? ev.target.closest("[data-pebs-wg]") : null;
      if (el) {
        ev.preventDefault();
        ev.stopPropagation();
        PebsWeitergeben.klick(karte, el);
      } else if (ev.target && ev.target.closest && ev.target.closest(".pebs-wg-form")) {
        ev.stopPropagation(); // Tipp ins Frage-Feld: nichts auf- oder zuklappen
      }
    }, true);
    // Eingaben im Frage-Feld merken (übersteht das Neuzeichnen der Karte) und nicht an die Karte weitergeben
    const eingabe = (ev) => {
      const el = ev.target;
      if (!el || !el.dataset || !el.dataset.pebsWgFeld) return;
      ev.stopPropagation();
      const f = karte.__pebsWgFrage;
      if (f) f[el.dataset.pebsWgFeld] = el.value;
      PebsWeitergeben.schreibmarke(karte, el);
    };
    w.addEventListener("input", eingabe, true);
    w.addEventListener("change", eingabe, true);
    w.addEventListener("keydown", (ev) => {
      if (ev.target && ev.target.dataset && ev.target.dataset.pebsWgFeld) ev.stopPropagation();
    }, true);
    ["focusin", "keyup", "pointerup"].forEach((art) => w.addEventListener(art, (ev) => PebsWeitergeben.schreibmarke(karte, ev.target), true));
    // Verlässt man das Frage-Feld selbst (es ist danach noch da), bleibt es beim Neuzeichnen unausgewählt
    w.addEventListener("focusout", (ev) => {
      const el = ev.target;
      if (!el || !el.dataset || el.dataset.pebsWgFeld !== "text") return;
      setTimeout(() => {
        const f = karte.__pebsWgFrage;
        if (f && el.isConnected && w.activeElement !== el) f.tippt = 0;
      }, 0);
    }, true);
    // Zeichnet die Karte neu, während im Frage-Feld getippt wird: Feld wieder auswählen, Schreibmarke an dieselbe Stelle
    if (!w.__pebsWgBeobachter && typeof MutationObserver === "function") {
      w.__pebsWgBeobachter = new MutationObserver(() => {
        const f = karte.__pebsWgFrage;
        if (!f || !f.tippt || Date.now() - f.tippt > 300000) return;
        const feld = w.querySelector(`[data-pebs-wg-unten="${f.k}"] textarea`);
        if (!feld || w.activeElement === feld || (w.activeElement && w.activeElement !== feld)) return;
        const pos = Math.min(typeof f.pos === "number" ? f.pos : feld.value.length, feld.value.length);
        try {
          feld.focus({ preventScroll: true }); // löst „focusin“ aus und würde die Stelle überschreiben – daher vorher gemerkt
          feld.setSelectionRange(pos, pos);
          f.pos = pos;
        } catch (x) {
          /* Feld nicht auswählbar */
        }
      });
      w.__pebsWgBeobachter.observe(w, { childList: true, subtree: true });
    }
  }

  // Merkt, dass im Frage-Feld getippt wird, und wo die Schreibmarke steht
  static schreibmarke(karte, el) {
    if (!el || !el.dataset || el.dataset.pebsWgFeld !== "text") return;
    const f = karte.__pebsWgFrage;
    if (!f) return;
    f.tippt = Date.now();
    if (typeof el.selectionStart === "number") f.pos = el.selectionStart;
  }

  static async klick(karte, el) {
    const art = el.dataset.pebsWg;
    if (art === "oeffnen") {
      PebsWeitergeben.navigieren(el.getAttribute("href"));
      return;
    }
    if (el.disabled) return;
    const k = el.dataset.pebsWgK;
    const e = karte.__pebsWg && karte.__pebsWg.get(k);
    if (art === "frage-weg") {
      await PebsWeitergeben.frageWeg(karte, el);
      return;
    }
    if (art === "erledigt-zurueck") {
      await PebsWeitergeben.erledigtZurueck(karte, el);
      return;
    }
    if (!e) return;
    if (e.dom) {
      e.text = PebsWeitergeben.bereichText(el, e);
      if (e.text.startsWith(`${e.titel}\n`)) e.text = e.text.slice(e.titel.length + 1);
    }
    if (art === "kopieren") {
      const ok = await PebsWeitergeben.kopieren(PebsWeitergeben.kopierText(e));
      PebsWeitergeben.meldung(karte, el, ok ? "Kopiert" : "Kopieren ging nicht", ok);
    } else if (art === "teilen") {
      await PebsWeitergeben.teilen(karte, el, e);
    } else if (art === "aufgabe") {
      await PebsWeitergeben.alsAufgabe(karte, el, e, k);
    } else if (art === "fragen") {
      PebsWeitergeben.fragenFormular(karte, k);
    } else if (art === "antworten") {
      PebsWeitergeben.fragenFormular(karte, k, el.dataset.pebsWgQ || "");
    } else if (art === "fragen-zu") {
      karte.__pebsWgFrage = null;
      PebsWeitergeben.aktualisieren(karte, k);
    } else if (art === "senden") {
      await PebsWeitergeben.fragenSenden(karte, el, e, k);
    }
  }

  // Sichtbarer Text des Bereichs um die Leiste (ohne Knöpfe, Felder, Symbole und Erklärungen)
  static bereichText(el, e) {
    const leiste = el && el.closest ? el.closest("[data-pebs-wg-leiste]") : null;
    if (!leiste) return e.text || "";
    const wurzel = (typeof e.dom === "string" && leiste.closest(e.dom)) || leiste.parentElement;
    return PebsWeitergeben.domText(wurzel);
  }

  static domText(wurzel) {
    if (!wurzel) return "";
    const BLOCK = /^(DIV|P|LI|TR|H[1-6]|SECTION|TABLE|THEAD|TBODY|UL|OL|DL|DT|DD|DETAILS|SUMMARY|FIGURE|ARTICLE|HEADER|FOOTER|BLOCKQUOTE|PRE|HA-CARD)$/;
    const WEG = /^(BUTTON|SELECT|OPTION|INPUT|TEXTAREA|SCRIPT|STYLE|SVG|HA-ICON|DATALIST|TEMPLATE|CANVAS|IMG)$/;
    // Anzeigeart laut Stil: Ausgeblendetes fällt weg; Kästchen in der Zeile (Chips, Marken) bekommen Abstand
    const anzeige = (n) => {
      try {
        return typeof getComputedStyle === "function" && n.isConnected ? getComputedStyle(n).display || "" : "";
      } catch (_) {
        return "";
      }
    };
    let aus = "";
    const gehe = (n) => {
      if (n.nodeType === 3) {
        aus += n.nodeValue.replace(/\s+/g, " ");
        return;
      }
      if (n.nodeType !== 1) return;
      const t = String(n.tagName).toUpperCase();
      const kl = n.classList;
      if (WEG.test(t) || (kl && (kl.contains("pebs-wg") || kl.contains("pebs-hilfe") || kl.contains("pebs-mk-zettel")))) return;
      if (t === "BR") {
        aus += "\n";
        return;
      }
      const d = n === wurzel ? "" : anzeige(n);
      if (d === "none") return;
      const block = BLOCK.test(t);
      const kaestchen = !block && d !== "" && d !== "inline" && d !== "contents" && !/^table-/.test(d);
      if (block) aus += "\n";
      else if (kaestchen) aus += " ";
      if (t === "DETAILS" && !n.open) {
        const kopf = [...n.children].find((c) => String(c.tagName).toUpperCase() === "SUMMARY");
        if (kopf) gehe(kopf);
        aus += "\n";
        return;
      }
      n.childNodes.forEach(gehe);
      if (t === "TH") aus += ": ";
      else if (t === "TD") aus += "  ";
      if (block) aus += "\n";
      else if (kaestchen) aus += " ";
    };
    gehe(wurzel);
    return aus.split("\n").map((z) => z.replace(/[ \t]+/g, " ").trim()).filter(Boolean).join("\n");
  }

  static kopierText(e) {
    if (e.kopieren !== undefined && e.kopieren !== null) return String(e.kopieren);
    return [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean).join("\n\n");
  }

  static teilText(e) {
    const teile = [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean);
    if (e.quelle) teile.push(`– aus ${e.quelle} (Home Assistant)`);
    return teile.join("\n\n");
  }

  static kuerzen(t, n) {
    const x = String(t || "").trim();
    return x.length <= n ? x : `${x.slice(0, n - 1).trimEnd()}…`;
  }

  // Zwischenablage – ohne HTTPS (lokale Adresse, VPN) gibt es navigator.clipboard nicht, dann über ein Textfeld
  static async kopieren(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (x) {
      /* weiter mit dem alten Weg */
    }
    const feld = document.createElement("textarea");
    feld.value = text;
    feld.setAttribute("readonly", "");
    feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
    document.body.appendChild(feld);
    feld.select();
    try {
      feld.setSelectionRange(0, text.length);
    } catch (x) {
      /* nicht überall nötig */
    }
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (x) {
      ok = false;
    }
    feld.remove();
    return ok;
  }

  // Android-App von Home Assistant (WebView mit der Schnittstelle „externalApp“)
  static androidApp() {
    const ua = (typeof navigator !== "undefined" && navigator.userAgent) || "";
    return !!window.externalApp || (/Android/i.test(ua) && /Home ?Assistant\//i.test(ua));
  }

  // Die WebView der Android-App kennt navigator.share nicht – dort öffnet ein intent:-Link die Auswahl „Teilen mit …“
  static async teilen(karte, el, e) {
    const titel = e.betreff || e.titel || "";
    const text = PebsWeitergeben.teilText(e);
    if (PebsWeitergeben.androidApp()) {
      const k = encodeURIComponent;
      window.location.href = `intent:#Intent;action=android.intent.action.SEND;type=text/plain;S.android.intent.extra.SUBJECT=${k(titel)};S.android.intent.extra.TEXT=${k(text)};end`;
      return;
    }
    if (navigator.share) {
      try {
        await navigator.share({ title: titel, text });
        return;
      } catch (err) {
        if (err && err.name === "AbortError") return; // Auswahl geschlossen
      }
    }
    const ok = await PebsWeitergeben.kopieren(text);
    PebsWeitergeben.meldung(karte, el, ok ? "Kopiert – in der App einfügen" : "Teilen geht hier nicht", ok);
  }

  static aufgabenDa(karte) {
    const h = karte && karte._hass;
    return !!((h && h.services && h.services.familienaufgaben)
      || (typeof customElements !== "undefined" && customElements.get(PebsWeitergeben.FA_KARTE)));
  }

  // Sprunglink zur Aufgabe auf der Seite mit der Karte von peBs Familienaufgaben (Option „Link“ der Integration)
  static faLink(hass, id) {
    const st = (hass && hass.states) || {};
    let s = st["sensor.familienaufgaben"];
    if (!s) {
      const n = Object.keys(st).find((x) => x.startsWith("sensor.familienaufgaben") && "in_planung" in ((st[x] && st[x].attributes) || {}));
      s = n ? st[n] : null;
    }
    const basis = (s && s.attributes && s.attributes.link) || "/familienaufgaben";
    return `${basis}${basis.includes("?") ? "&" : "?"}aufgabe=${encodeURIComponent(id)}`;
  }

  // Formular von peBs Familienaufgaben vorausgefüllt über dieser Seite (ab Familienaufgaben 1.10.0); ältere Fassungen
  // legen nach Rückfrage direkt an. Abbrechen, Schließen oder die Zurück-Taste legen nichts an.
  static async alsAufgabe(karte, el, e, k) {
    const hass = karte._hass;
    const vorlage = {
      titel: PebsWeitergeben.kuerzen(String(e.aufgabe || e.titel || e.text || "").replace(/\s+/g, " "), 120),
      notiz: PebsWeitergeben.kuerzen(e.notiz || PebsWeitergeben.teilText(e), 5000),
      tags: Array.isArray(e.tags) ? e.tags : e.tags ? [e.tags] : [],
      quelle: e.quelle || "",
      verweis: k,
    };
    const tag = (x) => (/^\d{4}-\d{2}-\d{2}$/.test(String(x || "")) ? String(x) : "");
    if (tag(e.frist)) vorlage.frist = tag(e.frist);
    if (tag(e.geplant)) vorlage.geplant = tag(e.geplant);
    const K = typeof customElements !== "undefined" ? customElements.get(PebsWeitergeben.FA_KARTE) : null;
    let r = null;
    el.disabled = true;
    try {
      if (K && typeof K.neueAufgabe === "function") {
        r = await K.neueAufgabe(hass, vorlage); // null = abgebrochen
      } else if (hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.speichern) {
        // eslint-disable-next-line no-alert
        if (!confirm(`Aufgabe „${vorlage.titel}“ in peBs Familienaufgaben anlegen?`)) return;
        const aufgabe = { titel: vorlage.titel, notiz: vorlage.notiz, tags: vorlage.tags, verweis: k };
        if (vorlage.frist && vorlage.frist >= PebsWeitergeben.heute()) aufgabe.frist = vorlage.frist;
        if (vorlage.geplant && vorlage.geplant >= PebsWeitergeben.heute()) aufgabe.geplant = vorlage.geplant;
        const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "speichern", service_data: { aufgabe }, return_response: true });
        const a = (w && w.response) || {};
        if (!a.ok || !a.aufgabe) throw new Error(a.fehler || "Speichern ging nicht.");
        r = { id: a.aufgabe.id, titel: a.aufgabe.titel };
        PebsWeitergeben.meldung(karte, el, "Aufgabe angelegt", true);
      } else {
        PebsWeitergeben.meldung(karte, el, "peBs Familienaufgaben fehlt", false);
      }
    } catch (err) {
      PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
    } finally {
      el.disabled = false;
    }
    if (r && r.id) {
      const mitVerweis = !!(hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.verweise);
      PebsWeitergeben.merken(k, { id: r.id, titel: r.titel || vorlage.titel, link: r.link || PebsWeitergeben.faLink(hass, r.id), verweis: mitVerweis });
      PebsWeitergeben.aktualisieren(karte, k);
      PebsWeitergeben.verweiseLaden(karte, true);
    }
  }

  static heute() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  // Angelegte Aufgaben aus peBs Familienaufgaben (ab 1.13.0): Verweis → { id, titel, status, link } – für alle Karten
  // der Seite zusammen, höchstens einmal je Minute (sofort = nach dem Anlegen); ohne den Dienst bleibt es beim Gerät
  static async verweiseLaden(karte, sofort = false) {
    const hass = karte && karte._hass;
    if (!hass || !hass.services || !hass.services.familienaufgaben || !hass.services.familienaufgaben.verweise) return;
    if (typeof hass.callWS !== "function") return;
    const s = PebsWeitergeben.server || (PebsWeitergeben.server = { zeit: 0, laeuft: null, liste: null });
    if (s.laeuft) {
      if (!sofort) return;
      await s.laeuft;
    }
    if (!sofort && Date.now() - s.zeit < 60000) return;
    const start = Date.now();
    s.zeit = start;
    s.laeuft = (async () => {
      try {
        const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "verweise", service_data: {}, return_response: true });
        const v = w && w.response && w.response.verweise;
        if (v && typeof v === "object") {
          s.liste = v;
          s.stand = start;
        }
      } catch (x) {
        /* ohne Liste: nur, was dieses Gerät sich gemerkt hat */
      }
    })();
    await s.laeuft;
    s.laeuft = null;
    for (const kk of [...(PebsWeitergeben.karten || [])]) {
      if (!kk.isConnected) PebsWeitergeben.karten.delete(kk);
      else if (kk.shadowRoot && typeof kk.shadowRoot.querySelectorAll === "function") {
        kk.shadowRoot.querySelectorAll("[data-pebs-wg-unten]").forEach((u) => PebsWeitergeben.angelegtZeigen(kk, u.dataset.pebsWgUnten));
      }
    }
  }

  // Aufgabe zu einem Eintrag: aus peBs Familienaufgaben (jedes Gerät), sonst was sich dieses Gerät gemerkt hat
  static angelegt(k) {
    const liste = PebsWeitergeben.server && PebsWeitergeben.server.liste;
    const a = liste && liste[k];
    if (a && a.id) return { id: a.id, titel: a.titel, link: a.link, erledigt: a.status === "erledigt" };
    const g = PebsWeitergeben.gemerkt()[k] || null;
    // mit Verweis angelegt, laut der Liste (geholt nach dem Anlegen) aber nicht mehr da: inzwischen gelöscht
    if (g && (g.verweis || g.server) && liste && (PebsWeitergeben.server.stand || 0) > (g.zeit || 0)) return null;
    return g;
  }

  static angelegtHtml(k) {
    const a = PebsWeitergeben.angelegt(k);
    if (!a || !a.link) return "";
    const esc = PebsWeitergeben.esc;
    return `<span class="pebs-wg-angelegt"><ha-icon icon="mdi:clipboard-check-outline"></ha-icon><span>Als Aufgabe angelegt: <a href="${esc(a.link)}" data-pebs-wg="oeffnen" title="In peBs Familienaufgaben öffnen">${esc(a.titel || "öffnen")}</a>${a.erledigt ? " · erledigt" : ""}</span></span>`;
  }

  // Nur den Hinweis „Als Aufgabe angelegt“ unter einer Leiste erneuern (das Frage-Feld bleibt, wie es ist)
  static angelegtZeigen(karte, k) {
    const w = karte.shadowRoot;
    if (!w || typeof w.querySelectorAll !== "function") return;
    const neu = PebsWeitergeben.angelegtHtml(k);
    w.querySelectorAll(`[data-pebs-wg-unten="${k}"]`).forEach((u) => {
      const alt = u.querySelector(".pebs-wg-angelegt");
      if ((alt ? alt.outerHTML : "") === neu) return;
      if (alt) alt.remove();
      if (neu) u.insertAdjacentHTML("afterbegin", neu);
    });
  }

  // Angelegte Aufgaben je Eintrag auf diesem Gerät (Browser bzw. App) – peBs Familienaufgaben gleicht den Speicher ab,
  // daher nach 20 Sekunden neu lesen
  static gemerkt() {
    if (!PebsWeitergeben.liste || Date.now() - (PebsWeitergeben.listeZeit || 0) > 20000) {
      PebsWeitergeben.listeZeit = Date.now();
      let d = {};
      try {
        d = JSON.parse(window.localStorage.getItem(PebsWeitergeben.SPEICHER) || "{}") || {};
      } catch (x) {
        d = {};
      }
      PebsWeitergeben.liste = d && typeof d === "object" ? d : {};
    }
    return PebsWeitergeben.liste;
  }

  static merken(k, a) {
    PebsWeitergeben.liste = null; // andere Karten haben vielleicht inzwischen etwas gemerkt
    const d = PebsWeitergeben.gemerkt();
    d[k] = { ...a, zeit: Date.now() };
    const alle = Object.entries(d);
    if (alle.length > 300) alle.sort((x, y) => (x[1].zeit || 0) - (y[1].zeit || 0)).slice(0, alle.length - 300).forEach(([n]) => delete d[n]);
    try {
      window.localStorage.setItem(PebsWeitergeben.SPEICHER, JSON.stringify(d));
    } catch (x) {
      /* ohne Speicher nur bis zum Neuladen */
    }
  }

  // Unter den Knöpfen: angelegte Aufgabe, Hinweis nach dem Senden, Frage-Feld, Fragen mit Antworten
  static untenHtml(karte, k, e) {
    const esc = PebsWeitergeben.esc;
    let html = PebsWeitergeben.angelegtHtml(k);
    if (!e || e.fragen === false) return html;
    const h = PebsWeitergeben.hinweise.get(k);
    if (h && Date.now() - h.zeit < 120000) html += `<div class="pebs-wg-klein">${esc(h.text)}</div>`;
    const f = karte.__pebsWgFrage;
    if (f && f.k === k && !f.auf) html += PebsWeitergeben.formularHtml(f, k, e); // „Antworten“: unter der Antwort
    return html + PebsWeitergeben.fragenHtml(karte, k, e);
  }

  // Nach einer Änderung nur die Teile unter den Knöpfen neu zeichnen (die Karte selbst bleibt, wie sie ist)
  static aktualisieren(karte, k) {
    const w = karte.shadowRoot;
    if (!w || typeof w.querySelectorAll !== "function") return;
    const e = karte.__pebsWg && karte.__pebsWg.get(k);
    w.querySelectorAll(`[data-pebs-wg-unten="${k}"]`).forEach((u) => {
      u.innerHTML = PebsWeitergeben.untenHtml(karte, k, e);
    });
  }

  // ---- Claude fragen (über den peBs Assistenten)

  static fragenDa(karte, e) {
    if (!e || e.fragen === false || !e.quelle) return false;
    const h = karte && karte._hass;
    if (!(h && h.services && h.services.pebs_assistent && h.services.pebs_assistent.frage)) return false;
    const c = PebsWeitergeben.fragenCache.get(e.quelle);
    return !(c && c.darf === false);
  }

  static fragenLaden(karte, herkunft, jetzt = false) {
    const hass = karte && karte._hass;
    if (!hass || typeof hass.callWS !== "function") return Promise.resolve();
    let c = PebsWeitergeben.fragenCache.get(herkunft);
    if (!c) {
      c = { zeit: 0, liste: [], darf: true, laedt: null, karten: new Set() };
      PebsWeitergeben.fragenCache.set(herkunft, c);
    }
    c.karten.add(karte);
    if (c.laedt) return c.laedt;
    if (!jetzt && Date.now() - c.zeit < 120000) return Promise.resolve();
    c.laedt = hass.callWS({ type: "pebs_assistent/fragen", herkunft }).then((r) => {
      c.liste = (r && r.fragen) || [];
      c.sofort = !!(r && r.sofort);
      c.naechster = (r && r.naechster_lauf) || "";
      c.darf = true;
    }).catch((err) => {
      if (err && (err.code === "unauthorized" || /unauthori/i.test(String(err.message || err.code || "")))) c.darf = false;
    }).finally(() => {
      c.zeit = Date.now();
      c.laedt = null;
      [...c.karten].forEach((kt) => {
        if (kt.isConnected === false) {
          c.karten.delete(kt);
          return;
        }
        (kt.__pebsWg ? [...kt.__pebsWg.entries()] : []).forEach(([k, e]) => {
          if (e.quelle === herkunft) PebsWeitergeben.aktualisieren(kt, k);
        });
      });
      // Offene Fragen: in einer Minute wieder nachsehen
      clearTimeout(c.uhr);
      if (c.karten.size && c.liste.some((f) => (f.auftraege || []).some((x) => PebsWeitergeben.OFFEN.includes(x.status)))) {
        c.uhr = setTimeout(() => {
          const kt = [...c.karten].find((x) => x.isConnected !== false);
          if (kt) PebsWeitergeben.fragenLaden(kt, herkunft, true);
        }, 60000);
      }
    });
    return c.laedt;
  }

  // auf = Kennung der Antwort von Claude, auf die man antwortet („Antworten“) – das Feld steht dann unter ihr
  static fragenFormular(karte, k, auf = "") {
    const alt = karte.__pebsWgFrage;
    karte.__pebsWgFrage = alt && alt.k === k && (alt.auf || "") === auf ? null : { k, text: "", wann: "sofort", auf };
    if (alt && alt.k !== k) PebsWeitergeben.aktualisieren(karte, alt.k);
    PebsWeitergeben.aktualisieren(karte, k);
    if (karte.__pebsWgFrage) {
      const feld = karte.shadowRoot && karte.shadowRoot.querySelector(`[data-pebs-wg-unten="${k}"] textarea`);
      if (feld) feld.focus();
    }
  }

  static formularHtml(f, k, e) {
    const esc = PebsWeitergeben.esc;
    const c = PebsWeitergeben.fragenCache.get(e.quelle) || {};
    const optionen = [["sofort", c.sofort === false ? "Sofort (ohne Token: beim nächsten Lauf)" : "Sofort"], ["stunden:1", "In 1 Stunde"],
      ["stunden:3", "In 3 Stunden"], ["morgen", "Morgen früh"], ["lauf", "Mit dem nächsten Lauf"]];
    const platz = f.auf ? "Deine Antwort – z. B. „Passt so, ist für mich in Ordnung“"
      : "Frage an Claude zu diesem Eintrag – z. B. „Was ist das?“ oder „Was soll ich tun?“";
    const abhaken = e.erledigen ? " Schreibst du, dass die Sache für dich erledigt oder in Ordnung ist, hakt Claude den Eintrag selbst ab – mit „Rückgängig“ darunter." : "";
    return `<div class="pebs-wg-form${f.auf ? " pebs-wg-antwort" : ""}"><textarea data-pebs-wg-feld="text" rows="2" placeholder="${esc(platz)}">${esc(f.text || "")}</textarea>`
      + `<div class="pebs-wg-zeile"><select data-pebs-wg-feld="wann">${optionen.map(([w, t]) => `<option value="${w}"${w === f.wann ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`
      + `<button type="button" class="pebs-wg-knopf" data-pebs-wg="senden" data-pebs-wg-k="${k}"><ha-icon icon="mdi:send"></ha-icon><span>Senden</span></button>`
      + `<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="fragen-zu" data-pebs-wg-k="${k}"><span>Abbrechen</span></button></div>`
      + `<div class="pebs-wg-klein">${f.auf ? "Claude sieht dazu seine Antwort darüber und den Text dieses Eintrags." : "Claude bekommt dazu den Text dieses Eintrags (wie bei „Kopieren“) und kann in peBs Kontoauszüge und Paperless nachsehen – nur lesend."}${abhaken} Beantwortet wird über die Claude-Aufgabe des peBs Assistenten.</div></div>`;
  }

  static async fragenSenden(karte, el, e, k) {
    const f = karte.__pebsWgFrage || {};
    const feld = karte.shadowRoot && karte.shadowRoot.querySelector(`[data-pebs-wg-unten="${k}"] textarea`);
    const text = String((feld && feld.value) || f.text || "").trim();
    if (!text) {
      PebsWeitergeben.meldung(karte, el, "Bitte eine Frage eingeben", false);
      return;
    }
    const [wann, stunden] = String(f.wann || "sofort").split(":");
    if (e.dom) e.text = PebsWeitergeben.bereichText(el, e);
    el.disabled = true;
    try {
      const r = await karte._hass.callWS({
        type: "call_service", domain: "pebs_assistent", service: "frage", return_response: true,
        service_data: {
          herkunft: e.quelle, schluessel: k, titel: PebsWeitergeben.kuerzen(e.titel || "", 160),
          kontext: PebsWeitergeben.kuerzen([e.titel, e.text].filter(Boolean).join("\n\n"), 4000), text, wann,
          ...(stunden ? { stunden: Number(stunden) } : {}), pfad: `${window.location.pathname}${window.location.search}`.slice(0, 300),
          ...(f.auf ? { antwort_auf: f.auf } : {}), ...(e.erledigen ? { erledigen: e.erledigen } : {}),
          ...(PebsWeitergeben.reiterVon(karte) ? { reiter: PebsWeitergeben.reiterVon(karte) } : {}),
        },
      });
      const a = (r && r.response) || {};
      if (!a.ok) throw new Error(a.fehler || "Senden ging nicht.");
      karte.__pebsWgFrage = null;
      PebsWeitergeben.hinweise.set(k, { text: a.hinweis || "Gesendet.", zeit: Date.now() });
      PebsWeitergeben.aktualisieren(karte, k);
      await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
    } catch (err) {
      PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
    } finally {
      el.disabled = false;
    }
  }

  // ---- Fragen an Claude zählen (orange Zahl am Eintrag, am Bereich und am Reiter)

  static reiterVon(karte) {
    try {
      const r = karte && typeof karte.pebsReiter === "function" ? karte.pebsReiter() : "";
      const t = String(r || "").trim();
      return /^[^\s<>"'`\\/?#&]{1,40}$/.test(t) ? t : "";
    } catch (x) {
      return "";
    }
  }

  static claudeWerte(karte) {
    const h = karte && karte._hass;
    const st = h && h.states && h.states[PebsWeitergeben.CLAUDE_SENSOR];
    return (st && st.attributes) || {};
  }

  static claudeOffen(karte, ...eintraege) {
    const s = PebsWeitergeben.claudeWerte(karte).claude_schluessel;
    if (!s || typeof s !== "object") return 0;
    return eintraege.flat(4).filter(Boolean).reduce((n, e) => {
      const k = typeof e === "string" ? e : PebsWeitergeben.schluessel(e);
      return n + (Number(s[k]) || 0);
    }, 0);
  }

  static claudeAnzahl(karte, quelle, ...ids) {
    return PebsWeitergeben.claudeOffen(karte, ids.flat(4).filter((id) => id !== undefined && id !== null && id !== "").map((id) => ({ id: String(id), quelle })));
  }

  static claudeJeReiter(karte, quelle, reiter = [], rest = reiter[0]) {
    const r = PebsWeitergeben.claudeWerte(karte).claude_reiter;
    const q = r && typeof r === "object" && r[quelle] && typeof r[quelle] === "object" ? r[quelle] : {};
    const aus = {};
    reiter.forEach((x) => { aus[x] = 0; });
    Object.entries(q).forEach(([x, n]) => {
      const ziel = Object.prototype.hasOwnProperty.call(aus, x) ? x : rest;
      if (ziel !== undefined) aus[ziel] = (aus[ziel] || 0) + (Number(n) || 0);
    });
    return aus;
  }

  static claudeReiter(karte, quelle, reiter) {
    const r = PebsWeitergeben.claudeWerte(karte).claude_reiter;
    const q = r && typeof r === "object" ? r[quelle] : null;
    if (!q || typeof q !== "object") return 0;
    if (reiter === undefined || reiter === null) return Object.values(q).reduce((n, x) => n + (Number(x) || 0), 0);
    return Number(q[String(reiter)]) || 0;
  }

  static claudeZahl(karte, n, opt = {}) {
    const z = Number(n) || 0;
    if (z <= 0) return "";
    if (karte) PebsWeitergeben.binden(karte);
    const titel = opt.titel || `${z === 1 ? "1 Frage" : `${z} Fragen`} an Claude – offen oder die Antwort noch nicht gesehen`;
    return `<span class="pebs-claude-zahl" title="${PebsWeitergeben.esc(titel)}"><ha-icon icon="mdi:chat-question-outline"></ha-icon>${z > 99 ? "99+" : z}</span>`;
  }

  static claudeNeu(karte, hass) {
    const st = hass && hass.states && hass.states[PebsWeitergeben.CLAUDE_SENSOR];
    if (!karte || karte.__pebsClaudeObj === st) return false;
    karte.__pebsClaudeObj = st;
    const a = (st && st.attributes) || {};
    const stand = JSON.stringify([a.claude_schluessel || null, a.claude_reiter || null]);
    const erst = karte.__pebsClaudeStand === undefined;
    if (karte.__pebsClaudeStand === stand) return false;
    karte.__pebsClaudeStand = stand;
    return !erst;
  }

  static zeitText(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const heute = new Date();
    const uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    if (d.toDateString() === heute.toDateString()) return `heute ${uhr}`;
    const morgen = new Date(heute.getTime() + 86400000);
    if (d.toDateString() === morgen.toDateString()) return `morgen ${uhr}`;
    return `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" })} ${uhr}`;
  }

  static fragenHtml(karte, k, e) {
    const c = PebsWeitergeben.fragenCache.get(e.quelle);
    const f = c && (c.liste || []).find((x) => x.schluessel === k);
    if (!f || !(f.auftraege || []).length) return "";
    const esc = PebsWeitergeben.esc;
    const zt = PebsWeitergeben.zeitText;
    const lauf = `beim nächsten Lauf${c.naechster ? ` (${zt(c.naechster)})` : ""}`;
    const liste = f.auftraege.slice(-5);
    const offenesFeld = karte.__pebsWgFrage && karte.__pebsWgFrage.k === k ? karte.__pebsWgFrage : null;
    return liste.map((x, i) => {
      const stand = {
        geplant: `geplant für ${zt(x.faellig)}`,
        faellig: x.wann === "lauf" || !c.sofort ? `kommt ${lauf} dran` : "Claude wird gestartet …",
        laeuft: `Claude arbeitet daran${x.gestartet ? ` (seit ${zt(x.gestartet)})` : ""}`,
        beantwortet: `beantwortet ${zt(x.beantwortet)}`,
        abgebrochen: "abgebrochen",
        fehler: x.fehler || "nicht beantwortet",
      }[x.status] || x.status;
      const neu = x.status === "beantwortet" && (!x.gelesen || PebsWeitergeben.neuGezeigt.has(x.id));
      if (x.status === "beantwortet" && !x.gelesen && !PebsWeitergeben.neuGezeigt.has(x.id)) {
        PebsWeitergeben.neuGezeigt.add(x.id);
        karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", service_data: { aktion: "gelesen", auftrag: x.id } }).catch(() => {});
      }
      const offen = PebsWeitergeben.OFFEN.includes(x.status);
      let html = `<div class="pebs-wg-auftrag${neu ? " pebs-wg-neu" : ""}"><div class="pebs-wg-q"><ha-icon icon="mdi:account-question-outline"></ha-icon><div><div class="pebs-wg-text">${esc(x.text)}</div><div class="pebs-wg-klein">${esc(stand)}${neu ? " · <b>neu</b>" : ""}</div></div></div>`;
      if (x.antwort) {
        const quellen = (x.quellen || []).map((q) => q.titel || (q.paperless_id ? `Paperless #${q.paperless_id}` : "")).filter(Boolean);
        const wg = PebsWeitergeben.knoepfe(karte, {
          id: `antwort:${x.id}`, titel: `Antwort von Claude: ${e.titel || ""}`, fragen: false, quelle: e.quelle, tags: e.tags,
          aufgabe: `${e.titel || ""}: ${String(x.text || "").split("\n")[0]}`, kopieren: x.antwort,
          text: [`Frage (${zt(x.erstellt)}):\n${x.text}`, `Antwort von Claude (${zt(x.beantwortet)}):\n${x.antwort}`, x.erledigt && x.erledigt.ok && !x.erledigt.zurueck ? `Von Claude abgehakt: ${x.erledigt.text}` : "", quellen.length ? `Quellen:\n${quellen.map((q) => `• ${q}`).join("\n")}` : "", `Zum Eintrag:\n${e.text || ""}`].filter(Boolean).join("\n\n"),
        }, { kompakt: true });
        html += `<div class="pebs-wg-a"><ha-icon icon="mdi:robot-outline"></ha-icon><div><div class="pebs-wg-text">${esc(x.antwort)}</div>${quellen.length ? `<div class="pebs-wg-klein">Quellen: ${esc(quellen.join(" · "))}</div>` : ""}${PebsWeitergeben.erledigtHtml(k, x)}${wg}</div></div>`;
      }
      // „Antworten“ nur unter der letzten Antwort – das Feld öffnet sich direkt darunter
      const antworten = i === liste.length - 1 && x.status === "beantwortet" ? `<button type="button" class="pebs-wg-knopf" data-pebs-wg="antworten" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" title="Claude auf diese Antwort antworten – direkt hier"><ha-icon icon="mdi:reply-outline"></ha-icon><span>Antworten</span></button>` : "";
      html += `<div class="pebs-wg-zeile">${antworten}<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="frage-weg" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" data-pebs-wg-aktion="${offen ? "abbrechen" : "entfernen"}"><span>${offen ? "Abbrechen" : "Entfernen"}</span></button></div>`;
      if (offenesFeld && offenesFeld.auf === x.id) html += PebsWeitergeben.formularHtml(offenesFeld, k, e);
      return `${html}</div>`;
    }).join("");
  }

  static async frageWeg(karte, el) {
    const k = el.dataset.pebsWgK;
    const e = karte.__pebsWg && karte.__pebsWg.get(k);
    el.disabled = true;
    try {
      await karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", return_response: true, service_data: { aktion: el.dataset.pebsWgAktion, auftrag: el.dataset.pebsWgQ } });
    } catch (err) {
      PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
    }
    if (e) await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
  }

  // Ab Assistent 1.68.0: Claude hat den Eintrag abgehakt (bzw. es ging nicht, bzw. es ist zurückgenommen)
  static erledigtHtml(k, x) {
    const r = x && x.erledigt;
    if (!r || !r.text) return "";
    const esc = PebsWeitergeben.esc;
    const zt = PebsWeitergeben.zeitText;
    if (r.zurueck) return `<div class="pebs-wg-erl pebs-wg-erl-zurueck"><ha-icon icon="mdi:undo-variant"></ha-icon><span>${esc(r.zurueck_text || "Abhaken zurückgenommen")} · ${esc(zt(r.zurueck))}</span></div>`;
    if (!r.ok) return `<div class="pebs-wg-erl pebs-wg-erl-fehler"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><span>Nicht abgehakt: ${esc(r.text)}</span></div>`;
    return `<div class="pebs-wg-erl"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>${esc(String(r.text).replace(/\.\s*$/, ""))} – von Claude${r.zeit ? `, ${esc(zt(r.zeit))}` : ""}</span>`
      + `<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="erledigt-zurueck" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" title="Den Eintrag wieder öffnen"><ha-icon icon="mdi:undo-variant"></ha-icon><span>Rückgängig</span></button></div>`;
  }

  static async erledigtZurueck(karte, el) {
    const k = el.dataset.pebsWgK;
    const e = karte.__pebsWg && karte.__pebsWg.get(k);
    el.disabled = true;
    try {
      const r = await karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", return_response: true, service_data: { aktion: "erledigt_zurueck", auftrag: el.dataset.pebsWgQ } });
      const a = (r && r.response) || {};
      if (!a.ok) throw new Error(a.fehler || "Zurücknehmen ging nicht.");
      PebsWeitergeben.hinweise.set(k, { text: a.text || "Zurückgenommen.", zeit: Date.now() });
    } catch (err) {
      PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
    } finally {
      el.disabled = false;
    }
    if (e) await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
  }

  // Kurze Rückmeldung am Knopf (ist er inzwischen neu gezeichnet, am neuen)
  static meldung(karte, el, text, ok = true) {
    const w = karte.shadowRoot;
    if (el && !el.isConnected && w && typeof w.querySelector === "function") {
      el = w.querySelector(`[data-pebs-wg="${el.dataset.pebsWg}"][data-pebs-wg-k="${el.dataset.pebsWgK}"]`) || el;
    }
    if (!el || !el.isConnected) return;
    if (el.__pebsWgVorher === undefined) el.__pebsWgVorher = el.innerHTML;
    el.innerHTML = `<ha-icon icon="${ok ? "mdi:check" : "mdi:alert-circle-outline"}"></ha-icon><span>${PebsWeitergeben.esc(text)}</span>`;
    el.classList.toggle("pebs-wg-ok", !!ok);
    el.classList.toggle("pebs-wg-fehler", !ok);
    clearTimeout(el.__pebsWgUhr);
    el.__pebsWgUhr = setTimeout(() => {
      el.innerHTML = el.__pebsWgVorher;
      el.__pebsWgVorher = undefined;
      el.classList.remove("pebs-wg-ok", "pebs-wg-fehler");
    }, 2500);
  }

  static navigieren(pfad) {
    if (!pfad) return;
    if (/^https?:/i.test(pfad)) {
      window.open(pfad, "_blank", "noopener");
      return;
    }
    window.history.pushState(null, "", pfad);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  static esc(s) {
    return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
}
PebsWeitergeben.FA_KARTE = "familienaufgaben-karte";
PebsWeitergeben.SPEICHER = "pebs-weitergeben-aufgaben";
PebsWeitergeben.OFFEN = ["geplant", "faellig", "laeuft"];
PebsWeitergeben.liste = null;
PebsWeitergeben.fragenCache = new Map(); // Herkunft → { zeit, liste, darf, sofort, naechster, laedt, karten, uhr }
PebsWeitergeben.hinweise = new Map(); // Schlüssel → Hinweis nach dem Senden
PebsWeitergeben.neuGezeigt = new Set(); // Antworten, die beim Zeigen neu waren (bleiben bis zum Neuladen markiert)
PebsWeitergeben.CLAUDE_SENSOR = "sensor.pebs_assistent_in_arbeit"; // Zahlen der Fragen an Claude (Assistent ab 1.97.0)
PebsWeitergeben.STIL = `.pebs-claude-zahl { display:inline-flex; align-items:center; justify-content:center; gap:2px; box-sizing:border-box;
    min-width:20px; height:20px; padding:0 6px 0 4px; margin-inline-start:6px; border-radius:10px; font-size:12px; font-weight:600; line-height:1;
    letter-spacing:0; vertical-align:middle; flex:none; white-space:nowrap; background:var(--accent-color, #ff9800); color:var(--text-accent-color, #fff); }
  .pebs-claude-zahl ha-icon { --mdc-icon-size:13px; width:13px; height:13px; display:inline-flex; flex:none; margin:0; color:inherit; }
  .pebs-wg { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin:8px 0 2px; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf { all:unset; box-sizing:border-box; display:inline-flex; align-items:center; gap:5px; min-height:30px;
    padding:4px 12px; margin:0; border-radius:16px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.85rem; line-height:1.2;
    white-space:nowrap; color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:0; color:inherit; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:hover { background:rgba(var(--rgb-primary-color, 3, 169, 244), .08); }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf[disabled] { opacity:.55; cursor:progress; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-ok { color:var(--success-color, #43a047); border-color:currentColor; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-fehler { color:var(--error-color, #db4437); border-color:currentColor; white-space:normal; }
  .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-leise { color:var(--secondary-text-color, #727272); }
  .pebs-wg.pebs-wg-kompakt { margin:6px 0 0; gap:4px; }
  .pebs-wg.pebs-wg-kompakt .pebs-wg-knopf.pebs-wg-knopf { min-height:26px; padding:2px 9px; font-size:.78rem; }
  .pebs-wg.pebs-wg-kompakt .pebs-wg-knopf.pebs-wg-knopf ha-icon { --mdc-icon-size:16px; width:16px; height:16px; }
  .pebs-wg .pebs-wg-unten { flex-basis:100%; min-width:0; display:flex; flex-direction:column; gap:6px; }
  .pebs-wg .pebs-wg-unten:empty { display:none; }
  .pebs-wg .pebs-wg-angelegt { display:flex; align-items:center; gap:6px; font-size:.82rem; color:var(--secondary-text-color, #727272); }
  .pebs-wg .pebs-wg-angelegt ha-icon { --mdc-icon-size:16px; width:16px; height:16px; display:inline-flex; flex:none; margin:0; color:var(--success-color, #43a047); }
  .pebs-wg .pebs-wg-angelegt a { color:var(--primary-color, #03a9f4); cursor:pointer; text-decoration:none; }
  .pebs-wg .pebs-wg-klein { font-size:.78rem; line-height:1.35; color:var(--secondary-text-color, #727272); }
  .pebs-wg .pebs-wg-form { display:flex; flex-direction:column; gap:6px; padding:8px; border:1px solid var(--divider-color, #ddd); border-radius:10px; }
  .pebs-wg .pebs-wg-form textarea { box-sizing:border-box; width:100%; min-height:54px; resize:vertical; margin:0; font:inherit; font-size:.9rem;
    padding:6px 8px; border-radius:8px; border:1px solid var(--divider-color, #ddd); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
  .pebs-wg .pebs-wg-form select { box-sizing:border-box; max-width:100%; margin:0; font:inherit; font-size:.85rem; padding:4px 6px; border-radius:8px;
    border:1px solid var(--divider-color, #ddd); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
  .pebs-wg .pebs-wg-zeile { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
  .pebs-wg .pebs-wg-auftrag { border:1px solid var(--divider-color, #ddd); border-radius:10px; padding:6px 10px; font-size:.88rem; line-height:1.4; }
  .pebs-wg .pebs-wg-auftrag.pebs-wg-neu { border-color:var(--success-color, #43a047); }
  .pebs-wg .pebs-wg-q, .pebs-wg .pebs-wg-a { display:flex; align-items:flex-start; gap:8px; }
  .pebs-wg .pebs-wg-q > div, .pebs-wg .pebs-wg-a > div { min-width:0; flex:1; }
  .pebs-wg .pebs-wg-a { margin-top:6px; padding-top:6px; border-top:1px dashed var(--divider-color, #ddd); }
  .pebs-wg .pebs-wg-q > ha-icon, .pebs-wg .pebs-wg-a > ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:1px 0 0; color:var(--secondary-text-color, #727272); }
  .pebs-wg .pebs-wg-a > ha-icon { color:var(--primary-color, #03a9f4); }
  .pebs-wg .pebs-wg-text { white-space:pre-line; overflow-wrap:anywhere; }
  .pebs-wg .pebs-wg-auftrag .pebs-wg-zeile { margin-top:4px; }
  .pebs-wg .pebs-wg-auftrag .pebs-wg-form.pebs-wg-antwort { margin-top:6px; }
  .pebs-wg .pebs-wg-erl { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:6px; padding:4px 8px; border-radius:8px;
    font-size:.85rem; line-height:1.35; background:rgba(67, 160, 71, .1); }
  .pebs-wg .pebs-wg-erl > span { flex:1; min-width:160px; overflow-wrap:anywhere; }
  .pebs-wg .pebs-wg-erl > ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:0; color:var(--success-color, #43a047); }
  .pebs-wg .pebs-wg-erl.pebs-wg-erl-fehler { background:rgba(219, 68, 55, .08); }
  .pebs-wg .pebs-wg-erl.pebs-wg-erl-fehler > ha-icon { color:var(--error-color, #db4437); }
  .pebs-wg .pebs-wg-erl.pebs-wg-erl-zurueck { background:transparent; padding-left:0; color:var(--secondary-text-color, #727272); }
  .pebs-wg .pebs-wg-erl.pebs-wg-erl-zurueck > ha-icon { color:inherit; }
  @media print { .pebs-wg { display:none !important; } }`;
// ------------------------------------------------------------------ Ende „Weitergeben“

class PebsFritzKarte extends HTMLElement {
  // Rückmeldung beim Speichern (Knopf blinkt, dann ✓ oder ✗)
  get _sp() {
    if (!this.__sp) this.__sp = new PebsSpeichern(this.shadowRoot);
    return this.__sp;
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    PebsPosition.anbinden(this.shadowRoot);
    this._mk = new PebsMarkieren(this.shadowRoot);
    PebsKlappen.anbinden(this.shadowRoot); // Doppelpfeil, ganze Zeile, Zeile „Zuklappen“ unten
    PebsLeeren.anbinden(this.shadowRoot); // ✕ zum Leeren in allen Eingabe- und Suchfeldern
    PebsAz.anbinden(this.shadowRoot); // Auswahllisten von A bis Z
    PebsAktualisieren.anbinden(this.shadowRoot); // animierte Aktualisieren-Knöpfe
    this._tab = "anrufe";
    this._d = null;
    this._fehler = null;
    this._art = "alle";
    this._suche = "";
    this._anzahl = 80;
    this._auf = new Set(); // aufgeklappte Anrufe
    this._spieler = null; // {tam, index, wer, zeit, url, fehler}
    this._abFrage = null; // „In der FRITZ!Box löschen?“ (Schlüssel oder "alle")
    this._sperrFrage = null; // „In der FRITZ!Box sperren / Sperre aufheben?“ (Kennung der Stelle)
    this._sperrNr = ""; // Reiter Sperrliste: neue Nummer
    this._sperrName = "";
    this._einstAuf = false; // Einstellungsbereich (Zahnrad) offen
    this._hilfeAuf = false; // Erklärungen (Fragezeichen) offen
    this._bereiche = {}; // gezeichnete Teile der beiden Bereiche
    this._entwurf = null; // Einstellungen in Arbeit
    this._geaendert = false;
    this._neuePerson = "";
    this._erklAuf = new Set();
    this._teile = {};
    this._gebaut = false;
    this.shadowRoot.addEventListener("click", (e) => this._aufKlick(e));
    this.shadowRoot.addEventListener("input", (e) => this._aufEingabe(e));
    this.shadowRoot.addEventListener("change", (e) => this._aufEingabe(e));
    this.shadowRoot.addEventListener("toggle", (e) => {
      const d = e.target;
      if (d && d.dataset && d.dataset.erkl) { if (d.open) this._erklAuf.add(d.dataset.erkl); else this._erklAuf.delete(d.dataset.erkl); }
    }, true);
  }

  static getStubConfig() { return {}; }

  setConfig(config) {
    this._config = config || {};
    if (this._config.tab && TABS.some((t) => t[0] === this._config.tab)) this._tab = this._config.tab;
    if (this._config.tab === "rueckrufe") this._tab = "anrufe"; // Rückrufe stehen jetzt im peBs Assistent
    if (this._config.tab === "einstellungen") this._einstAuf = true; // ab 1.12.0 kein Reiter mehr: Bereich hinter dem Zahnrad
  }

  getCardSize() { return 10; }

  getGridOptions() { return { columns: "full", min_columns: 6 }; }

  // Reiter für die Fragen an Claude (Baustein „Weitergeben“ schickt ihn mit)
  pebsReiter() { return this._tab; }

  // peBs Menü-Zahlen (ab 2.14.0) hängt seine Schalter „Im Menü mitzählen“ hier ein, solange die Einstellungen offen sind
  pebsEinstellungenPlatz() { return this._einstAuf ? this.shadowRoot.getElementById("einst-mz") : null; }

  set hass(hass) {
    const erst = !this._hass;
    this._hass = hass;
    if (PebsWeitergeben.claudeNeu(this, hass) && !erst && this._d) this._render();
    if (!this._uhr || this._uhr.zone !== hass.config?.time_zone) this._uhr = new Uhr(hass.config?.time_zone);
    const dunkel = !!hass.themes?.darkMode;
    if (dunkel !== this._dunkel) { this._dunkel = dunkel; this._gebaut = false; if (this._d) this._render(); }
    if (erst) { this._laden(); this._abonnieren(); }
  }

  connectedCallback() {
    if (this._hass && !this._abo) this._abonnieren();
    if (!this._ticker) this._ticker = setInterval(() => this._render(), 30000);
  }

  disconnectedCallback() {
    if (this._abo) { Promise.resolve(this._abo).then((ab) => ab && ab()).catch(() => {}); this._abo = null; }
    if (this._ticker) { clearInterval(this._ticker); this._ticker = null; }
  }

  async _laden() {
    if (!this._hass) return;
    try {
      this._d = await this._hass.callWS({ type: `${DOMAIN}/daten` });
      this._fehler = null;
      if (!this._geaendert) this._entwurf = null;
    } catch (err) {
      this._fehler = (err && err.message) || String(err);
    }
    this._render();
  }

  _abonnieren() {
    if (!this._hass?.connection || this._abo) return;
    this._abo = this._hass.connection.subscribeMessage(() => {
      clearTimeout(this._neuTimer);
      this._neuTimer = setTimeout(() => this._laden(), 400);
    }, { type: `${DOMAIN}/abonnieren` }).catch(() => { this._abo = null; });
  }

  async _dienst(service, daten = {}) {
    const r = await this._hass.callWS({ type: "call_service", domain: DOMAIN, service, service_data: daten, return_response: true });
    return r?.response;
  }

  // ------------------------------------------------------------ Zeichnen

  _render() {
    if (!this._hass) return;
    if (this._mk.halten(() => this._render())) return;
    const wurzel = this.shadowRoot;
    if (!this._gebaut) {
      wurzel.innerHTML = `<style>${this._css()}</style><div id="leiste"></div>
        <div id="hilfe" class="pl pl-hilfe" hidden><button type="button" class="pl-zu" data-aktion="hilfe-zu" title="Erklärungen schließen"><ha-icon icon="mdi:help-circle-outline"></ha-icon><span>Erklärungen</span><i class="pl-version">Version ${VERSION}</i><b>▴</b></button><div id="hilfe-inhalt" class="pl-inhalt"></div><button type="button" class="pl-zu unten" data-aktion="hilfe-zu" data-unten="1" title="Erklärungen schließen"><b>▴</b>Erklärungen schließen</button></div>
        <div id="einst" class="pl pl-einst" hidden><button type="button" class="pl-zu" data-aktion="einst-zu" title="Einstellungen schließen"><ha-icon icon="mdi:cog-outline"></ha-icon><span>Einstellungen</span><i class="pl-version">Version ${VERSION}</i><b>▴</b></button><div id="einst-inhalt" class="pl-inhalt"></div><div id="einst-mz" class="pl-inhalt pl-mz"></div><button type="button" class="pl-zu unten" data-aktion="einst-zu" data-unten="1" title="Einstellungen schließen"><b>▴</b>Einstellungen schließen</button></div>
        <ha-card><div id="kopf"></div><div id="klingelt"></div><nav id="tabs" class="tabs"></nav><div id="inhalt" class="inhalt"></div></ha-card>`;
      this._teile = {};
      this._bereiche = {};
      this._gebaut = true;
    }
    this._setzen(wurzel.getElementById("kopf"), "kopf", this._kopf());
    this._setzen(wurzel.getElementById("klingelt"), "klingelt", this._klingeltHtml());
    this._setzen(wurzel.getElementById("tabs"), "tabs", this._tabsHtml());
    const inhalt = wurzel.getElementById("inhalt");
    // ab 1.12.0: Erklärungen stehen nicht mehr unten im Reiter, sondern hinter dem Fragezeichen
    const teile = this._fehler && !this._d ? [["fehler", this._fehlerHtml()]] : !this._d ? [["laden", `<div class="leer"><ha-icon icon="mdi:progress-clock"></ha-icon><div>Lade Anrufe …</div></div>`]] : this._inhalt().filter(([id]) => id !== "erkl");
    this._setzen(wurzel.getElementById("leiste"), "leiste", this._leisteHtml());
    this._bereichZeichnen("hilfe", this._hilfeAuf, () => this._hilfeTeile());
    this._bereichZeichnen("einst", this._einstAuf, () => this._tabEinstellungen().filter(([id]) => id !== "erkl"));
    const kennung = `${this._tab}|${teile.map((t) => t[0]).join(",")}`;
    if (this._teile.__kennung !== kennung) {
      inhalt.innerHTML = teile.map(([id]) => `<div data-teil="${id}"></div>`).join("");
      this._teile = { __kennung: kennung, kopf: this._teile.kopf, klingelt: this._teile.klingelt, tabs: this._teile.tabs, leiste: this._teile.leiste };
    }
    for (const [id, html] of teile) this._setzen(inhalt.querySelector(`[data-teil="${id}"]`), `t:${id}`, html);
    this._spielerBinden();
  }

  /* Bereich nur neu setzen, wenn sich sein HTML geändert hat und niemand gerade darin tippt */
  _setzen(el, schluessel, html) {
    if (!el || this._teile[schluessel] === html) return;
    const aktiv = this.shadowRoot.activeElement;
    if (aktiv && el.contains(aktiv) && /^(INPUT|TEXTAREA|SELECT)$/.test(aktiv.tagName)) return;
    el.innerHTML = html;
    this._teile[schluessel] = html;
  }

  /* Zeile über der Karte: nur die beiden Zeichen öffnen, nicht die Zeile */
  _leisteHtml() {
    return `<div class="pl-leiste"><button type="button" class="pl-knopf hilfe${this._hilfeAuf ? " an" : ""}" data-aktion="hilfe" aria-expanded="${this._hilfeAuf}" aria-label="Erklärungen" title="Erklärungen zu diesem Reiter"><ha-icon icon="mdi:help-circle-outline"></ha-icon></button><button type="button" class="pl-knopf einst${this._einstAuf ? " an" : ""}" data-aktion="einst" aria-expanded="${this._einstAuf}" aria-label="Einstellungen" title="Einstellungen${this._geaendert ? " – nicht gespeicherte Änderungen" : ""}"><ha-icon icon="mdi:cog-outline"></ha-icon>${this._geaendert ? `<span class="pl-punkt">•</span>` : ""}</button></div>`;
  }

  /* Bereich „hilfe“ oder „einst“ direkt unter der Zeile: zeigen oder verstecken, Teile nur bei Änderung neu setzen */
  _bereichZeichnen(name, auf, teileHolen) {
    const box = this.shadowRoot.getElementById(name);
    if (!box) return;
    box.hidden = !auf;
    if (!auf || !this._d) return;
    const ziel = this.shadowRoot.getElementById(`${name}-inhalt`), teile = teileHolen(), kennung = teile.map((t) => t[0]).join(",");
    let b = this._bereiche[name];
    if (!b || b.kennung !== kennung) {
      ziel.innerHTML = teile.map(([id]) => `<div data-bteil="${id}"></div>`).join("");
      b = this._bereiche[name] = { kennung, html: {} };
    }
    const aktiv = this.shadowRoot.activeElement;
    for (const [id, html] of teile) {
      const el = ziel.querySelector(`[data-bteil="${id}"]`);
      if (!el || b.html[id] === html) continue;
      if (aktiv && el.contains(aktiv) && /^(INPUT|TEXTAREA|SELECT)$/.test(aktiv.tagName)) continue;
      el.innerHTML = html;
      b.html[id] = html;
    }
  }

  /* Alles, was Erklärung ist: zu den Einstellungen (solange sie offen sind), zum offenen Reiter, zur Bedienung */
  _hilfeTeile() {
    const name = (TABS.find((t) => t[0] === this._tab) || TABS[0])[1];
    const reiter = (this._inhalt().find(([id]) => id === "erkl") || [])[1] || "";
    const kopf = (text) => `<div class="pl-titel">${text}</div>`;
    const aus = [];
    if (this._einstAuf) aus.push(["einst", kopf("Zu den Einstellungen") + this._erklEinstellungen()]);
    aus.push(["reiter", kopf(`Zum Reiter „${esc(name)}“`) + reiter]);
    aus.push(["allgemein", kopf("Allgemein") + this._erklBedienung()]);
    return aus;
  }

  _bereichSchalten(name, auf, vonUnten) {
    if (name === "hilfe") this._hilfeAuf = auf; else this._einstAuf = auf;
    this._render();
    // unten geschlossen: die Zeile mit den Zeichen wieder ins Bild holen (nur so weit wie nötig)
    if (!auf && vonUnten) { const z = this.shadowRoot.getElementById("leiste"); if (z && PebsPosition.zeigen) PebsPosition.zeigen(z); }
  }

  _teilNeu(id, html) {
    const el = this.shadowRoot.querySelector(`#inhalt [data-teil="${id}"]`);
    if (el && this._teile[`t:${id}`] !== html) { el.innerHTML = html; this._teile[`t:${id}`] = html; }
  }

  _fehlerHtml() {
    return `<div class="hinweis-box fehler"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><div><b>peBs FRITZ!Box-Infos antwortet nicht.</b><br>${esc(this._fehler)}<br><small>Ist die Integration eingerichtet (Einstellungen → Geräte & Dienste)?</small></div></div>`;
  }

  _kopf() {
    const d = this._d || {};
    const titel = this._config?.titel || "peBs FRITZ!Box-Infos";
    const s = d.status || {};
    const f = s.fritz || {};
    const z = d.zaehler || {};
    const teile = [];
    if (d.offen && !z.offen) teile.push("Kein Rückruf offen");
    if (z.heute !== undefined) teile.push(`${z.heute} ${z.heute === 1 ? "Anruf" : "Anrufe"} heute`);
    if (d.ab?.neu) teile.push(`<b>${d.ab.neu} ${d.ab.neu === 1 ? "neue Nachricht" : "neue Nachrichten"}</b> auf dem AB`);
    if (s.letzter_abruf) teile.push(pebsStand(s.letzter_abruf));
    const chips = [];
    if (z.offen) chips.push(`<button type="button" class="knopf klein rueckruf-knopf" data-aktion="assistent" title="Rückrufe im peBs Assistent unter „Zu entscheiden“ – erledigen, übernehmen, später"><ha-icon icon="mdi:phone-missed"></ha-icon><span>${z.offen} ${z.offen === 1 ? "Rückruf" : "Rückrufe"} offen</span><ha-icon icon="mdi:arrow-right"></ha-icon></button>`);
    if (d.status) {
      chips.push(f.fehler ? `<span class="status fehler" title="${esc(f.fehler)}"><ha-icon icon="mdi:router-wireless-off"></ha-icon>FRITZ!Box: Fehler</span>`
        : `<span class="status gut" title="${esc([f.modell, f.host].filter(Boolean).join(" · "))}"><ha-icon icon="mdi:router-wireless"></ha-icon>${esc(f.modell || "FRITZ!Box")}</span>`);
      const m = s.monitor || {};
      if (m.an) chips.push(m.verbunden ? `<span class="status gut" title="Meldung Sekunden nach dem Auflegen"><ha-icon icon="mdi:access-point"></ha-icon>Anrufmonitor</span>`
        : `<span class="status warnung" title="${esc(m.fehler || "Noch nicht verbunden")}"><ha-icon icon="mdi:access-point-off"></ha-icon>Anrufmonitor aus</span>`);
      if (s.ruhe_bis) chips.push(`<span class="status info" title="Meldungen kommen danach"><ha-icon icon="mdi:weather-night"></ha-icon>Ruhezeit bis ${esc(this._uhr.uhrzeit(s.ruhe_bis))}</span>`);
    }
    return `<div class="kopf"><div class="kopf-links"><div class="titel"><ha-icon icon="mdi:phone-classic"></ha-icon><span>${esc(titel)}</span></div>
      <div class="unter">${teile.join(" · ")}</div>
      <div class="knoepfe">${chips.join("")}<button type="button" class="knopf flach klein" data-pebs-ak data-aktion="aktualisieren" title="Anrufliste, Telefonbücher und eigene Nummern jetzt von der FRITZ!Box holen"><ha-icon class="pebs-ak-ikon" icon="mdi:refresh"></ha-icon><span>Aktualisieren</span></button></div></div></div>`;
  }

  _klingeltHtml() {
    const k = this._d?.klingelt;
    if (!k) return "";
    const wer = k.name ? `${k.name} (${k.nummer || "?"})` : (k.nummer || "Nummer unterdrückt");
    return `<div class="klingelt"><span class="punkt"></span><ha-icon icon="mdi:phone-ring"></ha-icon><span><b>Es klingelt:</b> ${esc(wer)}${k.eigene ? ` · auf ${esc(k.eigene)}` : ""}</span></div>`;
  }

  _tabsHtml() {
    const z = this._d?.zaehler || {};
    const neu = this._d?.ab?.neu || 0;
    const cz = PebsWeitergeben.claudeJeReiter(this, HERKUNFT, TABS.map((t) => t[0])); // Fragen an Claude je Reiter (ältere ohne Reiter beim ersten)
    return TABS.map(([id, text, icon]) => `<button type="button" class="tab${this._tab === id ? " an" : ""}" data-aktion="tab" data-tab="${id}"><ha-icon icon="${icon}"></ha-icon>${text}${id === "ab" && neu ? ` <span class="zahl warn" title="neue Nachrichten">${neu}</span>` : ""}${PebsWeitergeben.claudeZahl(this, cz[id])}</button>`).join("");
  }

  _inhalt() {
    switch (this._tab) {
      case "ab": return this._tabAb();
      case "sperrliste": return this._tabSperrliste();
      default: return this._tabAnrufe();
    }
  }

  _erkl(id, titel, html) {
    return `<details class="erkl" data-erkl="${id}"${this._erklAuf.has(id) ? " open" : ""}><summary><ha-icon icon="mdi:information-outline"></ha-icon><span>${titel}</span></summary><div class="erkl-text">${html}</div></details>`;
  }

  _leer(icon, text) { return `<div class="leer klein"><ha-icon icon="${icon}"></ha-icon><div>${text}</div></div>`; }

  _personen() { return ((this._d?.einstellungen || {}).personen || []).filter((p) => p.aktiv !== false); }

  _name(pid) { return (this._d?.einstellungen?.personen || []).find((p) => p.id === pid)?.name || pid; }

  _personChips(ids, klasse = "") {
    return (ids || []).map((pid) => `<span class="chip person ${klasse}"><ha-icon icon="mdi:account"></ha-icon>${esc(this._name(pid))}</span>`).join("");
  }

  _hinweise() {
    const d = this._d;
    const s = d.status || {};
    const aus = [];
    if (s.fritz?.fehler) aus.push(`<div class="hinweis-box fehler"><ha-icon icon="mdi:router-wireless-off"></ha-icon><div><b>Die FRITZ!Box antwortet nicht.</b><div>${esc(s.fritz.fehler)}</div><small>Letzter Versuch ${esc(this._uhr.vor(s.fritz.fehler_zeit))}${s.fritz.ok ? ` · zuletzt ok ${esc(this._uhr.vor(s.fritz.ok))}` : ""}</small></div></div>`);
    if (!this._personen().length) aus.push(`<div class="hinweis-box"><ha-icon icon="mdi:account-question-outline"></ha-icon><div><b>Noch niemand bekommt Meldungen.</b><div>Unter <button type="button" class="link" data-aktion="tab" data-tab="einstellungen">Einstellungen</button> festlegen, wer Meldungen bekommt und wie (App, WhatsApp, E-Mail).</div></div></div>`);
    if (s.ruhe_bis) aus.push(`<div class="hinweis"><ha-icon icon="mdi:weather-night"></ha-icon><span>Ruhezeit bis ${esc(this._uhr.uhrzeit(s.ruhe_bis))} Uhr – neue Meldungen kommen danach.</span></div>`);
    return aus.join("");
  }

  _erklAblauf() {
    return this._erkl("rr-ablauf", "Was passiert bei einem verpassten Anruf?", `<ul>
      <li>Nach dem Auflegen holt die Integration die Anrufliste der FRITZ!Box – mit eingeschaltetem Anrufmonitor nach wenigen Sekunden, sonst beim nächsten Abruf (Einstellungen → Verbindung).</li>
      <li>Ein verpasster Anruf oder einer beim Anrufbeantworter wird ein <b>Rückruf</b> für die passende Person (siehe „Wer bekommt die Meldung?“) – per Home-Assistant-App, WhatsApp und E-Mail, je nachdem, was bei der Person eingeschaltet ist.</li>
      <li>Die offenen Rückrufe stehen im <b>Persönlichen Assistenten</b> unter „Zu tun“ › „Zu entscheiden“: Erledigt, Übernimmt …, In 2 Std. erinnern, kein Rückruf nötig, nie mehr melden – bei einer Nachricht auf dem AB auch „Nachricht anhören“. Der Knopf „… Rückrufe offen“ oben springt dorthin, ebenso ein Tipp auf die Handy-Meldung.</li>
      <li>Ruft dieselbe Nummer innerhalb von 30 Minuten noch einmal an, wird nur die App-Meldung still ersetzt („2 verpasste Anrufe“) – kein zweites WhatsApp und keine zweite E-Mail.</li>
      <li>In der <b>Ruhezeit</b> kommt nichts – die Meldung folgt am Ende der Ruhezeit mit allen Anrufen. Ist der Rückruf nach der eingestellten Zeit noch offen, kommt eine <b>Erinnerung</b> aufs Handy.</li>
      <li><b>Von selbst erledigt</b>: Wird über die FRITZ!Box zurückgerufen und jemand geht ran, oder ruft die Nummer wieder an und jemand nimmt ab, ist der Rückruf erledigt und die Meldungen verschwinden. Wer vom Handy zurückruft, hakt selbst ab – in der App-Meldung, im Persönlichen Assistenten oder in der To-do-Liste „Rückrufe“.</li></ul>`)
      + this._erkl("rr-zuordnung", "Wer bekommt die Meldung?", `<p>Der Reihe nach – das Erste, das passt, gilt:</p><ol>
      <li><b>Festgelegt</b>: „immer an …“ bzw. „nie melden“ für diese Nummer (Anruf antippen).</li>
      <li><b>Angerufene Nummer</b>: gehört die eigene Rufnummer, auf der angerufen wurde, nur einer Person (Einstellungen → Zuordnung).</li>
      <li><b>Name</b>: enthält der Name im Telefonbuch ein Stichwort einer Person (z. B. „Arbeit Anna“, „Annas Eltern“).</li>
      <li><b>Frühere Gespräche</b>: wer mit dieser Nummer schon auf seinem Telefon (Mobilteil) gesprochen hat – dafür die Telefone den Personen zuordnen.</li>
      <li><b>Telefonbuch</b>: steht der Anrufer nur in einem Telefonbuch der FRITZ!Box, das einer Person zugeordnet ist. Steht er auch in einem gemeinsamen (ohne Person), zählt das nicht.</li>
      <li>Sonst ist es <b>nicht ableitbar</b> – dann bekommen es alle mit Haken bei „bekommt Unklares“, also meist beide.</li></ol>
      <p>Bei „an beide“ hat die App-Meldung den Knopf <b>Mache ich</b>: wer ihn tippt, übernimmt – beim anderen verschwindet die Meldung.</p>`)
      + this._erkl("rr-knoepfe", "Knöpfe in der Handy-Meldung", `<ul>
      <li><b>Zurückrufen</b> öffnet die Telefon-App mit der Nummer. <b>Erledigt</b> hakt ab, <b>Mache ich</b> übernimmt (bei „an beide“), <b>In 2 Std.</b> nimmt die Meldung weg und erinnert später.</li>
      <li>Ein Tipp auf die Meldung öffnet die Rückrufe im Persönlichen Assistenten.</li>
      <li>Nach sieben Tagen ohne Rückruf fällt ein Rückruf von selbst aus der Liste (einstellbar).</li></ul>`);
  }

  /* In den peBs Assistent springen: „Zu entscheiden“, nur die Rückrufe */
  async _zumAssistenten() {
    const ok = await window.pebsAssistent?.oeffnen?.(this._hass, { ansicht: "entscheiden", ziel: DOMAIN, gruppe: "rueckrufe", titel: "Rückrufe (FRITZ!Box)", zurueck: location.pathname + location.search, zurueckText: "Zurück zur FRITZ!Box", herkunft: HERKUNFT });
    if (ok) return true;
    const link = this._d?.einstellungen?.link;
    if (link && link.startsWith("/")) {
      history.pushState(null, "", link);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      return true;
    }
    return false;
  }

  // ------------------------------------------------------------ Nachricht abspielen

  _spielerHtml() {
    const s = this._spieler;
    if (!s) return "";
    const wer = s.wer || "Nachricht";
    let mitte;
    if (s.fehler) mitte = `<div class="rot klein">${esc(s.fehler)}</div>`;
    else if (!s.url) mitte = `<div class="klein"><ha-icon icon="mdi:progress-clock"></ha-icon> Aufnahme wird von der FRITZ!Box geholt …</div>`;
    else mitte = `<audio controls autoplay preload="auto" data-spieler="${esc(`${s.tam}-${s.index}`)}" src="${esc(s.url)}"></audio>`;
    const frage = this._abFrage === `${s.tam}-${s.index}`;
    return `<div class="spieler"><div class="sp-kopf"><ha-icon icon="mdi:voicemail"></ha-icon><div class="sp-text"><b>${esc(wer)}</b><small>${esc(s.zeit ? `${this._uhr.wann(s.zeit)} Uhr` : "")}</small></div>
      <button type="button" class="knopf klein flach" data-aktion="spieler-zu" title="Schließen"><ha-icon icon="mdi:close"></ha-icon></button></div>
      ${mitte}
      <div class="knoepfe">${frage ? this._abFrageHtml(s.tam, s.index) : `<button type="button" class="knopf klein flach" data-aktion="ab-frage" data-key="${esc(`${s.tam}-${s.index}`)}"><ha-icon icon="mdi:delete-outline"></ha-icon><span>In der FRITZ!Box löschen</span></button>`}</div></div>`;
  }

  _abFrageHtml(tam, index) {
    return `<div class="frage"><b>Nachricht in der FRITZ!Box löschen?</b> <small>Sie ist danach auch dort weg.</small><div class="knoepfe"><button type="button" class="knopf klein rot-voll" data-aktion="ab-loeschen" data-tam="${esc(tam)}" data-index="${esc(index)}"><ha-icon icon="mdi:delete-outline"></ha-icon><span>Löschen</span></button><button type="button" class="knopf klein flach" data-aktion="ab-frage-nein">Abbrechen</button></div></div>`;
  }

  async _abspielen(tam, index, wer, zeit) {
    this._spieler = { tam: Number(tam), index: Number(index), wer, zeit, url: "", fehler: "" };
    this._abFrage = null;
    this._render();
    try {
      const r = await this._hass.callWS({ type: "auth/sign_path", path: `/api/pebs_fritzbox/ab/${Number(tam)}/${Number(index)}`, expires: 3600 });
      if (this._spieler && this._spieler.tam === Number(tam) && this._spieler.index === Number(index)) this._spieler.url = r.path;
    } catch (err) {
      if (this._spieler) this._spieler.fehler = `Abspielen nicht möglich: ${err?.message || err}`;
    }
    this._render();
  }

  /* Fehler beim Laden der Aufnahme anzeigen (ein <audio> meldet ihn nur als Ereignis) */
  _spielerBinden() {
    const a = this.shadowRoot.querySelector("audio[data-spieler]");
    if (!a || a._pebsGebunden) return;
    a._pebsGebunden = true;
    a.addEventListener("error", () => {
      if (!this._spieler) return;
      this._spieler.fehler = "Die Aufnahme ließ sich nicht laden – vielleicht in der FRITZ!Box schon gelöscht. Unten „Aktualisieren“.";
      this._render();
    });
    a.addEventListener("play", () => { setTimeout(() => this._laden(), 1500); }, { once: true }); // „neu“ ist dann weg
  }

  // ------------------------------------------------------------ Reiter Anrufliste

  _anrufListe() {
    const q = norm(this._suche.trim());
    const qz = ziffern(this._suche);
    const alle = (this._d?.anrufe || []).filter((a) => this._art === "alle" || a.art === this._art)
      .filter((a) => !q || norm(`${a.name} ${a.anzeige} ${a.geraet}`).includes(q) || (qz.length >= 3 && String(a.norm || "").includes(qz)));
    if (!alle.length) return this._leer("mdi:phone-off", q || this._art !== "alle" ? "Nichts gefunden." : "Noch keine Anrufe gelesen.");
    let tag = "";
    const zeilen = [];
    for (const a of alle.slice(0, this._anzahl)) {
      const t = this._uhr.tagText(a.zeit);
      if (t !== tag) { tag = t; zeilen.push(`<div class="tag-kopf">${esc(t.charAt(0).toUpperCase() + t.slice(1))}</div>`); }
      zeilen.push(this._anrufHtml(a));
    }
    const mehr = alle.length > this._anzahl ? `<div class="knoepfe"><button type="button" class="knopf flach klein" data-aktion="anrufe-mehr" data-pebs-weiter>Mehr anzeigen (${alle.length - this._anzahl} weitere)</button></div>` : "";
    return `<div class="anrufe">${zeilen.join("")}</div>${mehr}`;
  }

  _tabAnrufe() {
    const arten = [["alle", "Alle"], ["verpasst", "Verpasst"], ["ab", "AB"], ["angenommen", "Angenommen"], ["ausgehend", "Ausgehend"], ["abgewiesen", "Abgewiesen"]];
    const filter = `<div class="pchips">${arten.map(([id, t]) => `<button type="button" class="pchip${this._art === id ? " an" : ""}" data-aktion="art" data-wert="${id}">${t}</button>`).join("")}</div>
      <label class="suchzeile"><ha-icon icon="mdi:magnify"></ha-icon><input type="search" data-feld="suche" value="${esc(this._suche)}" placeholder="Name oder Nummer suchen" autocomplete="off"></label>`;
    return [["hinweise", this._hinweise()], ["spieler", this._spielerHtml()], ["filter", filter], ["liste", this._anrufListe()], ["erkl", this._erklAnrufe() + this._erklAblauf()]];
  }

  _anrufHtml(a) {
    // Anruf beim Anrufbeantworter ohne Aufnahme: Der Anrufer hat bei der Ansage aufgelegt (ab 1.10.1 eigens gezeigt)
    const ohneNachricht = a.art === "ab" && !a.nachricht && !a.ab_nachricht;
    const [artText, icon, farbe] = ohneNachricht ? ["Anrufbeantworter – keine Nachricht hinterlassen", "mdi:voicemail-off", "grau"]
      : ART[a.art] || ["Anruf", "mdi:phone", "grau"];
    const auf = this._auf.has(a.schluessel);
    const wer = a.name || a.anzeige || "Nummer unterdrückt";
    const zu = a.zuordnung;
    const offen = (this._d?.offen || []).some((r) => r.id === a.rueckruf);
    const rechts = [a.dauer_min > 0 ? `${a.dauer_min} Min.` : "", this._uhr.uhrzeit(a.zeit)].filter(Boolean).join(" · ");
    const details = [];
    if (a.eigene_anzeige) details.push(`${a.art === "ausgehend" ? "von" : "auf"} ${a.eigene_anzeige}`);
    if (a.geraet) details.push(a.geraet);
    if (a.nummer_art && a.anzeige) details.push(a.nummer_art);
    if ((a.telefonbuch || []).length) details.push(`im Telefonbuch „${a.telefonbuch.join("“, „")}“`);
    let unten = "";
    if (auf) {
      const personen = this._personen();
      const regel = a.anzeige ? (this._d?.regeln || []).find((r) => r.nummer === a.norm) : null;
      const regeln = a.anzeige && a.art !== "ausgehend" ? `<div class="mehr-zeile"><span class="mehr-titel">Diese Nummer</span>${personen.map((p) => `<button type="button" class="knopf klein ${regel && !regel.ignorieren && regel.personen?.length === 1 && regel.personen[0] === p.id ? "" : "flach"}" data-aktion="regel" data-nummer="${esc(a.norm)}" data-name="${esc(a.name || "")}" data-person="${esc(p.id)}"><ha-icon icon="mdi:pin-outline"></ha-icon><span>immer an ${esc(p.name)}</span></button>`).join("")}
        <button type="button" class="knopf klein ${regel?.ignorieren ? "" : "flach"}" data-aktion="regel" data-nummer="${esc(a.norm)}" data-name="${esc(a.name || "")}" data-ignorieren="1"><ha-icon icon="mdi:phone-cancel"></ha-icon><span>nie melden</span></button>
        ${regel ? `<button type="button" class="knopf klein flach" data-aktion="regel" data-nummer="${esc(a.norm)}" data-loeschen="1"><ha-icon icon="mdi:pin-off-outline"></ha-icon><span>Regel löschen</span></button>` : ""}</div>${this._sperrZeile(a)}` : "";
      unten = `<div class="mehr">${zu ? `<div class="klein">${zu.ignorieren ? "Wird nicht gemeldet" : `Meldung an ${esc(namen(zu.namen))}`} – ${esc(zu.grund)}</div>` : ""}${regeln}
        <div class="knoepfe">${a.ab_nachricht ? `<button type="button" class="knopf klein" data-aktion="ab-spielen" data-tam="${esc(a.ab_nachricht.tam)}" data-index="${esc(a.ab_nachricht.index)}" data-wer="${esc(wer)}" data-zeit="${esc(a.zeit)}"><ha-icon icon="mdi:play"></ha-icon><span>Nachricht anhören</span></button>` : ""}${a.tel ? `<a class="knopf klein ${a.ab_nachricht ? "flach" : ""}" href="${esc(a.tel)}"><ha-icon icon="mdi:phone"></ha-icon><span>Anrufen</span></a><button type="button" class="knopf klein flach" data-aktion="waehlen" data-nummer="${esc(a.norm)}"><ha-icon icon="mdi:phone-dial-outline"></ha-icon><span>Über die FRITZ!Box wählen</span></button>` : ""}${offen ? `<button type="button" class="knopf klein flach" data-aktion="assistent"><ha-icon icon="mdi:arrow-right"></ha-icon><span>Rückruf im Assistenten</span></button>` : ""}</div>
        ${PebsWeitergeben.knoepfe(this, { id: `fritz-anruf-${a.schluessel}`, titel: `${artText}: ${wer}`, text: PebsWeitergeben.text(`${this._uhr.wann(a.zeit)} Uhr`, a.anzeige && a.name ? a.anzeige : "", details.join(", "), a.dauer_min > 0 ? `${a.dauer_min} Min.` : ""), quelle: HERKUNFT, aufgabe: `Zurückrufen: ${wer}`, erledigen: offen ? { domain: DOMAIN, ziel: `rueckruf:${a.rueckruf}`, was: `Rückruf an ${wer}` } : null }, { kompakt: true })}</div>`;
    }
    return `<div class="anruf f-${farbe}${auf ? " auf" : ""}">
      <button type="button" class="anruf-zeile" data-aktion="anruf-auf" data-key="${esc(a.schluessel)}">
        <ha-icon class="a-icon" icon="${icon}" title="${esc(artText)}"></ha-icon>
        <span class="a-text"><span class="a-wer">${esc(wer)}${a.name && a.anzeige ? ` <span class="nummer">${esc(a.anzeige)}</span>` : ""}</span>
        <span class="a-unter">${esc([artText, ...details].join(" · "))}</span>
        ${a.gesperrt ? `<span class="a-fuer"><span class="chip"><ha-icon icon="mdi:phone-lock"></ha-icon>in der FRITZ!Box gesperrt</span></span>` : ""}
        ${zu && !zu.ignorieren && ["verpasst", "ab", "abgewiesen"].includes(a.art) ? `<span class="a-fuer">→ ${esc(namen(zu.namen))}${offen ? ` <span class="chip warnung">Rückruf offen</span>` : a.rueckruf ? ` <span class="chip gut">erledigt</span>` : ""}${a.ab_nachricht ? ` <span class="chip${a.ab_nachricht.neu ? " warnung" : ""}"><ha-icon icon="mdi:voicemail"></ha-icon>${a.ab_nachricht.neu ? "neue Nachricht" : "Nachricht"}</span>` : ohneNachricht ? ` <span class="chip"><ha-icon icon="mdi:voicemail-off"></ha-icon>keine Nachricht</span>` : a.art === "ab" ? ` <span class="chip" title="Die Nachricht liegt nicht mehr in der FRITZ!Box."><ha-icon icon="mdi:voicemail-off"></ha-icon>Nachricht gelöscht</span>` : ""}</span>` : ""}
        ${zu?.ignorieren ? `<span class="a-fuer"><span class="chip">wird nicht gemeldet</span></span>` : ""}</span>
        <span class="a-zeit">${esc(rechts)}</span>
      </button>${unten}</div>`;
  }

  _erklAnrufe() {
    return this._erkl("an-liste", "Was steht in der Anrufliste?", `<ul>
      <li><b>Anrufbeantworter – mit oder ohne Nachricht (neu in 1.10.1):</b> Geht der Anrufbeantworter ran, steht der Anruf hier als „Anrufbeantworter“. Eine Nachricht gibt es nur, wenn der Anrufer nach der Ansage gesprochen hat – dann steht „neue Nachricht“ bzw. „Nachricht“ am Anruf, mit „Nachricht anhören“. Legt er schon bei der Ansage auf, steht „keine Nachricht hinterlassen“ (graues Zeichen) und der Reiter „Anrufbeantworter“ bleibt leer. Die FRITZ!Box schreibt auch dann „1 Min.“ – das ist nur die Ansage. „Nachricht gelöscht“ heißt: Es gab eine, sie liegt aber nicht mehr in der FRITZ!Box.</li>
      <li><b>Fragen an Claude als orange Zahl (neu in 1.8):</b> Hast du über „Claude fragen“ etwas gefragt, steht eine orange Zahl mit Sprechblase am Reiter, an dem du gefragt hast, an der Nachricht auf dem Anrufbeantworter und am Knopf „Claude fragen“ – genauso links im Menü und oben am Tab. Sie zählt vom Absenden, bis du die Antwort gesehen hast. Grau ist sie, wenn „Fragen an Claude“ im Balken über der Karte nicht mitzählt.</li>
      <li><b>Zuletzt aktualisiert (neu in 1.6):</b> Beim ⟳ steht immer mit Datum und Uhrzeit, wann die Daten zuletzt geholt wurden. Drückst du darauf, dreht es sich, bis es fertig ist – danach steht dort die neue Zeit.</li>
      <li>Alle Anrufe der letzten 14 Tage aus der FRITZ!Box: verpasst (rot), beim Anrufbeantworter (orange), angenommen (grün), ausgehend (blau), abgewiesen (grau). Interne Gespräche zwischen den Telefonen fehlen.</li>
      <li>Bei eingehenden Anrufen steht, wer die Meldung bekommt bzw. bekommen würde – angetippt auch, warum.</li>
      <li>Angetippt lässt sich für die Nummer festlegen: <b>immer an …</b> (geht allem anderen vor), <b>nie melden</b> (z. B. Werbung; es klingelt trotzdem), <b>In der FRITZ!Box sperren</b> (neu in 1.9: es klingelt nicht mehr) oder die Regel wieder löschen. Ist die Nummer schon gesperrt, klappt „Sperrliste zeigen“ die Liste gleich am Anruf auf, mit „Aufheben“ (neu in 1.16). Festgelegte Nummern stehen auch in den Einstellungen.</li>
      <li>Die Suche findet Namen, Nummern (auch Teile) und Telefone.</li>
      <li><b>Aufgaben und Fragen schließen sich mit (peBs-Verbund, neu in 1.5):</b> Hast du an einem Anruf „Als Aufgabe“ („Zurückrufen: …“) oder „Claude fragen“ genutzt, hakt peBs Familienaufgaben die Aufgabe ab und die Claude-Frage wird abgelegt, sobald der Rückruf erledigt ist – auch wenn er sich von selbst erledigt (zurückgerufen oder wieder angerufen und rangegangen) oder „Kein Rückruf nötig“ war. Wird er wieder offen, geht auch die Aufgabe wieder auf. Im peBs Assistenten steht unter dem Rückruf zugeklappt „Dazu in anderen Integrationen“ mit Aufgabe und Frage.</li></ul>`);
  }

  // ------------------------------------------------------------ Sperrliste der FRITZ!Box (ab 1.9.0)

  /* Beim aufgeklappten Anruf: sperren (mit Rückfrage) oder Hinweis, dass die Nummer gesperrt ist */
  _sperrZeile(a) {
    if (a.gesperrt) return `<div class="mehr-zeile"><span class="mehr-titel">FRITZ!Box</span><span class="klein">Diese Nummer ist gesperrt.</span><button type="button" class="knopf klein flach" data-aktion="sperr-auf" data-key="${esc(a.schluessel)}"${PebsKlappen.kopfKlein(this._sperrAuf === a.schluessel)}><ha-icon icon="mdi:phone-lock"></ha-icon><span>Sperrliste zeigen</span></button></div>${this._sperrAuf === a.schluessel ? `<div class="sperr-hier">${this._sperrFehler()}${this._sperrTabelle(a.norm)}${PebsKlappen.fuss(`data-aktion="sperr-auf" data-key="${esc(a.schluessel)}"`)}</div>` : ""}`;
    if (!a.sperrbar) return "";
    const key = `anruf:${a.schluessel}`;
    if (this._sperrFrage === key) {
      const kontakt = (a.telefonbuch || []).length ? ` <b>Achtung:</b> Die Nummer steht im Telefonbuch „${esc(a.telefonbuch.join("“, „"))}“.` : "";
      return `<div class="frage"><b>${esc(a.anzeige)} in der FRITZ!Box sperren?</b> <small>Dann klingelt es bei dieser Nummer nicht mehr, und sie wird nicht mehr gemeldet.${kontakt}</small><div class="knoepfe"><button type="button" class="knopf klein rot-voll" data-aktion="box-sperren" data-nummer="${esc(a.norm)}" data-name="${esc(a.name || "")}"><ha-icon icon="mdi:phone-lock"></ha-icon><span>Sperren</span></button><button type="button" class="knopf klein flach" data-aktion="box-nein">Abbrechen</button></div></div>`;
    }
    return `<div class="mehr-zeile"><span class="mehr-titel">FRITZ!Box</span><button type="button" class="knopf klein flach" data-aktion="box-frage" data-key="${esc(key)}"><ha-icon icon="mdi:phone-lock"></ha-icon><span>In der FRITZ!Box sperren</span></button></div>`;
  }

  _sperrFehler() {
    const s = this._d?.status?.sperrliste || {};
    return s.fehler ? `<div class="hinweis-box fehler"><ha-icon icon="mdi:alert-outline"></ha-icon><div><b>Die Sperrliste ließ sich nicht lesen.</b><div>${esc(s.fehler)}</div></div></div>` : "";
  }

  /* Die gesperrten Nummern mit „Aufheben“ – im Reiter und ab 1.16.0 auch aufgeklappt am Anruf; dort steht der Eintrag,
     der diese Nummer sperrt (genaue Nummer vor Bereich, wie logik.sperre_finden), ganz oben. */
  _sperrTabelle(norm = "") {
    const alle = this._d?.sperrliste || [];
    const s = this._d?.status?.sperrliste || {};
    const hat = (x, bereich) => (x.nummern || []).some((n) => (bereich ? n.bereich && n.norm && String(norm).startsWith(n.norm) : !n.bereich && n.norm === norm));
    const treffer = norm ? alle.find((x) => hat(x, false)) || alle.find((x) => hat(x, true)) : null;
    const liste = treffer ? [treffer, ...alle.filter((x) => x !== treffer)] : alle;
    const zeilen = liste.map((x) => {
      const diese = x === treffer;
      const key = `liste:${x.uid}`;
      const nummern = (x.nummern || []).map((n) => esc(n.anzeige)).join(", ");
      const frage = this._sperrFrage === key ? `<div class="frage"><b>Sperre für ${nummern} aufheben?</b> <small>Dann klingelt es bei ${(x.nummern || []).length > 1 ? "diesen Nummern" : "dieser Nummer"} wieder.</small><div class="knoepfe"><button type="button" class="knopf klein rot-voll" data-aktion="box-auf" data-nummer="${esc(x.nummern?.[0]?.norm || "")}" data-uid="${esc(x.uid)}"><span>Sperre aufheben</span></button><button type="button" class="knopf klein flach" data-aktion="box-nein">Abbrechen</button></div></div>` : "";
      const knopf = x.uid === null || x.uid === undefined || frage ? "" : `<button type="button" class="knopf klein flach" data-aktion="box-frage" data-key="${esc(key)}"><ha-icon icon="mdi:lock-open-variant-outline"></ha-icon><span>Aufheben</span></button>`;
      return `<tr${diese ? ' class="diese"' : ""}><td>${nummern}${diese ? ` <span class="chip">diese Nummer</span>` : ""}${x.name ? `<br><small>${esc(x.name)}</small>` : ""}${frage}</td><td>${knopf}</td></tr>`;
    }).join("");
    return liste.length ? `<h4><ha-icon icon="mdi:phone-lock"></ha-icon>Gesperrt <small>(${liste.length})</small></h4><div class="tabelle-rahmen"><table class="tbl"><tbody>${zeilen}</tbody></table></div>` : s.ok ? this._leer("mdi:phone-check", "In der FRITZ!Box ist keine Nummer gesperrt.") : s.fehler ? "" : this._leer("mdi:progress-clock", "Sperrliste noch nicht gelesen.");
  }

  _tabSperrliste() {
    const neu = `<h4><ha-icon icon="mdi:phone-plus-outline"></ha-icon>Nummer sperren</h4><div class="pk-neu"><input class="feld" type="tel" data-feld="sperr-nr" value="${esc(this._sperrNr)}" placeholder="Nummer mit Vorwahl" autocomplete="off"><input class="feld" type="text" data-feld="sperr-name" value="${esc(this._sperrName)}" placeholder="Name (freiwillig)" autocomplete="off"><button type="button" class="knopf klein" data-aktion="box-sperren" data-feldwert="1"><ha-icon icon="mdi:phone-lock"></ha-icon><span>Sperren</span></button></div>`;
    return [["sperrfehler", this._sperrFehler()], ["sperrneu", neu], ["sperrliste", this._sperrTabelle()], ["erkl", this._erklSperrliste()]];
  }

  _erklSperrliste() {
    return this._erkl("sp-wie", "So funktioniert die Sperrliste (neu in 1.9)", `<ul>
      <li>Hier stehen die <b>Rufsperren für ankommende Anrufe</b> der FRITZ!Box – dieselben wie dort unter Telefonie → Rufbehandlung → Rufsperren. Bei gesperrten Nummern klingelt kein Telefon mehr.</li>
      <li><b>Sperren</b> geht an drei Stellen: in der Anrufliste (Anruf antippen → „In der FRITZ!Box sperren“), im Persönlichen Assistenten beim offenen Rückruf und hier mit dem Nummernfeld.</li>
      <li>Beim Sperren wird ein offener Rückruf dieser Nummer geschlossen, und sie wird auch als abgewiesener Anruf nicht mehr gemeldet. Hast du nur <b>nie melden</b> gewählt, klingelt es weiter – es kommt nur keine Meldung.</li>
      <li><b>Gleich am Anruf (neu in 1.16):</b> Bei einem gesperrten Anruf klappt „Sperrliste zeigen“ diese Liste direkt darunter auf, der passende Eintrag steht oben. Der Reiter wechselt dabei nicht.</li>
      <li><b>Aufheben</b> löscht den Eintrag in der FRITZ!Box. Danach klingelt es wieder, und die Nummer wird wieder gemeldet – außer du hattest vorher selbst „nie melden“ gewählt.</li>
      <li>Eine Nummer mit … am Ende sperrt alles, was so anfängt. Solche Bereiche, ganze Telefonbücher und anonyme Anrufer sperrst du in der FRITZ!Box selbst.</li>
      <li>Werbeanrufer wechseln oft die letzten Ziffern – dann klingelt es trotz Sperre mit der nächsten Nummer.</li>
      <li>Die Liste wird alle sechs Stunden, nach jeder Änderung hier und mit ⟳ oben neu gelesen.</li></ul>`);
  }

  // ------------------------------------------------------------ Reiter Anrufbeantworter

  _tabAb() {
    const ab = this._d?.ab || {};
    const liste = ab.nachrichten || [];
    const tams = (ab.tams || []).filter((t) => t.anzeigen !== false);
    const kopf = tams.length ? `<div class="pchips">${tams.map((t) => `<span class="status ${t.an ? "gut" : "warnung"}"><ha-icon icon="mdi:voicemail"></ha-icon>${esc(t.name)}: ${t.an ? "an" : "aus"}</span>`).join("")}${ab.zeit ? `<small>gelesen ${esc(this._uhr.vor(ab.zeit))}</small>` : ""}</div>` : "";
    const fehler = ab.fehler ? `<div class="hinweis-box fehler"><ha-icon icon="mdi:alert-outline"></ha-icon><div>${esc(ab.fehler)}</div></div>` : "";
    const zeilen = liste.map((m) => this._nachrichtHtml(m, tams.length > 1 ? (tams.find((t) => t.index === m.tam)?.name || "") : "")).join("");
    const gehoert = liste.filter((m) => !m.neu).length;
    const alle = gehoert ? (this._abFrage === "alle" ? `<div class="frage"><b>${gehoert === 1 ? "Die abgehörte Nachricht" : `Alle ${gehoert} abgehörten Nachrichten`} in der FRITZ!Box löschen?</b> <small>Neue bleiben.</small><div class="knoepfe"><button type="button" class="knopf klein rot-voll" data-aktion="ab-alle">Löschen</button><button type="button" class="knopf klein flach" data-aktion="ab-frage-nein">Abbrechen</button></div></div>`
      : `<div class="knoepfe"><button type="button" class="knopf klein flach" data-aktion="ab-frage" data-key="alle"><ha-icon icon="mdi:delete-sweep-outline"></ha-icon><span>Alle abgehörten löschen (${gehoert})</span></button></div>`) : "";
    return [["kopf", kopf + fehler], ["spieler", this._spielerHtml()],
      ["liste", liste.length ? `<div class="liste">${zeilen}</div>` : this._leer("mdi:voicemail", "Keine Nachrichten auf dem Anrufbeantworter.") + ((this._d?.anrufe || []).some((a) => a.art === "ab" && !a.nachricht && !a.ab_nachricht) ? `<p class="hinweis-klein">Anrufe, bei denen der Anrufbeantworter ranging, der Anrufer aber nichts aufgesprochen hat, stehen nur in der Anrufliste – mit „keine Nachricht hinterlassen“.</p>` : "")],
      ["alle", alle], ["erkl", this._erklAb()]];
  }

  _nachrichtHtml(m, tamName) {
    const key = m.schluessel;
    const offen = m.rueckruf && m.rueckruf_status === "offen";
    const unter = [`${this._uhr.wann(m.zeit)} Uhr`, m.dauer_min ? `${m.dauer_min} Min.` : "", tamName, (m.fuer_namen || []).length ? `für ${namen(m.fuer_namen)}` : ""].filter(Boolean);
    const spielt = this._spieler && `${this._spieler.tam}-${this._spieler.index}` === key;
    return `<div class="nachricht${m.neu ? " neu" : ""}${spielt ? " spielt" : ""}" data-key="${esc(key)}">
      <div class="rr-kopf"><ha-icon class="rr-icon" icon="${m.neu ? "mdi:voicemail" : "mdi:email-open-outline"}"></ha-icon><div class="rr-text">
        <div class="rr-wer"><b>${esc(m.name || m.anzeige || "Nummer unterdrückt")}</b>${PebsWeitergeben.claudeZahl(this, PebsWeitergeben.claudeAnzahl(this, HERKUNFT, `fritz-ab-${key}-${m.zeit}`))}${m.name && m.anzeige ? ` <span class="nummer">${esc(m.anzeige)}</span>` : ""}${m.neu ? ` <span class="chip warnung">neu</span>` : ""}${offen ? ` <span class="chip warnung">Rückruf offen</span>` : m.rueckruf ? ` <span class="chip gut">Rückruf erledigt</span>` : ""}</div>
        <div class="rr-unter">${esc(unter.join(" · "))}</div></div></div>
      ${m.text ? `<div class="ab-text" title="Von der Spracherkennung mitgeschrieben">„${esc(m.text)}“</div>` : ""}${m.text_hinweis ? `<div class="ab-text-hinweis">${esc(m.text_hinweis)}</div>` : ""}
      <div class="knoepfe">
        <button type="button" class="knopf klein" data-aktion="ab-spielen" data-tam="${esc(m.tam)}" data-index="${esc(m.index)}" data-wer="${esc(m.wer || "")}" data-zeit="${esc(m.zeit || "")}"><ha-icon icon="mdi:play"></ha-icon><span>${spielt ? "Läuft oben" : "Anhören"}</span></button>
        ${m.tel ? `<a class="knopf klein flach" href="${esc(m.tel)}"><ha-icon icon="mdi:phone"></ha-icon><span>Anrufen</span></a>` : ""}
        ${offen ? `<button type="button" class="knopf klein flach" data-aktion="assistent"><ha-icon icon="mdi:arrow-right"></ha-icon><span>Rückruf im Assistenten</span></button>` : ""}
        <button type="button" class="knopf klein flach" data-aktion="ab-markieren" data-tam="${esc(m.tam)}" data-index="${esc(m.index)}" data-wert="${m.neu ? "gelesen" : "ungelesen"}"><ha-icon icon="${m.neu ? "mdi:email-open-outline" : "mdi:email-outline"}"></ha-icon><span>${m.neu ? "Als gehört markieren" : "Als neu markieren"}</span></button>
        <button type="button" class="knopf klein flach" data-aktion="ab-frage" data-key="${esc(key)}"><ha-icon icon="mdi:delete-outline"></ha-icon><span>Löschen</span></button>
      </div>
      ${this._abFrage === key && !spielt ? this._abFrageHtml(m.tam, m.index) : ""}
      ${PebsWeitergeben.knoepfe(this, { id: `fritz-ab-${key}-${m.zeit}`, titel: `Nachricht auf dem AB: ${m.wer || "Unbekannt"}`, text: PebsWeitergeben.text(`${this._uhr.wann(m.zeit)} Uhr`, m.dauer_min ? `${m.dauer_min} Min.` : "", (m.fuer_namen || []).length ? `für ${namen(m.fuer_namen)}` : ""), quelle: HERKUNFT, aufgabe: `Zurückrufen: ${m.wer || "Unbekannt"}`, fragen: false }, { kompakt: true })}
    </div>`;
  }

  _erklAb() {
    const f = this._d?.ab?.format;
    return this._erkl("ab-wie", "So funktioniert der Anrufbeantworter hier", `<ul>
      <li><b>Nachricht als Text (neu in 1.11.0):</b> Unter jeder Nachricht steht in Anführungszeichen, was gesprochen wurde – mitgeschrieben von der Spracherkennung von Home Assistant (Home Assistant Cloud, wenn vorhanden). Dafür holt Home Assistant die Aufnahme einmal aus der FRITZ!Box und gibt sie an diesen Dienst; die Nachricht bleibt dabei „neu“, und gespeichert wird nur der Text. Namen und Zahlen können falsch erkannt sein – im Zweifel anhören. Bei langen Nachrichten wird nur die erste knappe Minute mitgeschrieben. Abschalten: Einstellungen, „Nachrichten … als Text mitschreiben“.</li>
      <li><b>Im Persönlichen Assistenten ganz oben (neu in 1.11.0):</b> Jede Nachricht, die auf dem Anrufbeantworter liegt, steht dort unter „Zu tun“ als Allererstes – mit dem Text, „Nachricht anhören“, „In der FRITZ!Box löschen“ und „Als gehört markieren“. Ist sie gelöscht, verschwindet sie auch dort.</li>
      <li>Die Nachrichten kommen direkt aus der FRITZ!Box (alle zehn Minuten und nach jedem Anruf beim AB neu gelesen). Die Aufnahme selbst wird erst beim <b>Anhören</b> geholt und nicht in Home Assistant gespeichert.</li>
      <li>Beim Anhören wird die Nachricht auch in der FRITZ!Box als <b>gehört</b> markiert – die Anzeige „neue Nachricht“ an den Telefonen verschwindet dann. „Als neu markieren“ holt sie zurück.</li>
      <li><b>Löschen</b> löscht die Nachricht in der FRITZ!Box – sie ist danach auch dort weg. „Alle abgehörten löschen“ lässt neue Nachrichten stehen.</li>
      <li>Der Rückruf zum Anruf steht im Persönlichen Assistenten unter „Zu entscheiden“ – dort lässt sich die Nachricht ebenfalls anhören. Löschen der Nachricht erledigt den Rückruf nicht.</li>
      <li>In der Anrufliste hat jeder Anruf mit Nachricht den Knopf „Nachricht anhören“.</li>${f ? `<li><small>Format der letzten Aufnahme: ${esc(f)}</small></li>` : ""}</ul>`);
  }

  // ------------------------------------------------------------ Reiter Einstellungen

  _ent() {
    if (!this._entwurf) this._entwurf = JSON.parse(JSON.stringify(this._d?.einstellungen || {}));
    return this._entwurf;
  }

  _tabEinstellungen() {
    const e = this._ent();
    const d = this._d;
    return [
      ["personen", this._personenHtml(e, d)],
      ["zuordnung", this._zuordnungHtml(e, d)],
      ["melden", this._meldenHtml(e)],
      ["verbindung", this._verbindungHtml(e, d)],
      ["speichern", `<div class="speicherleiste${this._geaendert ? " geaendert" : ""}"><button type="button" class="knopf" data-aktion="speichern"><ha-icon icon="mdi:content-save-outline"></ha-icon><span>Speichern</span></button>${this._geaendert ? `<button type="button" class="knopf flach" data-aktion="verwerfen"><ha-icon icon="mdi:undo"></ha-icon><span>Verwerfen</span></button><span class="klein orange">Nicht gespeicherte Änderungen</span>` : `<span class="klein">Alles gespeichert</span>`}</div>`],
      ["protokoll", this._protokollHtml(d)],
      ["stand", this._standHtml(d)],
      ["erkl", this._erklEinstellungen()],
    ];
  }

  _personenHtml(e, d) {
    const apps = d.app_dienste || [];
    const wa = d.whatsapp || {};
    const konto = !!e.mail_konto;
    const karten = (e.personen || []).map((p, i) => {
      const haPerson = (d.personen_ha || []).find((x) => x.entity_id === p.person);
      const vorschlag = new Set(haPerson?.app_vorschlag || []);
      const waVorschlag = (wa.ziele || []).find((z) => norm(z.name) === norm(p.name) && ziffern(z.nummer) !== ziffern(p.whatsapp));
      return `<div class="person-karte${p.aktiv === false ? " aus" : ""}">
        <div class="pk-kopf"><ha-icon icon="mdi:account-circle-outline"></ha-icon><input class="feld name" type="text" data-e="personen.${i}.name" value="${esc(p.name)}" placeholder="Name" autocomplete="off">
          <label class="schalter"><input type="checkbox" data-e="personen.${i}.aktiv" data-typ="bool"${p.aktiv !== false ? " checked" : ""}><span>bekommt Meldungen</span></label>
          <button type="button" class="knopf klein flach" data-aktion="person-weg" data-p="${i}" title="Person entfernen"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>
        <div class="pk-zeile"><span class="pk-titel"><ha-icon icon="mdi:cellphone"></ha-icon>Home-Assistant-App</span><div class="chips">${apps.length ? apps.map((a) => `<label class="wahl${(p.app || []).includes(a.dienst) ? " an" : ""}"><input type="checkbox" data-aktion="app-wahl" data-p="${i}" data-dienst="${esc(a.dienst)}"${(p.app || []).includes(a.dienst) ? " checked" : ""}><span>${esc(a.name)}${vorschlag.has(a.dienst) ? " ★" : ""}</span></label>`).join("") : `<span class="klein">Keine Handys mit der Home-Assistant-App gefunden.</span>`}</div></div>
        <div class="pk-zeile"><span class="pk-titel"><ha-icon icon="mdi:whatsapp"></ha-icon>WhatsApp</span>
          <label class="schalter"><input type="checkbox" data-e="personen.${i}.whatsapp_an" data-typ="bool"${p.whatsapp_an ? " checked" : ""}${wa.weg ? "" : " disabled"}><span>an</span></label>
          <input class="feld" type="tel" data-e="personen.${i}.whatsapp" value="${esc(p.whatsapp || "")}" placeholder="49170…" autocomplete="off">
          ${waVorschlag ? `<button type="button" class="knopf klein flach" data-aktion="wa-nummer" data-p="${i}" data-nummer="${esc(waVorschlag.nummer)}">Nummer aus WhatsApp Bridge: ${esc(waVorschlag.nummer)}</button>` : ""}
          ${wa.weg ? "" : `<span class="klein orange">Keine WhatsApp-Integration (WhatsApp Bridge) gefunden.</span>`}</div>
        <div class="pk-zeile"><span class="pk-titel"><ha-icon icon="mdi:email-outline"></ha-icon>E-Mail</span>
          <label class="schalter"><input type="checkbox" data-e="personen.${i}.mail_an" data-typ="bool"${p.mail_an ? " checked" : ""}><span>an</span></label>
          <input class="feld" type="email" data-e="personen.${i}.mail" value="${esc(p.mail || "")}" placeholder="name@beispiel.de" autocomplete="off">
          ${konto ? "" : `<span class="klein orange">Erst unten unter „Verbindung“ ein E-Mail-Konto wählen.</span>`}</div>
        <div class="pk-zeile"><label class="schalter"><input type="checkbox" data-e="personen.${i}.assistent" data-typ="bool"${p.assistent !== false ? " checked" : ""}><span>Rückrufe im peBs Assistent zeigen</span></label>
          <label class="schalter"><input type="checkbox" data-e="personen.${i}.rueckfall" data-typ="bool"${p.rueckfall !== false ? " checked" : ""}><span>bekommt Unklares (nicht ableitbar)</span></label></div>
        <div class="pk-zeile"><span class="pk-titel"><ha-icon icon="mdi:tag-text-outline"></ha-icon>Stichwörter</span><input class="feld breit" type="text" data-e="personen.${i}.woerter" data-typ="liste" value="${esc((p.woerter || []).join(", "))}" placeholder="z. B. Anna, Arbeit Anna" autocomplete="off"><span class="klein">im Namen des Anrufers → an diese Person</span></div>
        <div class="pk-zeile"><span class="pk-titel"><ha-icon icon="mdi:send-check-outline"></ha-icon>Test</span>
          ${["alle", "app", "whatsapp", "mail"].map((k) => `<button type="button" class="knopf klein flach" data-aktion="test" data-person="${esc(p.id)}" data-kanal="${k}"${this._geaendert || !p.id ? " disabled" : ""}>${k === "alle" ? "Alle Kanäle" : esc(KANAL[k][0])}</button>`).join("")}
          ${this._geaendert ? `<span class="klein">erst speichern</span>` : ""}</div>
      </div>`;
    }).join("");
    const frei = (d.personen_ha || []).filter((x) => !(e.personen || []).some((p) => p.person === x.entity_id));
    const neu = `<div class="pk-neu"><select data-pebs-az class="auswahl" data-feld="neue-person"><option value="">Person aus Home Assistant …</option>${frei.map((x) => `<option value="${esc(x.entity_id)}"${this._neuePerson === x.entity_id ? " selected" : ""}>${esc(x.name)}</option>`).join("")}<option value="__frei"${this._neuePerson === "__frei" ? " selected" : ""}>Ohne Person (nur Name)</option></select><button type="button" class="knopf klein" data-aktion="person-neu"><ha-icon icon="mdi:account-plus-outline"></ha-icon><span>Hinzufügen</span></button></div>`;
    return `<h4><ha-icon icon="mdi:account-multiple-outline"></ha-icon>Wer bekommt Meldungen?</h4>${karten || this._leer("mdi:account-off-outline", "Noch niemand eingetragen.")}${neu}`;
  }

  _zuordChips(art, key, ids) {
    const personen = (this._ent().personen || []).filter((p) => p.aktiv !== false && p.id);
    return personen.map((p) => `<button type="button" class="pchip klein${(ids || []).includes(p.id) ? " an" : ""}" data-aktion="zuord" data-art="${art}" data-key="${esc(key)}" data-pid="${esc(p.id)}">${esc(p.name)}</button>`).join("");
  }

  _zuordnungHtml(e, d) {
    const nummern = d.eigene_nummern || [];
    const tb = d.telefonbuecher || [];
    const geraete = d.geraete || [];
    const zeile = (titel, unter, art, key, ids) => `<tr><td>${titel}${unter ? `<br><small>${unter}</small>` : ""}</td><td><div class="zuord">${this._zuordChips(art, key, ids)}<small>${(ids || []).length ? "" : "alle / gemeinsam"}</small></div></td></tr>`;
    const tN = nummern.length ? nummern.map((n) => zeile(esc(n.anzeige), esc(n.name || ""), "nummern", n.nummer, (e.nummern || {})[n.nummer])).join("") : `<tr><td colspan="2"><small>Noch nicht gelesen.</small></td></tr>`;
    const tT = tb.length ? tb.map((b) => zeile(esc(b.name), `${b.anzahl} Kontakte`, "telefonbuecher", String(b.id), (e.telefonbuecher || {})[String(b.id)])).join("") : `<tr><td colspan="2"><small>Noch nicht gelesen.</small></td></tr>`;
    const tG = geraete.length ? geraete.map((g) => zeile(esc(g), "", "geraete", g, (e.geraete || {})[g])).join("") : `<tr><td colspan="2"><small>Erscheinen, sobald darauf telefoniert wurde.</small></td></tr>`;
    const regeln = (d.regeln || []).map((r) => `<tr><td>${esc(r.anzeige)}${r.name ? `<br><small>${esc(r.name)}</small>` : ""}</td><td><div class="zuord">${r.ignorieren ? `<span class="chip">nie melden</span>` : `<span>immer an ${esc(namen(r.personen_namen))}</span>`}<button type="button" class="knopf klein flach" data-aktion="regel" data-nummer="${esc(r.nummer)}" data-loeschen="1" title="Regel löschen"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div></td></tr>`).join("");
    return `<h4><ha-icon icon="mdi:sitemap-outline"></ha-icon>Zuordnung <small>– wem gehört was? Ohne Auswahl gilt es für alle.</small></h4>
      <div class="tabelle-rahmen"><table class="tbl zu"><thead><tr><th>Eigene Rufnummern</th><th>gehört</th></tr></thead><tbody>${tN}</tbody></table></div>
      <div class="tabelle-rahmen"><table class="tbl zu"><thead><tr><th>Telefonbücher der FRITZ!Box</th><th>Kontakte von</th></tr></thead><tbody>${tT}</tbody></table></div>
      <div class="tabelle-rahmen"><table class="tbl zu"><thead><tr><th>Telefone</th><th>gehört</th></tr></thead><tbody>${tG}</tbody></table></div>
      ${regeln ? `<div class="tabelle-rahmen"><table class="tbl zu"><thead><tr><th>Festgelegte Nummern</th><th>Meldung</th></tr></thead><tbody>${regeln}</tbody></table></div>` : ""}`;
  }

  _meldenHtml(e) {
    const m = e.melden || {};
    const zahl = (pfad, wert, min, max, breite = 70) => `<input class="feld zahl" type="number" inputmode="numeric" min="${min}" max="${max}" data-e="${pfad}" data-typ="zahl" value="${esc(wert ?? "")}" style="width:${breite}px">`;
    return `<h4><ha-icon icon="mdi:bell-outline"></ha-icon>Was wird gemeldet?</h4>
      <div class="raster">${MELDEN.map(([k, t, u]) => `<label class="schalter"><input type="checkbox" data-e="melden.${k}" data-typ="bool"${m[k] ? " checked" : ""}><span>${esc(t)}<br><small>${esc(u)}</small></span></label>`).join("")}</div>
      <h4><ha-icon icon="mdi:alarm"></ha-icon>Erinnerung und Ruhezeit</h4>
      <div class="formular">
        <label>Erinnern nach ${zahl("erinnern_nach_min", e.erinnern_nach_min, 0, 2880)} Minuten, höchstens ${zahl("erinnern_max", e.erinnern_max, 0, 5, 56)}-mal <small>(0 = nie)</small></label>
        <label class="schalter"><input type="checkbox" data-e="ruhe_an" data-typ="bool"${e.ruhe_an ? " checked" : ""}><span>Ruhezeit von <input class="feld zeit" type="time" data-e="ruhe_von" value="${esc(e.ruhe_von || "22:00")}"> bis <input class="feld zeit" type="time" data-e="ruhe_bis" value="${esc(e.ruhe_bis || "07:00")}"> – Meldungen kommen danach</span></label>
        <label class="schalter"><input type="checkbox" data-e="ab_text" data-typ="bool"${e.ab_text !== false ? " checked" : ""}><span>Nachrichten auf dem Anrufbeantworter als Text mitschreiben (Spracherkennung von Home Assistant – die Aufnahme geht dafür an diesen Dienst)</span></label>
        <label class="schalter"><input type="checkbox" data-e="auto_erledigt" data-typ="bool"${e.auto_erledigt !== false ? " checked" : ""}><span>Von selbst erledigt, wenn über die FRITZ!Box zurückgerufen wurde oder die Nummer wieder anrief und jemand ranging</span></label>
        <label>Offene Rückrufe nach ${zahl("ablauf_tage", e.ablauf_tage, 0, 60, 56)} Tagen aus der Liste nehmen <small>(0 = nie)</small></label>
      </div>`;
  }

  _verbindungHtml(e, d) {
    const eintraege = d.fritz_eintraege || [];
    const konten = d.mail_konten || [];
    const m = d.status?.monitor || {};
    return `<h4><ha-icon icon="mdi:lan-connect"></ha-icon>Verbindung</h4>
      <div class="formular">
        <label>FRITZ!Box <select data-pebs-az class="auswahl" data-e="fritz_eintrag"><option value="">automatisch (FRITZ!Box Tools mit Anrufliste)</option>${eintraege.map((x) => `<option value="${esc(x.entry_id)}"${e.fritz_eintrag === x.entry_id ? " selected" : ""}>${esc(x.titel)} (${esc(x.host)})</option>`).join("")}</select></label>
        <label class="schalter"><input type="checkbox" data-e="monitor" data-typ="bool"${e.monitor ? " checked" : ""}><span>Anrufmonitor nutzen – Meldung Sekunden nach dem Auflegen ${m.an ? (m.verbunden ? `<span class="status gut">verbunden</span>` : `<span class="status warnung" title="${esc(m.fehler || "")}">nicht verbunden</span>`) : ""}</span></label>
        ${m.an && !m.verbunden && m.fehler ? `<div class="hinweis"><ha-icon icon="mdi:information-outline"></ha-icon><span>${esc(m.fehler)}</span></div>` : ""}
        <label>Ohne Anrufmonitor die Anrufliste alle <input class="feld zahl" type="number" min="20" max="3600" data-e="abfrage_s" data-typ="zahl" value="${esc(e.abfrage_s ?? 60)}" style="width:76px"> Sekunden holen</label>
        <label>E-Mails verschicken mit <select data-pebs-az class="auswahl" data-e="mail_konto"><option value="">– kein E-Mail-Konto –</option>${konten.map((k) => `<option value="${esc(k.wert)}"${e.mail_konto === k.wert ? " selected" : ""}>${esc(k.name)}</option>`).join("")}</select></label>
        <label>Tipp auf die Handy-Meldung öffnet <input class="feld breit" type="text" data-e="link" value="${esc(e.link || "")}" placeholder="/pebs-assistent/…" autocomplete="off"></label>
        ${d.assistent_da ? `<div class="knoepfe"><button type="button" class="knopf klein flach" data-aktion="link-assistent" title="Adresse der Karte des peBs Assistent mit den Rückrufen unter „Zu entscheiden“ eintragen – danach Speichern"><ha-icon icon="mdi:link-variant"></ha-icon><span>Rückrufe im peBs Assistent eintragen</span></button></div>` : ""}
        <label class="schalter"><input type="checkbox" data-e="assistent" data-typ="bool"${e.assistent !== false ? " checked" : ""}><span>Offene Rückrufe im peBs Assistent unter „Zu entscheiden“${d.assistent_da ? "" : ` <small class="orange">(peBs Assistent nicht gefunden)</small>`}</span></label>
      </div>`;
  }

  _protokollHtml(d) {
    const p = (d.protokoll || []).slice(0, 25);
    if (!p.length) return "";
    const zeilen = p.map((x) => `<tr><td><small>${esc(this._uhr.wann(x.zeit))}</small></td><td>${esc(x.person || "")}</td><td><ha-icon class="mini" icon="${(KANAL[x.kanal] || ["", "mdi:information-outline"])[1]}"></ha-icon> ${esc((KANAL[x.kanal] || [x.kanal])[0])}</td><td>${x.ok ? `<span class="gruen">✓</span>` : `<span class="rot">✗</span>`} <small>${esc(x.text || "")}</small></td></tr>`).join("");
    const id = "protokoll";
    return `<details class="abschnitt" data-erkl="${id}"${this._erklAuf.has(id) ? " open" : ""}><summary><ha-icon icon="mdi:history"></ha-icon><span>Zuletzt gesendet (${p.length})</span></summary><div class="tabelle-rahmen"><table class="tbl"><tbody>${zeilen}</tbody></table></div></details>`;
  }

  _standHtml(d) {
    const s = d.status || {};
    const f = s.fritz || {};
    const zeile = (titel, x) => `<tr><td>${titel}</td><td>${x?.fehler ? `<span class="rot">✗ ${esc(x.fehler)}</span>` : x?.ok ? `<span class="gruen">✓</span> <small>${esc(this._uhr.vor(x.ok))}</small>` : `<small>noch nicht gelesen</small>`}</td></tr>`;
    return `<h4><ha-icon icon="mdi:router-wireless"></ha-icon>Stand</h4><div class="tabelle-rahmen"><table class="tbl"><tbody>
      <tr><td>FRITZ!Box</td><td>${esc([f.modell, f.firmware ? `FRITZ!OS ${f.firmware}` : "", f.host].filter(Boolean).join(" · ") || "–")}${f.eintrag ? `<br><small>Zugang von FRITZ!Box Tools „${esc(f.eintrag)}“</small>` : ""}</td></tr>
      ${zeile("Anrufliste", f)}${zeile("Telefonbücher", s.telefonbuch)}${zeile("Eigene Nummern", s.nummern)}${zeile("Sperrliste", s.sperrliste)}
      <tr><td>Nächster Abruf</td><td><small>${esc(s.naechster_abruf ? `${this._uhr.uhrzeit(s.naechster_abruf)} Uhr` : "–")}</small></td></tr>
      </tbody></table></div>`;
  }

  _erklEinstellungen() {
    return this._erkl("ei-personen", "Personen und Kanäle", `<ul>
      <li><b>Home-Assistant-App</b>: Meldung mit den Knöpfen Zurückrufen, Erledigt und Mache ich bzw. In 2 Std. Ein ★ markiert das Handy, das zur Person in Home Assistant gehört. Erinnerungen kommen nur über die App.</li>
      <li><b>WhatsApp</b> geht über die Integration WhatsApp Bridge – Nummer mit Ländervorwahl ohne +, z. B. 49170… Läuft die Bridge mit deinem eigenen WhatsApp-Konto, landet eine Nachricht an dich selbst ohne Ton im Chat mit dir selbst.</li>
      <li><b>E-Mail</b> geht über das Konto einer IMAP-Integration (bei Gmail mit dem App-Passwort, Versand über smtp.gmail.com). Liest der peBs Assistent dasselbe Postfach, sieht er die Mails auch.</li>
      <li><b>Testmeldung</b> schickt einen erfundenen Anruf über die gewählten Wege – unter „Zuletzt gesendet“ steht, ob es geklappt hat.</li>
      <li>Ohne Haken bei „bekommt Meldungen“ bleibt die Person eingetragen, bekommt aber nichts.</li></ul>`)
      + this._erkl("ei-zuordnung", "Zuordnung", `<ul>
      <li><b>Eigene Rufnummern</b>: Gehört eine Nummer nur einer Person, bekommt sie die Anrufe darauf. Die gemeinsame Nummer ohne Auswahl lassen.</li>
      <li><b>Telefonbücher</b>: Hat die FRITZ!Box ein eigenes Telefonbuch je Person (z. B. deren synchronisierte Google-Kontakte), gehen Anrufe von Kontakten, die nur dort stehen, an diese Person. Ein Telefonbuch ohne Auswahl gilt als gemeinsam.</li>
      <li><b>Telefone</b>: Gehört ein Mobilteil einer Person, merkt sich die Integration, wer mit welcher Nummer gesprochen hat – spätere verpasste Anrufe dieser Nummer gehen an diese Person.</li>
      <li>Alles, was sich so nicht ableiten lässt, bekommen alle mit „bekommt Unklares“.</li></ul>`)
      + this._erkl("ei-verbindung", "Verbindung zur FRITZ!Box", `<ul>
      <li><b>Nach einem Neustart (neu in 1.8.1):</b> Neu geholt wird erst, wenn Home Assistant fertig gestartet ist – Anrufe von davor kommen gleich danach aus der Anrufliste. So hält das Einlesen den Start nicht auf.</li>
      <li>Der Zugang (Adresse, Benutzer, Kennwort) kommt aus der Integration <b>FRITZ!Box Tools</b> – hier gibt es nichts einzutragen. Der Benutzer braucht in der FRITZ!Box das Recht „Sprachnachrichten, Faxnachrichten, FRITZ!App Fon und Anrufliste“.</li>
      <li>Den <b>Anrufmonitor</b> schaltest du einmal an einem Telefon an der FRITZ!Box mit <b>#96*5*</b> ein (aus: #96*4*). Ohne ihn wird die Anrufliste regelmäßig geholt.</li>
      <li>Für <b>Über die FRITZ!Box wählen</b> in der FRITZ!Box unter Telefonie → Anrufe → Wählhilfe einschalten und das Telefon wählen.</li>
      <li><b>Anrufbeantworter</b>: Abspielen und Löschen gehen mit demselben Zugang. Angezeigt werden die Anrufbeantworter, die in der FRITZ!Box sichtbar sind.</li>
      <li><b>Tipp auf die Handy-Meldung</b>: „Rückrufe im peBs Assistent eintragen“ setzt die Adresse der Karte des Assistenten mit den Rückrufen unter „Zu entscheiden“ – danach Speichern. Leer: der Tipp öffnet nur die App.</li>
      <li>Beim ersten Abruf werden verpasste Anrufe der letzten 24 Stunden ohne Meldung übernommen; nach einer langen Pause (über 12 Stunden alt) ebenso.</li>
      <li>Für Automationen: Ereignisse <code>pebs_fritzbox_anruf</code> (jeder neue Anruf) und <code>pebs_fritzbox_klingelt</code> (Anrufmonitor), Sensoren „Offene Rückrufe“ und „Letzter Anruf“, To-do-Liste „Rückrufe“.</li></ul>`);
  }

  _erklBedienung() {
    return this._erkl("ei-zeichen", "Fragezeichen und Zahnrad (neu in 1.12)", `<ul>
      <li><b>Zahnrad</b> (oben rechts über der Karte): öffnet direkt darunter alle Einstellungen – grau mit blauem Rand. Den Reiter „Einstellungen“ gibt es nicht mehr. Ein Punkt am Zahnrad heißt: Es gibt Änderungen, die noch nicht gespeichert sind.</li>
      <li><b>Fragezeichen</b> (links daneben): öffnet alle Erklärungen – grün umrandet. Gezeigt wird, was zum Reiter gehört, den du gerade offen hast; sind die Einstellungen offen, steht ihre Erklärung zuerst.</li>
      <li><b>Abschnitte (neu in 1.13):</b> Die Erklärungen sind in Abschnitte geteilt – „Zu den Einstellungen“, „Zum Reiter …“ und „Allgemein“. Jede dieser Überschriften steht auf einem durchgehenden Balken, damit du Anfang und Ende gleich siehst.</li>
      <li><b>Auf- und Zuklappen (neu in 1.13):</b> Jede aufklappbare Zeile zeigt rechts einen Doppelpfeil – nach unten heißt: lässt sich aufklappen, nach oben: ist offen. Die Zeile reagiert auf ganzer Breite. Schließen geht oben mit einem Tipp auf die offene Überschrift oder unten auf die Zeile „Zuklappen“ (ebenfalls ganze Breite). Das gilt auch für „Zuletzt gesendet“ in den Einstellungen.</li>
      <li><b>Einstellungen übersichtlicher (neu in 1.13.1):</b> Jede Überschrift in den Einstellungen („Wer bekommt Meldungen?“, „Zuordnung“, „Was wird gemeldet?“ …) steht auf einem durchgehenden Balken. Jede Person hat einen kräftigeren, dunkleren Rahmen, damit du siehst, wo sie anfängt und aufhört. In der Zuordnung stehen die Namen zum Antippen direkt neben der ersten Spalte, in allen Tabellen an derselben Stelle.</li>
      <li><b>Zuordnung in zwei festen Spalten (neu in 1.13.5):</b> Links steht immer die Bezeichnung (Rufnummer, Telefonbuch, Telefon, festgelegte Nummer), rechts der Inhalt – in jeder Tabelle beginnt die rechte Spalte bündig an derselben Stelle, auch die Überschriften „gehört“, „Kontakte von“ und „Meldung“. Bei den festgelegten Nummern steht der Papierkorb direkt hinter dem Text. Am Handy teilen sich die Spalten die Breite.</li>
      <li><b>Kräftigere Balken (neu in 1.13.2):</b> Die Balken der Überschriften sind deutlich dunkler – in den Erklärungen kräftig grün, in den Einstellungen kräftig grau. So unterbrechen sie den Bereich klar, und du siehst sofort, wo ein Abschnitt aufhört und der nächste anfängt.</li>
      <li><b>Kopf- und Fußzeile in der Rahmenfarbe (neu in 1.13.3):</b> Die Zeile ganz oben („Erklärungen“ bzw. „Einstellungen“) und die Zeile ganz unten zum Schließen haben dieselbe Farbe wie der Rahmen – grün bei den Erklärungen, blau bei den Einstellungen – mit weißer Schrift. So gehören sie sichtbar zum Rahmen, und die Balken der Überschriften dazwischen heben sich besser ab.</li>
      <li><b>Wie in den anderen Karten (neu in 1.15):</b> Die aufklappbaren Zeilen sind hinterlegt – zugeklappt grau, aufgeklappt hellgrün (Erklärungen) bzw. hellblau (Einstellungen), oben und an der Zeile „Zuklappen“ unten – und schmaler. Die feinen Trennlinien und die Leerräume vor den Überschriften sind weg. Die Versionsnummer steht rechts in der Kopfzeile von „Erklärungen“ und „Einstellungen“ (nicht mehr unter „Stand“).</li>
      <li><b>Einstellungen in Blau (neu in 1.13.4):</b> Rahmen, Kopf- und Fußzeile der Einstellungen und das offene Zahnrad sind blau statt orange. Orange bleibt für die Zahlen im Menü und für den Punkt am Zahnrad bei ungespeicherten Änderungen.</li>
      <li>Nur die beiden Zeichen öffnen, nicht die ganze Zeile. <b>Schließen</b>: oben oder unten auf die schmale Zeile mit dem Pfeil nach oben tippen (ganze Breite) – oder noch einmal auf das Zeichen.</li>
      <li>Die Schalter <b>Im Menü mitzählen</b> (orange Zahlen links im Menü) stehen ganz unten in den Einstellungen.</li></ul>`)
      + this._erkl("ei-bedienung", "Bedienung der Karte", `<ul>
      <li><b>Sprung in den Berater – und genau dorthin zurück (neu mit peBs Assistent 1.126):</b> Der Knopf mit den offenen Rückrufen öffnet im peBs Assistenten gleich die Rückrufe. „Zurück zur FRITZ!Box“ und die Zurück-Geste führen in denselben Reiter an dieselbe Stelle – mit allem, was dort aufgeklappt, gefiltert oder gesucht war. Gemerkt wird das nur auf diesem Gerät.</li>
      <li><b>Claude hakt mit ab (neu in 1.7):</b> Fragst du Claude unter einem Anruf mit offenem Rückruf und schreibst, dass du schon zurückgerufen hast oder kein Rückruf nötig ist, hakt Claude den Rückruf selbst ab – unter der Antwort steht, was abgehakt wurde, mit „Rückgängig“. Die Meldungen auf den Handys verschwinden wie bei „Erledigt“.</li>
      <li><b>Claude antworten (neu in 1.4):</b> Hast du Claude über „Claude fragen“ zu einem Eintrag gefragt, steht unter der letzten Antwort <b>Antworten</b>. Das Feld öffnet sich genau dort; deine Antwort geht als weitere Frage zum selben Eintrag, und Claude sieht dazu seine Antwort davor.</li>
      <li><b>Volle Breite (neu in 1.14):</b> Die Karte nutzt immer die ganze Breite des Fensters – am Handy, am Tablet und am Rechner. Sie ist nicht mehr auf eine feste Breite begrenzt und steht nicht mehr schmal in der Mitte.</li>
      <li><b>Auswahllisten von A bis Z (neu in 1.10):</b> Auswahllisten mit Namen – zum Beispiel Personen, Kategorien, Konten oder Gruppen – sind alphabetisch sortiert, ebenso die Vorschläge, die beim Tippen in einem Feld erscheinen. Umlaute stehen bei ihrem Grundbuchstaben (Ä bei A), Groß- und Kleinschreibung spielt keine Rolle. Einträge wie „alle“, „automatisch“ oder „bitte wählen“ bleiben oben, ein Eintrag zum Neuanlegen bleibt unten. Listen mit eigener Reihenfolge – Zeiträume, Jahre, Sortierung, Zustand, Einheiten – bleiben, wie sie sind.</li>
      <li><b>Markieren und kopieren:</b> Texte und Zahlen lange antippen (Handy, Tablet) oder mit der Maus ziehen bzw. doppelt klicken – dann wie gewohnt kopieren. Solange etwas markiert ist, zeichnet sich die Karte nicht neu, damit die Markierung bleibt; danach holt sie es nach.</li>
      <li><b>✕ zum Leeren:</b> Steht in einem Such- oder Eingabefeld etwas, zeigt es rechts ein ✕ – in Suchfeldern immer, in den anderen Feldern, während du darin schreibst (am Rechner auch beim Darüberfahren). Ein Tipp darauf leert das Feld; ein Suchfeld leert sich, ohne dass die Tastatur aufgeht. Strg+Z holt den Text gleich danach zurück. Datum und Uhrzeit haben kein ✕.</li>
      <li><b>Ansicht bleibt stehen (neu in 1.3):</b> Was du antippst, bleibt an seiner Stelle auf dem Bildschirm – auch wenn die Karte neu zeichnet oder kurz lädt. Verschwindet es (etwa weil es erledigt ist), rückt das Nächste an seinen Platz. Aufgeklapptes rollt nur so weit ins Bild, dass sein Anfang zu sehen ist – nie mehr von selbst ganz nach oben. Sobald du selbst rollst, hält die Karte nichts mehr fest.</li></ul>`);
  }

  // ------------------------------------------------------------ Einstellungen bearbeiten

  _setzeEnt(pfad, wert) {
    const e = this._ent();
    const teile = pfad.split(".");
    let o = e;
    for (let i = 0; i < teile.length - 1; i++) {
      const k = /^\d+$/.test(teile[i]) ? Number(teile[i]) : teile[i];
      if (o[k] === undefined || o[k] === null) o[k] = /^\d+$/.test(teile[i + 1]) ? [] : {};
      o = o[k];
    }
    o[teile[teile.length - 1]] = wert;
    this._geaendert = true;
  }

  _geaendertZeigen() {
    this._setzen(this.shadowRoot.getElementById("leiste"), "leiste", this._leisteHtml());
    if (this._einstAuf) this._render();
  }

  _speicherDaten() {
    const e = this._ent();
    const personen = (e.personen || []).map((p) => ({ ...p, id: p.id || slug(p.name) }));
    const daten = {};
    for (const k of ["nummern", "telefonbuecher", "geraete", "melden", "erinnern_nach_min", "erinnern_max", "ruhe_an", "ruhe_von", "ruhe_bis", "auto_erledigt", "ablauf_tage", "assistent", "ab_text", "monitor", "abfrage_s", "mail_konto", "link", "fritz_eintrag"]) {
      if (e[k] !== undefined) daten[k] = e[k];
    }
    daten.personen = personen;
    return daten;
  }

  // ------------------------------------------------------------ Bedienung

  _aufKlick(e) {
    const el = e.composedPath().find((x) => x instanceof HTMLElement && x.dataset && x.dataset.aktion);
    if (!el || !this.shadowRoot.contains(el)) return;
    const a = el.dataset.aktion;
    if (el.tagName === "INPUT" && a !== "app-wahl") return;
    if (a === "hilfe") { this._bereichSchalten("hilfe", !this._hilfeAuf); return; }
    if (a === "hilfe-zu") { this._bereichSchalten("hilfe", false, !!el.dataset.unten); return; }
    if (a === "einst") { this._bereichSchalten("einst", !this._einstAuf); return; }
    if (a === "einst-zu") { this._bereichSchalten("einst", false, !!el.dataset.unten); return; }
    if (a === "tab") {
      // „Einstellungen“ ist seit 1.12.0 kein Reiter mehr: Links dorthin öffnen den Bereich hinter dem Zahnrad
      if (el.dataset.tab === "einstellungen") { this._bereichSchalten("einst", true); const z = this.shadowRoot.getElementById("leiste"); if (z && PebsPosition.zeigen) PebsPosition.zeigen(z); return; }
      this._tab = el.dataset.tab; this._render(); return;
    }
    if (a === "aktualisieren") {
      PebsAktualisieren.anbinden(this.shadowRoot).aktualisieren(el, async () => {
        await this._dienst("aktualisieren", { stammdaten: true });
        await this._laden();
        const f = this._d?.status?.fritz;
        return f?.fehler ? f.fehler : true;
      });
      return;
    }
    if (a === "art") { this._art = el.dataset.wert; this._anzahl = 80; this._render(); return; }
    if (a === "anrufe-mehr") { this._anzahl += 80; this._render(); return; }
    if (a === "anruf-auf") { const k = el.dataset.key; if (this._auf.has(k)) this._auf.delete(k); else this._auf.add(k); this._teilNeu("liste", this._anrufListe()); return; }
    if (a === "link-assistent") {
      this._hass.callWS({ type: "pebs_assistent/ort" }).then((r) => {
        if (!r?.pfad) { PebsWeitergeben.meldung(this, el, "Karte des Assistenten nicht gefunden", false); return; }
        this._setzeEnt("link", `${r.pfad}?pebs=entscheiden&pebs_ziel=${DOMAIN}&pebs_gruppe=rueckrufe`);
        this._render();
      }).catch(() => PebsWeitergeben.meldung(this, el, "peBs Assistent nicht gefunden", false));
      return;
    }
    if (a === "assistent") {
      this._zumAssistenten().then((ok) => { if (!ok) PebsWeitergeben.meldung(this, el, "peBs Assistent nicht gefunden", false); });
      return;
    }
    if (a === "ab-spielen") { this._abspielen(el.dataset.tam, el.dataset.index, el.dataset.wer, el.dataset.zeit); return; }
    if (a === "spieler-zu") { this._spieler = null; this._abFrage = null; this._render(); return; }
    if (a === "ab-frage") { this._abFrage = el.dataset.key; this._render(); return; }
    if (a === "ab-frage-nein") { this._abFrage = null; this._render(); return; }
    if (a === "ab-loeschen" || a === "ab-markieren" || a === "ab-alle") {
      const daten = a === "ab-alle" ? { aktion: "abgehoerte_loeschen" } : { aktion: a === "ab-loeschen" ? "loeschen" : el.dataset.wert, tam: Number(el.dataset.tam), index: Number(el.dataset.index) };
      this._sp.speichern(el, async () => {
        const r = await this._dienst("anrufbeantworter", daten);
        if (a !== "ab-markieren") {
          this._abFrage = null;
          if (a === "ab-alle" || (this._spieler && this._spieler.tam === daten.tam && this._spieler.index === daten.index)) this._spieler = null;
        }
        await this._laden();
        return r?.ok === false ? (r.text || "Nicht gelungen") : true;
      }, a === "ab-markieren" ? {} : { laeuft: "Wird gelöscht …", ok: "✓ Gelöscht", fehler: "✗ Nicht gelöscht" });
      return;
    }
    if (a === "waehlen") {
      this._sp.speichern(el, async () => {
        const r = await this._dienst("waehlen", { nummer: el.dataset.nummer });
        PebsWeitergeben.meldung(this, el, r?.text || "Die FRITZ!Box wählt.", true);
        return true;
      }, { laeuft: "Wird gewählt …", ok: "✓ FRITZ!Box wählt", fehler: "✗ Nicht gewählt" });
      return;
    }
    if (a === "sperr-auf") { const k = el.dataset.key; this._sperrAuf = this._sperrAuf === k ? null : k; this._teilNeu("liste", this._anrufListe()); return; }
    if (a === "box-frage") { this._sperrFrage = el.dataset.key; this._render(); return; }
    if (a === "box-nein") { this._sperrFrage = null; this._render(); return; }
    if (a === "box-sperren" || a === "box-auf") {
      const feld = !!el.dataset.feldwert;
      const daten = a === "box-auf" ? { aktion: "entsperren", nummer: el.dataset.nummer, uid: el.dataset.uid }
        : { aktion: "sperren", nummer: feld ? this._sperrNr.trim() : el.dataset.nummer, name: feld ? this._sperrName.trim() : el.dataset.name || "" };
      if (!daten.nummer) { PebsWeitergeben.meldung(this, el, "Bitte eine Nummer eintragen", false); return; }
      this._sp.speichern(el, async () => {
        const r = await this._dienst("sperrliste", daten);
        this._sperrFrage = null;
        if (feld) { this._sperrNr = ""; this._sperrName = ""; }
        await this._laden();
        return r?.ok === false ? (r.text || "Nicht gelungen") : true;
      }, a === "box-auf" ? { laeuft: "Wird aufgehoben …", ok: "✓ Aufgehoben", fehler: "✗ Nicht aufgehoben" } : { laeuft: "Wird gesperrt …", ok: "✓ Gesperrt", fehler: "✗ Nicht gesperrt" });
      return;
    }
    if (a === "regel") {
      const daten = { nummer: el.dataset.nummer, name: el.dataset.name || "" };
      if (el.dataset.ignorieren) daten.ignorieren = true;
      else if (el.dataset.person) daten.personen = [el.dataset.person];
      this._sp.speichern(el, async () => {
        await this._dienst("regel", daten);
        await this._laden();
        return true;
      });
      return;
    }
    if (a === "zuord") {
      const e2 = this._ent();
      const art = el.dataset.art;
      const map = { ...(e2[art] || {}) };
      const ids = new Set(map[el.dataset.key] || []);
      if (ids.has(el.dataset.pid)) ids.delete(el.dataset.pid); else ids.add(el.dataset.pid);
      if (ids.size) map[el.dataset.key] = [...ids]; else delete map[el.dataset.key];
      this._setzeEnt(art, map);
      this._geaendertZeigen();
      return;
    }
    if (a === "app-wahl") {
      const p = this._ent().personen[Number(el.dataset.p)];
      if (!p) return;
      const liste = new Set(p.app || []);
      if (el.checked) liste.add(el.dataset.dienst); else liste.delete(el.dataset.dienst);
      this._setzeEnt(`personen.${el.dataset.p}.app`, [...liste]);
      this._geaendertZeigen();
      return;
    }
    if (a === "wa-nummer") {
      this._setzeEnt(`personen.${el.dataset.p}.whatsapp`, el.dataset.nummer);
      this._setzeEnt(`personen.${el.dataset.p}.whatsapp_an`, true);
      this._geaendertZeigen();
      return;
    }
    if (a === "person-weg") {
      const e2 = this._ent();
      e2.personen = (e2.personen || []).filter((_, i) => i !== Number(el.dataset.p));
      this._geaendert = true;
      this._geaendertZeigen();
      return;
    }
    if (a === "person-neu") {
      const wahl = this._neuePerson;
      if (!wahl) return;
      const e2 = this._ent();
      const ha = (this._d?.personen_ha || []).find((x) => x.entity_id === wahl);
      const name = ha ? ha.name : "Neue Person";
      let id = slug(name) || "person";
      while ((e2.personen || []).some((p) => p.id === id)) id += "x";
      const wa = (this._d?.whatsapp?.ziele || []).find((z) => norm(z.name) === norm(name));
      e2.personen = [...(e2.personen || []), { id, name, person: ha ? ha.entity_id : "", aktiv: true, app: ha ? [...(ha.app_vorschlag || [])] : [], whatsapp: wa ? wa.nummer : "", whatsapp_an: !!wa, mail: "", mail_an: false, assistent: true, rueckfall: true, woerter: ha ? [name.split(/\s+/)[0]] : [] }];
      this._neuePerson = "";
      this._geaendert = true;
      this._geaendertZeigen();
      return;
    }
    if (a === "speichern") {
      this._sp.speichern(el, async () => {
        await this._dienst("einstellungen", this._speicherDaten());
        this._geaendert = false;
        this._entwurf = null;
        await this._laden();
        return true;
      });
      return;
    }
    if (a === "verwerfen") { this._geaendert = false; this._entwurf = null; this._geaendertZeigen(); this._render(); return; }
    if (a === "test") {
      const daten = { person: el.dataset.person, kanal: el.dataset.kanal };
      this._sp.speichern(el, async () => {
        const r = await this._dienst("test", daten);
        await this._laden();
        const fehler = Object.entries(r?.ergebnisse || {}).filter(([, w]) => w !== "ok").map(([k, w]) => `${k.split(":")[0]}: ${w}`);
        return fehler.length ? fehler.join(" · ") : true;
      }, { laeuft: "Wird gesendet …", ok: "✓ Gesendet", fehler: "✗ Nicht gesendet" });
    }
  }

  _aufEingabe(e) {
    const el = e.target;
    if (!(el instanceof HTMLElement)) return;
    if (el.dataset.feld === "suche") { this._suche = el.value; this._anzahl = 80; this._teilNeu("liste", this._anrufListe()); return; }
    if (el.dataset.feld === "sperr-nr") { this._sperrNr = el.value; return; }
    if (el.dataset.feld === "sperr-name") { this._sperrName = el.value; return; }
    if (el.dataset.feld === "neue-person") { this._neuePerson = el.value; return; }
    if (el.dataset.aktion === "app-wahl") return; // über click
    const pfad = el.dataset.e;
    if (!pfad) return;
    const typ = el.dataset.typ;
    if (typ === "bool") { if (e.type !== "change") return; this._setzeEnt(pfad, !!el.checked); this._geaendertZeigen(); return; }
    let wert = el.value;
    if (typ === "zahl") wert = wert === "" ? "" : Number(wert);
    if (typ === "liste") wert = String(wert).split(",").map((x) => x.trim()).filter(Boolean);
    this._setzeEnt(pfad, wert);
    if (e.type === "change") this._geaendertZeigen();
    else this._setzen(this.shadowRoot.getElementById("tabs"), "tabs", this._tabsHtml());
  }

  // ------------------------------------------------------------ Aussehen

  _css() {
    const dunkel = this._dunkel;
    return `
      :host { display: block; --ink: var(--primary-text-color, ${dunkel ? "#efefef" : "#191919"}); --ink2: var(--secondary-text-color, ${dunkel ? "#9c9c9c" : "#666666"});
        --rand: ${dunkel ? "rgba(255,255,255,.12)" : "rgba(11,11,11,.10)"}; --akzent: var(--primary-color, #257de0); --wash: ${dunkel ? "rgba(255,255,255,.05)" : "rgba(11,11,11,.03)"};
        --rot: ${dunkel ? "#eb6263" : "#c62828"}; --orange: ${dunkel ? "#f2a66f" : "#b35400"}; --gruen: ${dunkel ? "#53c556" : "#1b7f1f"}; --blau: ${dunkel ? "#6ea8ff" : "#1a5fc8"}; --grau: var(--ink2); }
      ha-card { padding: 12px 16px 10px; color: var(--ink); box-sizing: border-box; }
      .kopf { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
      .kopf-links { min-width: 0; }
      .titel { font-size: 20px; font-weight: 600; display: flex; align-items: center; gap: 8px; } .titel ha-icon { color: var(--akzent); }
      .unter { color: var(--ink2); font-size: 12px; margin: 2px 0 4px; } .unter b { color: var(--ink); }
      .rot { color: var(--rot); } .gruen { color: var(--gruen); } .orange { color: var(--orange); } .akzent { color: var(--akzent); }
      .knoepfe { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin: 6px 0; }
      .knopf { display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--akzent); background: var(--akzent); color: var(--text-primary-color, #fff); border-radius: 18px; padding: 6px 14px; font: inherit; font-size: 13px; cursor: pointer; white-space: nowrap; text-decoration: none; }
      .knopf.flach { background: transparent; color: var(--akzent); border-color: var(--rand); }
      .knopf.klein { font-size: 12px; padding: 4px 10px; } .knopf ha-icon { --mdc-icon-size: 18px; } .knopf.klein ha-icon { --mdc-icon-size: 16px; }
      .knopf[disabled] { opacity: .45; cursor: default; }
      .knopf.rot-voll { background: var(--rot); border-color: var(--rot); color: #fff; }
      .link { border: 0; background: none; color: var(--akzent); padding: 0; font: inherit; cursor: pointer; text-decoration: underline; }
      a { color: var(--akzent); text-decoration: none; }
      .klingelt { display: flex; align-items: center; gap: 8px; border-radius: 10px; padding: 7px 12px; margin: 6px 0; font-size: 14px; background: color-mix(in srgb, var(--gruen) 14%, transparent); }
      .klingelt ha-icon { color: var(--gruen); }
      .punkt { width: 10px; height: 10px; border-radius: 50%; background: var(--gruen); flex: none; animation: fb-puls 1.2s ease-in-out infinite; }
      @keyframes fb-puls { 50% { opacity: .3; } }
      @media (prefers-reduced-motion: reduce) { .punkt { animation: none; } }
      .tabs { display: flex; gap: 4px; overflow-x: auto; padding: 2px 0 8px; border-bottom: 1px solid var(--rand); scrollbar-width: thin; }
      .tab { display: inline-flex; align-items: center; gap: 4px; border: 0; background: transparent; color: var(--ink2); padding: 6px 10px; border-radius: 16px; cursor: pointer; white-space: nowrap; font: inherit; font-size: 13px; }
      .tab.an { background: color-mix(in srgb, var(--akzent) 14%, transparent); color: var(--akzent); font-weight: 600; } .tab ha-icon { --mdc-icon-size: 18px; }
      .zahl { background: var(--akzent); color: var(--text-primary-color, #fff); border-radius: 10px; font-size: 11px; padding: 0 6px; font-weight: 600; } .zahl.warn { background: var(--rot); }
      .inhalt { padding-top: 6px; }
      h4 { font-size: 13px; margin: 16px 0 6px; display: flex; align-items: center; gap: 5px; } h4 ha-icon { --mdc-icon-size: 16px; color: var(--ink2); } h4 small { font-weight: 400; color: var(--ink2); }
      .ab-text { margin: 6px 0 2px; padding: 6px 10px; border-left: 3px solid var(--rand); font-style: italic; white-space: pre-wrap; overflow-wrap: anywhere; user-select: text; }
      .ab-text-hinweis { margin: 2px 0; font-size: 12px; color: var(--ink2); }
      .hinweis-klein { margin: 0 8px 12px; text-align: center; font-size: 13px; color: var(--ink2); }
      .leer { padding: 24px 8px; text-align: center; color: var(--ink2); } .leer ha-icon { --mdc-icon-size: 36px; } .leer.klein { padding: 14px; font-size: 13px; } .leer.klein ha-icon { --mdc-icon-size: 26px; }
      small, .klein:not(.knopf):not(.pchip) { font-size: 12px; color: var(--ink2); } .klein.orange:not(.knopf), small.orange { color: var(--orange); } .klein.rot:not(.knopf) { color: var(--rot); }
      .stand { font-size: 11px; color: var(--ink2); margin: 4px 0 2px; }
      .hinweis { display: flex; gap: 6px; align-items: flex-start; font-size: 12px; color: var(--ink2); background: var(--wash); border-radius: 8px; padding: 6px 10px; margin: 6px 0; } .hinweis ha-icon { --mdc-icon-size: 16px; flex: none; }
      .hinweis-box { display: flex; gap: 10px; border: 1px solid var(--rand); border-left: 4px solid var(--ink2); border-radius: 10px; padding: 8px 10px; margin: 8px 0; font-size: 13px; }
      .hinweis-box > ha-icon { flex: none; --mdc-icon-size: 22px; color: var(--ink2); }
      .hinweis-box.fehler { border-left-color: var(--rot); } .hinweis-box.fehler > ha-icon { color: var(--rot); }
      .chips { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
      .chip { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; border-radius: 10px; padding: 1px 8px; border: 1px solid var(--rand); color: var(--ink2); white-space: nowrap; vertical-align: 1px; } .chip ha-icon { --mdc-icon-size: 13px; }
      .chip.gut { color: var(--gruen); border-color: color-mix(in srgb, var(--gruen) 50%, transparent); } .chip.warnung { color: var(--orange); border-color: color-mix(in srgb, var(--orange) 50%, transparent); }
      .chip.person { color: var(--ink); background: var(--wash); }
      .status { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; border-radius: 10px; padding: 1px 8px 1px 5px; border: 1px solid var(--rand); white-space: nowrap; } .status ha-icon { --mdc-icon-size: 13px; }
      .status.gut { color: var(--gruen); } .status.warnung { color: var(--orange); border-color: color-mix(in srgb, var(--orange) 50%, transparent); } .status.fehler { color: var(--rot); border-color: var(--rot); } .status.info { color: var(--akzent); }
      .pchips { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0; align-items: center; }
      .pchip { border: 1px solid var(--rand); background: transparent; color: var(--ink); border-radius: 16px; padding: 4px 12px; font: inherit; font-size: 12px; cursor: pointer; }
      .pchip.klein { padding: 2px 10px; } .pchip.an { border-color: var(--akzent); background: color-mix(in srgb, var(--akzent) 12%, transparent); font-weight: 600; }
      .suchzeile { display: flex; align-items: center; gap: 6px; border: 1px solid var(--rand); border-radius: 20px; padding: 2px 10px; margin: 4px 0 8px; }
      .suchzeile ha-icon { --mdc-icon-size: 18px; color: var(--ink2); } .suchzeile input { border: 0; flex: 1; background: transparent; padding: 7px 2px; outline: none; color: var(--ink); font: inherit; font-size: 13px; min-width: 0; }
      .auswahl, .feld { border: 1px solid var(--rand); border-radius: 10px; background: transparent; color: var(--ink); font: inherit; font-size: 13px; padding: 5px 8px; min-width: 0; }
      .auswahl option { color: #000; } .feld.zahl { text-align: right; } .feld.zeit { width: 92px; } .feld.breit { flex: 1; min-width: 180px; } .feld.name { font-weight: 600; width: 160px; }
      .schalter { display: flex; align-items: center; gap: 8px; font-size: 13px; margin: 4px 0; cursor: pointer; } .schalter input[type="checkbox"] { flex: none; }
      .liste { display: flex; flex-direction: column; gap: 8px; }
      .rr { border: 1px solid var(--rand); border-left: 4px solid var(--grau); border-radius: 12px; padding: 8px 10px; background: var(--wash); }
      .rr.f-rot { border-left-color: var(--rot); } .rr.f-orange { border-left-color: var(--orange); } .rr.f-gruen { border-left-color: var(--gruen); } .rr.f-blau { border-left-color: var(--blau); }
      .rr.erledigt { background: transparent; opacity: .85; } .rr.erledigt .rr-kopf { align-items: center; }
      .rr-kopf { display: flex; gap: 10px; align-items: flex-start; } .rr-text { flex: 1; min-width: 0; }
      .rr-icon { --mdc-icon-size: 26px; flex: none; margin-top: 2px; } .rr.f-rot .rr-icon { color: var(--rot); } .rr.f-orange .rr-icon { color: var(--orange); } .rr.f-grau .rr-icon { color: var(--ink2); } .rr.f-gruen .rr-icon { color: var(--gruen); }
      .rr-wer { font-size: 15px; } .nummer { color: var(--ink2); font-size: 13px; font-variant-numeric: tabular-nums; }
      .rr-unter { font-size: 12.5px; color: var(--ink2); margin-top: 1px; }
      .rr-fuer { font-size: 12.5px; margin-top: 4px; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
      .stand-zeilen { display: flex; flex-direction: column; gap: 2px; margin-top: 5px; font-size: 12px; color: var(--ink2); } .stand-zeilen ha-icon { --mdc-icon-size: 14px; vertical-align: -2px; margin-right: 3px; }
      .notiz { font-size: 12.5px; margin-top: 4px; } .notiz ha-icon { --mdc-icon-size: 14px; vertical-align: -2px; margin-right: 3px; color: var(--ink2); }
      .mehr { border-top: 1px dashed var(--rand); margin-top: 6px; padding-top: 6px; }
      .mehr-zeile { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 5px 0; } .mehr-titel { font-size: 12px; color: var(--ink2); min-width: 120px; }
      .mehr-zeile .feld { flex: 1; min-width: 160px; }
      .frage { border: 1px solid var(--rot); border-radius: 10px; padding: 8px 10px; margin: 6px 0; font-size: 13px; }
      .rueckruf-knopf { background: var(--rot); border-color: var(--rot); }
      .spieler { border: 2px solid var(--akzent); border-radius: 12px; padding: 8px 10px; margin: 6px 0 10px; background: color-mix(in srgb, var(--akzent) 6%, transparent); }
      .sp-kopf { display: flex; align-items: center; gap: 8px; } .sp-kopf > ha-icon { color: var(--akzent); --mdc-icon-size: 24px; flex: none; }
      .sp-text { flex: 1; min-width: 0; display: flex; flex-direction: column; } .sp-text small { font-size: 12px; }
      .spieler audio { width: 100%; margin: 8px 0 2px; }
      .nachricht { border: 1px solid var(--rand); border-left: 4px solid var(--ink2); border-radius: 12px; padding: 8px 10px; }
      .nachricht.neu { border-left-color: var(--orange); background: var(--wash); } .nachricht.neu .rr-icon { color: var(--orange); }
      .nachricht.spielt { border-color: var(--akzent); }
      .tag-kopf { font-size: 12px; font-weight: 600; color: var(--ink2); margin: 12px 0 4px; text-transform: none; }
      .anrufe { display: flex; flex-direction: column; }
      .anruf { border-bottom: 1px solid var(--rand); } .anruf.auf { background: var(--wash); border-radius: 10px; }
      .anruf-zeile { display: flex; align-items: center; gap: 10px; width: 100%; border: 0; background: transparent; color: var(--ink); font: inherit; text-align: left; padding: 7px 4px; cursor: pointer; }
      .a-icon { --mdc-icon-size: 20px; flex: none; } .anruf.f-rot .a-icon { color: var(--rot); } .anruf.f-orange .a-icon { color: var(--orange); } .anruf.f-gruen .a-icon { color: var(--gruen); } .anruf.f-blau .a-icon { color: var(--blau); } .anruf.f-grau .a-icon { color: var(--ink2); }
      .a-text { flex: 1; min-width: 0; display: flex; flex-direction: column; } .a-wer { font-size: 14px; } .a-unter, .a-fuer { font-size: 12px; color: var(--ink2); }
      .a-zeit { font-size: 12px; color: var(--ink2); white-space: nowrap; font-variant-numeric: tabular-nums; }
      .sperr-hier { border: 1px solid var(--rand); border-radius: 10px; padding: 4px 8px; margin: 6px 0; } .sperr-hier h4 { margin-top: 4px; }
      .anruf .mehr { padding: 4px 8px 8px 34px; border-top: 0; margin-top: 0; }
      .person-karte { border: 1px solid var(--rand); border-radius: 12px; padding: 8px 10px; margin: 8px 0; } .person-karte.aus { opacity: .6; }
      .pk-kopf { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; } .pk-kopf > ha-icon { --mdc-icon-size: 26px; color: var(--akzent); }
      .pk-kopf .knopf { margin-left: auto; }
      .pk-zeile { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; margin: 6px 0; font-size: 13px; }
      .pk-titel { display: inline-flex; align-items: center; gap: 4px; min-width: 150px; font-size: 12px; color: var(--ink2); } .pk-titel ha-icon { --mdc-icon-size: 16px; }
      .wahl { display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--rand); border-radius: 14px; padding: 2px 10px 2px 6px; font-size: 12px; cursor: pointer; }
      .wahl.an { border-color: var(--akzent); background: color-mix(in srgb, var(--akzent) 10%, transparent); }
      .pk-neu { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin: 8px 0; }
      .raster { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 0 14px; }
      .formular { display: flex; flex-direction: column; gap: 6px; font-size: 13px; } .formular > label:not(.schalter) { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .speicherleiste { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; position: sticky; bottom: 0; background: var(--card-background-color, var(--ha-card-background, #fff)); padding: 10px 0; margin-top: 10px; border-top: 1px solid var(--rand); z-index: 2; }
      .speicherleiste.geaendert { border-top-color: var(--orange); }
      .tabelle-rahmen { overflow-x: auto; margin: 4px 0 8px; }
      table.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
      table.tbl th { text-align: left; font-size: 11px; color: var(--ink2); font-weight: 600; padding: 4px 6px; border-bottom: 1px solid var(--rand); white-space: nowrap; }
      table.tbl td { padding: 5px 6px; border-bottom: 1px solid var(--rand); vertical-align: top; } table.tbl .zuord { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
      ha-icon.mini { --mdc-icon-size: 14px; vertical-align: -2px; color: var(--ink2); }
      details.abschnitt { margin: 12px 0 4px; } details.abschnitt > summary { cursor: pointer; display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; list-style: none; padding: 4px 0; } details.abschnitt > summary::-webkit-details-marker { display: none; }
      details.abschnitt > summary ha-icon { --mdc-icon-size: 16px; color: var(--ink2); }
      /* ab 1.12.0: Fragezeichen und Zahnrad über der Karte, Bereiche direkt darunter */
      .pl-leiste { display: flex; justify-content: flex-end; align-items: center; gap: 2px; min-height: 32px; padding: 0 8px; }
      .pl-knopf { position: relative; flex: none; display: flex; align-items: center; justify-content: center; width: 40px; height: 32px; padding: 0; border: 0; border-radius: 8px; background: none; color: var(--ink2); cursor: pointer; --mdc-icon-size: 20px; }
      .pl-knopf:hover, .pl-knopf:focus-visible { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 10%, transparent); outline: none; }
      .pl-knopf.einst.an { color: #1976d2; } .pl-knopf.hilfe.an { color: var(--success-color, #43a047); }
      .pl-punkt { position: absolute; top: -2px; right: 4px; font-size: 20px; line-height: 1; color: var(--accent-color, #ff9800); }
      /* ab 1.13.4: Einstellungen blau statt orange (Rahmen, Kopf- und Fußzeile, offenes Zahnrad) – fester Wert, damit Weiß darauf gut lesbar bleibt */
      .pl { --pl-farbe: #1976d2; --pl-grund: color-mix(in srgb, var(--primary-text-color) 7%, var(--card-background-color, var(--ha-card-background, #fff)));
        margin: 0 8px 8px; border: 2px solid var(--pl-farbe); border-radius: 12px; overflow: hidden; background: var(--pl-grund); color: var(--ink); }
      .pl[hidden] { display: none; }
      .pl-hilfe { --pl-farbe: var(--success-color, #43a047); --pl-grund: color-mix(in srgb, var(--success-color, #43a047) 9%, var(--card-background-color, var(--ha-card-background, #fff))); }
      /* ab 1.13.3: Kopf- und Fußzeile in der Rahmenfarbe (gehören sichtbar zum Rahmen), Schrift weiß */
      .pl-zu { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 26px; padding: 2px 12px; border: 0; background: var(--pl-farbe); font: inherit; font-size: 13px; font-weight: 600; color: #fff; cursor: pointer; text-align: left; --mdc-icon-size: 16px; }
      .pl-zu span { flex: 1; min-width: 0; } .pl-zu b { flex: none; font-size: 13px; padding: 0 6px; }
      .pl-zu.unten { justify-content: center; font-weight: 500; } .pl-zu.unten b { padding: 0 6px 0 0; }
      .pl-inhalt { padding: 6px 12px 8px; } .pl-mz:empty { display: none; } .pl-mz { border-top: 1px solid var(--rand); }
      /* ab 1.13.0: Überschriften der Abschnitte als durchgehender Balken; ab 1.13.2 deutlich dunkler als Grund und Zeilen zum Schließen, damit sie den Bereich klar unterbrechen */
      .pl { --pl-kopf: color-mix(in srgb, var(--primary-text-color) 28%, var(--card-background-color, var(--ha-card-background, #fff))); }
      .pl-hilfe { --pl-kopf: color-mix(in srgb, var(--success-color, #43a047) 46%, var(--card-background-color, var(--ha-card-background, #fff))); }
      .pl-titel { margin: 10px -12px 4px; padding: 6px 12px; background: var(--pl-kopf); font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--ink); }
      .pl-hilfe .pl-inhalt { padding-top: 0; } .pl-hilfe [data-bteil]:first-child > .pl-titel { margin-top: 0; }
      /* ab 1.13.1: Einstellungen – Überschriften als Balken über die ganze Breite, Personen mit kräftigem Rahmen, Zuordnung mit schmaler erster Spalte */
      .pl-einst #einst-inhalt h4 { margin: 14px -12px 8px; padding: 6px 12px; background: var(--pl-kopf); font-size: 13.5px; }
      .pl-einst #einst-inhalt [data-bteil]:first-child > h4:first-child { margin-top: -6px; }
      .pl-einst .person-karte { border: 2px solid color-mix(in srgb, var(--primary-text-color) 38%, transparent); margin: 10px 0; }
      /* ab 1.13.5: feste Spalten – links die Bezeichnung (300 px, schmal 44 %), rechts der Inhalt, in jeder Tabelle an derselben Stelle.
         Kein min()/calc() mit Prozent und kein display:flex an der Zelle selbst: beides setzt die Spaltenbreite außer Kraft. */
      table.tbl.zu { table-layout: fixed; }
      table.tbl.zu th:first-child, table.tbl.zu td:first-child { width: 300px; padding-right: 14px; overflow-wrap: anywhere; }
      table.tbl.zu th, table.tbl.zu td { white-space: normal; }
      @media (max-width: 700px) { table.tbl.zu th:first-child, table.tbl.zu td:first-child { width: 44%; } }
      .pl details.erkl { margin: 0; padding: 0; border-top: 0; } .pl details.erkl summary { font-size: 14px; color: var(--ink); padding-top: 8px; padding-bottom: 8px; } .pl .erkl-text { font-size: 13.5px; }
      .pl details.erkl + details.erkl { margin-top: 0; border-top: 1px solid color-mix(in srgb, var(--pl-farbe) 18%, transparent); }
      .pl .speicherleiste { background: var(--pl-grund); }
      /* ab 1.15.0 wie in den übrigen peBs-Karten (Baustein PebsLeiste, Stand peBs YouTube-Serien 1.26.5): */
      /* Versionsnummer rechts in der Kopfzeile */
      .pl-zu .pl-version { flex: none; font-style: normal; font-weight: 400; font-size: 12px; opacity: .9; }
      /* (mit #hilfe/#einst, damit die Regeln vor dem Baustein PebsKlappen gelten) aufklappbare Zeilen hinterlegt: zugeklappt grau, aufgeklappt oben und unten in der Farbe des Bereichs (hellgrün bzw. hellblau), schmaler */
      .pl { --pl-zeile: color-mix(in srgb, var(--primary-text-color) 9%, var(--pl-grund)); --pl-zeile-offen: color-mix(in srgb, var(--pl-farbe) 26%, var(--pl-grund)); }
      :is(#hilfe, #einst) details > summary { background-color: var(--pl-zeile); }
      :is(#hilfe, #einst) details[open] > summary, :is(#hilfe, #einst) details[open]::after { background-color: var(--pl-zeile-offen); }
      :is(#hilfe, #einst) details[open]::after { border-top: 0; color: var(--ink); }
      #hilfe details.erkl > summary { margin: 0 -12px; padding: 4px 42px 4px 12px; min-height: 0; }
      #hilfe details > summary::after { right: 12px; }
      #hilfe details[open]::after { margin: 10px -12px 0; padding: 2px 42px 2px 12px; background-position: right 12px center; }
      #hilfe details > :not(summary) { margin-top: 8px; }
      #einst details[open]::after { padding-top: 2px; padding-bottom: 2px; }
      /* keine feinen Trennlinien mehr: die Balken und die hinterlegten Zeilen trennen schon */
      .pl details.erkl + details.erkl { border-top: 0; margin-top: 2px; }
      .pl-einst #einst-inhalt hr { display: none; } .pl-mz { border-top: 0; }
      /* kein Leerraum vor den Überschriften-Balken: der erste direkt unter der Kopfzeile, sonst 6 px */
      .pl-einst .pl-inhalt { padding-top: 0; }
      .pl-einst #einst-inhalt h4 { margin-top: 6px; }
      .pl-einst #einst-inhalt [data-bteil]:first-child > h4:first-child { margin-top: 0; }
      details.erkl { margin: 14px 0 4px; border-top: 1px solid var(--rand); padding-top: 6px; }
      details.erkl + details.erkl { margin-top: 4px; }
      details.erkl summary { cursor: pointer; display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--ink2); list-style: none; } details.erkl summary::-webkit-details-marker { display: none; }
      details.erkl summary ha-icon { --mdc-icon-size: 16px; } details.erkl[open] summary { color: var(--ink); }
      .erkl-text { font-size: 12.5px; line-height: 1.5; color: var(--ink); } .erkl-text p { margin: 6px 0; } .erkl-text ul, .erkl-text ol { padding-left: 18px; margin: 6px 0; }
      code { font-size: 11.5px; background: var(--wash); border-radius: 4px; padding: 0 4px; }
      @media (max-width: 520px) { .pk-titel { min-width: 100%; } .mehr-titel { min-width: 100%; } .feld.name { width: 120px; } .anruf .mehr { padding-left: 8px; } }
    `;
  }
}

if (!customElements.get("pebs-fritzbox-karte")) {
  customElements.define("pebs-fritzbox-karte", PebsFritzKarte);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "pebs-fritzbox-karte", name: "peBs FRITZ!Box-Infos", description: "Rückrufe nach verpassten Anrufen mit Meldung an die passende Person, Anrufliste der FRITZ!Box und Einstellungen", preview: false });
  console.info(`%c peBs FRITZ!Box-Infos ${VERSION} `, "background:#d5001c;color:#fff;border-radius:3px");
}
