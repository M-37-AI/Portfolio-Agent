// Portfolio Agent 2.0 – Oberflächen-Skript (D-Rams, 23.11.2026).
// Die Logik ist die des Skripts aus main (Video 01): dieselben Routen, dieselben Rechner, dieselben Schalter.
// Neu sind die Hülle (sieben Bereiche, Seitenköpfe mit Aussage und Hauptzahl, Kopfleiste) und die Bilder:
// sie zeichnen J-Timmers Bausteine (static/charts/*.js, window.Bausteine.<name>(el, daten, optionen)).

// --- Diskretionsmodus ------------------------------------------------------
// Verborgen wird, woraus sich der Depotwert zurueckrechnen liesse: Betraege und
// Stueckzahlen. Quoten, Kurse, Daten und Namen bleiben - eine Struktur ohne
// Betraege ist genau das, was man beim Bildschirmteilen zeigen will.
const VERBORGEN = '<span class="verborgen">•••</span>';
let diskret = localStorage.getItem("diskret") === "an";

// Rechner, die erst auf Knopfdruck etwas anzeigen, erfasst der Neuaufbau der
// Seite nicht: ihr Ergebnis steht schon da und gehoert zu keinem Lader. Beim
// Umschalten der Betraege blieb es deshalb offen stehen - genau das, was der
// Schalter verhindern soll. Wer ein solches Ergebnis zeichnet, hinterlegt
// hier, wie es sich wiederholen laesst.
const nachzeichner = new Map();
function merkeZeichnung(schluessel, zeichne) { nachzeichner.set(schluessel, zeichne); }

const eur = n => diskret ? VERBORGEN : (n == null ? "–" :
  n.toLocaleString("de-DE", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + "\u00A0€");
const stk = (n, s = 4) => diskret ? VERBORGEN : (n == null ? "–" :
  n.toLocaleString("de-DE", {maximumFractionDigits: s}));
// Kurse und Quoten sind auch im Diskretionsmodus sichtbar.
const kurs = (n, s = 2) => n == null ? "–" : n.toLocaleString("de-DE",
  {minimumFractionDigits: s, maximumFractionDigits: s});
const pct = (n, s = 2) => n == null ? "–" :
  (n * 100).toLocaleString("de-DE", {minimumFractionDigits: s, maximumFractionDigits: s}) + "\u00A0%";
// Ein Anteil, der nicht null ist, darf nie als "0 %" erscheinen: sonst sagt
// die Anzeige, eine Quelle trage nichts bei, obwohl sie beitraegt. Dasselbe
// Gebot wie bei der Durchschau, nur eine Stelle spaeter.
const pctKlein = n => {
  if (n == null) return "–";
  if (n > 0 && n < 0.001) return "<0,1\u00A0%";
  if (n < 0 && n > -0.001) return ">-0,1\u00A0%";
  return pct(n, 1);
};
// "1 Firmen" ist ein Schoenheitsfehler, den man jedes Mal liest. Eine Zeile
// Code dagegen liest man einmal.
const viele = (n, eins, mehrere) => `${n} ${n === 1 ? eins : mehrere}`;
const firmen = n => viele(n, "Firma", "Firmen");
const tag = t => t ? new Date(t).toLocaleDateString("de-DE") : "–";
const zeit = t => t ? new Date(t).toLocaleString("de-DE",
  {dateStyle: "short", timeStyle: "short"}) : "–";

// Wann zuletzt Daten hereinkamen. Der Stichtag im Seitenkopf sagt, von wann
// die Kurse sind; das hier sagt, wann der Rechner das letzte Mal nachgesehen
// hat. Bei einem Lauf, der nachts ausfaellt, gehen die beiden auseinander -
// und genau dann will man es sehen.
function zeigeImportstand(d) {
  const feld = document.getElementById("import-stand");
  if (!feld) return;
  const lauf = d.letzter_lauf;
  // Wann zuletzt abgerufen wurde, steht schon in der Kopfleiste. Hier nur, was schiefging.
  if (!lauf) { feld.textContent = "noch kein Abruf"; return; }
  feld.innerHTML = (lauf.status === "ok" ? "" : `Letzter Abruf <span class="marke frist">${roh(lauf.status)}</span> `)
    + (d.letzter_fehler ? `<span class="marke frist">Fehler beim Abruf</span>` : "");
}
const hole = async p => (await fetch(p)).json();
// --- Bausteine (J-Timmer) --------------------------------------------------
// Ein Bild wird gezeichnet, wenn sein Platz sichtbar ist; bei geänderter Breite
// noch einmal, denn die Bausteine messen die Breite beim Zeichnen.
const bildzeichner = new Map();
function zeichneBaustein(el, name, daten, optionen = {}) {
  if (!el) return null;
  const baustein = window.Bausteine && window.Bausteine[name];
  const zeichne = () => {
    if (!el.isConnected) { bildzeichner.delete(el); return; }
    if (!baustein) {
      el.innerHTML = `<div class="zustand fehler"><b>Bild fehlt</b><p>Der Baustein „${roh(name)}“ wurde nicht geladen. Seite neu laden.</p></div>`;
      return;
    }
    el.innerHTML = "";
    try { baustein(el, daten, {...optionen, diskret}); }
    catch (fehler) {
      el.innerHTML = `<div class="zustand fehler"><b>Bild konnte nicht gezeichnet werden</b><p>${roh(fehler.message)}</p></div>`;
      console.error(name, fehler);
    }
  };
  bildzeichner.set(el, zeichne);
  zeichne();
}
let breite_uhr = null, letzte_breite = innerWidth;
addEventListener("resize", () => {
  if (innerWidth === letzte_breite) return;
  letzte_breite = innerWidth;
  clearTimeout(breite_uhr);
  breite_uhr = setTimeout(() => bildzeichner.forEach((zeichne, el) => {
    if (el.offsetParent !== null) zeichne();
  }), 160);
});

// Ein Feld in einer Kennzahlleiste: Etikett, Wert, Erklärzeile.
const kz = (etikett, wert, neben = "") => `<div class="kz"><small>${etikett}</small><b>${wert ?? "–"}</b>${
  neben ? `<em>${neben}</em>` : ""}</div>`;
const setze = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
const QUELLNAME = {trade_republic: "Trade Republic", google_news: "Google News", sec_edgar: "SEC EDGAR"};
const tageBis = datum => Math.round((new Date(datum) - new Date(new Date().toDateString())) / 864e5);
const tageSeit = datum => Math.max(0, -tageBis(datum));
const kurzdatum = t => t ? new Date(t).toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit"}).replace(/\.?$/, ".") : "–";
const vz1 = q => q == null ? "–" : (q > 0 ? "+" : "") + pct(q, 1);
const uhrzeit = t => t ? new Date(t).toLocaleTimeString("de-DE", {hour: "2-digit", minute: "2-digit"}) : "";

const roh = s => String(s ?? "").replace(/[<>&]/g, z => ({"<":"&lt;",">":"&gt;","&":"&amp;"}[z]));

// Betraege und Stueckzahlen stecken auch im Fliesstext, den der Server
// formuliert ("Effektives Gewicht 12,50 % (1.234,56 EUR)"). Die Wortgrenze vor
// der Zahl ist der Punkt: ohne sie wuerde "NASDAQ100 EUR (Acc)" mitmaskiert,
// weil dort zufaellig Ziffern vor "EUR" stehen. Prozente, Tage und Anzahlen
// bleiben unberuehrt.
const GELD = /\b\d{1,3}(?:\.\d{3})*(?:,\d+)?\s*(?:EUR|€|St(?:ü|ue)ck)/g;
const text = s => {
  const t = roh(s);
  return diskret ? t.replace(GELD, '<span class="verborgen">•••</span>') : t;
};
const balken = (anteil, titel) =>
  `<div class="balken" title="${roh(titel)}"><i style="width:${
    Math.max(0, Math.min(100, anteil * 100)).toFixed(2)}%"></i></div>`;

function tabelle(el, kopf, zeilen, leerText = "Nichts vorhanden.") {
  const rahmen = el.closest(".rahmen");
  if (!zeilen.length) {
    rahmen.innerHTML = `<p class="leer">${roh(leerText)}</p>`;
    return;
  }
  rahmen.innerHTML = `<table id="${el.id}"></table>`;
  document.getElementById(el.id).innerHTML =
    "<thead><tr>" + kopf.map(k =>
      `<th class="${k.r ? "r " : ""}${k.k ?? ""}">${k.t}</th>`).join("") +
    "</tr></thead><tbody>" + zeilen.join("") + "</tbody>";
}

// --- Depot: Übersicht --------------------------------------------------------
// Der Stand oben in der Kopfleiste: wenige Felder, feine Trenner.
function zeigeStand(d) {
  const feld = (etikett, wert) => `<div class="statusfeld"><span class="etikett">${etikett}</span><b>${wert}</b></div>`;
  const ziel = document.getElementById("stand");
  if (!d.vorhanden) { ziel.innerHTML = feld("Stand", "kein Schnappschuss"); return; }
  const lauf = d.letzter_lauf;
  const punkt = !lauf ? "" : `<span class="punkt ${lauf.status === "ok" && !d.letzter_fehler ? "ok" : "fehler"}"></span>`;
  ziel.innerHTML = feld("Stichtag", tag(d.stichtag))
    + feld("Quelle", roh(QUELLNAME[d.quelle] ?? d.quelle))
    + feld("Firmen", firmen(d.firmen))
    + feld("Letzter Abruf", lauf ? `${punkt}${kurzdatum(lauf.am)}, ${uhrzeit(lauf.am)}` : "noch keiner");
}

async function ladePortfolio() {
  const d = await hole("/api/uebersicht");
  const held = document.getElementById("held");
  zeigeStand(d);
  zeigeImportstand(d);

  if (!d.vorhanden) {
    setze("kopf-depot", "Noch kein Schnappschuss");
    setze("kopf-depot-neben", roh(d.hinweis) + " ");
    setze("zahl-depot", "–");
    held.innerHTML = kz("Zustand", "–", roh(d.hinweis));
  } else {
    const b = d.buchgewinn;
    // Die Aussage oben ist der Buchgewinn als Quote: sie gilt auch im
    // Diskretionsmodus, und sie haengt nicht an der Zeitachse.
    setze("kopf-depot", b.quote == null ? `Dein Depot am ${tag(d.stichtag)}`
      : `Dein Depot liegt ${pct(Math.abs(b.quote), 1)} ${b.quote >= 0 ? "über" : "unter"} dem Einstand`);
    setze("kopf-depot-neben", "");
    setze("zahl-depot", eur(d.gesamtwert_eur));
    // Der Buchgewinn deckt nur die Positionen mit belastbarem Einstand ab.
    // Wieviel des Depots das ist, steht daneben - sonst waere die Summe eine
    // Aussage ueber ein Depot, das es so nicht gibt.
    // Die Quote steht schon im Seitenkopf, hier traegt der Betrag. Wie viel
    // Prozent auf Firmen zurueckgefuehrt sind, zeigt die Seite Durchschau.
    held.innerHTML =
      kz("Buchgewinn", b.eur == null ? "–" : diskret
          // Im Diskretionsmodus traegt die Quote die Leitzahl.
          ? `<span class="${vorzeichen(b.quote)}">${vz1(b.quote)}</span>`
          : `<span class="${vorzeichen(b.eur)}">${b.eur > 0 ? "+" : ""}${eur(b.eur)}</span>`,
        `${b.positionen} von ${b.positionen_gesamt} Positionen mit Einstand`);
  }
  ladeKennzahlen();
  ladeVerlauf();
  ladePositionsbild();
}

// Eine Fussnote fuer die ganze Depot-Seite: die Erklaerungen und Quellen, die
// vorher an jedem Bild einzeln standen.
const depotFuss = {verlauf: "", beitraege: "", positionen: ""};
function zeigeDepotFuss() {
  setze("depot-fuss", [depotFuss.verlauf, depotFuss.beitraege, depotFuss.positionen].filter(Boolean).join(" "));
}

// --- Positionen ----------------------------------------------------------------
// Was liegt im Depot, vor der Durchschau. Links der Rangbalken (J-Timmer,
// positionen.js), rechts jede Position als Zeile - vollstaendig, auch die
// kleinste, die im Bild nur ein Strich ist.
const ARTNAME = {aktie: "Aktie", fonds: "Fonds / ETF", unbekannt: "ohne Zuordnung"};
let positionsdaten = null;

async function ladePositionsbild() {
  const d = await hole("/api/positionen");
  const posten = (d.positionen || []).filter(p => p.gewicht != null);
  positionsdaten = {d, posten};
  if (!posten.length) {
    document.getElementById("positionsbilder").innerHTML = `<p class="leer">Keine Positionen.</p>`;
    tabelle(document.getElementById("positionstabelle"), [], [], "Keine Positionen.");
    return;
  }
  merkeZeichnung("positionsbild", zeichnePositionsbild);
  zeichnePositionsbild();
}

function zeichnePositionsbild() {
  if (!positionsdaten) return;
  const {d, posten} = positionsdaten;
  document.getElementById("positionen-stand").innerHTML =
    `${viele(posten.length, "Papier", "Papiere")} · ${eur(d.gesamtwert_eur)}`;
  zeichneBaustein(document.getElementById("positionsbilder"), "positionen", d, {ohneText: true});
  zeichnePositionstabelle(posten);
  depotFuss.positionen = `Positionen: Anteil am Wertpapierbestand vor der Durchschau, Kurse des Stichtags; blau = Einzelwert, türkis = Fonds oder ETF.`;
  zeigeDepotFuss();
}

// Jede Position eine Zeile, nach Gewicht sortiert - ohne Grenze und ohne Rest.
// Den Anteil zeigt der Rangbalken daneben; die Tabelle traegt, was er nicht
// zeigt: Art, Stueckzahl, Wert und Buchgewinn.
function zeichnePositionstabelle(posten) {
  const sortiert = [...posten].sort((a, b) => b.gewicht - a.gewicht);
  const ergebnis = p => p.buchgewinn_quote == null
    ? `<span class="stand" title="${roh(p.entwicklung_warnung || "kein Einstand erfasst")}">kein Einstand</span>`
    : `<span class="pille ${p.buchgewinn_quote >= 0 ? "plus" : "minus"}">${vz1(p.buchgewinn_quote)}</span><span
        class="zweitwert nur-absolut">${p.buchgewinn_eur > 0 ? "+" : ""}${eur(p.buchgewinn_eur)}</span>`;
  tabelle(document.getElementById("positionstabelle"),
    [{t: "Papier"}, {t: "Wert", r: 1, k: "nur-absolut"}, {t: "Buchgewinn", r: 1}],
    sortiert.map(p => `<tr>
      <td class="haupt">${roh(p.name)}<span class="unter">${ARTNAME[p.art] || ARTNAME.unbekannt}${
        p.stueck != null ? `<span class="nur-absolut"> · ${stk(p.stueck)} Stück</span>` : ""}</span></td>
      <td class="r zahl nur-absolut">${eur(p.wert_eur)}</td>
      <td class="r">${ergebnis(p)}</td></tr>`), "Keine Positionen.");
}


// --- Zeitachse ----------------------------------------------------------------
// Bild: wertentwicklung.js (J-Timmer), oben der Index, darunter der Depotwert
// in Euro mit gemeinsamem Fadenkreuz. Im Diskretionsmodus faellt das Euro-Feld weg.
//
// Bekannte Datenfehler: eine Strecke wird im Bild schraffiert, Kennzahlen, deren
// Zeitraum sie beruehrt, stehen als "nicht belastbar" da, ohne Signalfarbe.
// Eintrag: {von: "JJJJ-MM-TT", bis: "JJJJ-MM-TT", text: "...", kurz: "..."}.
// Leer seit 26.11.2026: Der einzige Eintrag (Kursreihe MindBio) betraf nur Nikos
// Depot; fuers Video ist MindBio aus der Datenbank portfolio_agent_video entfernt.
const DATENFEHLER = [];
const beruehrtFehler = (von, bis) => DATENFEHLER.filter(f => von && bis && f.von <= bis && f.bis >= von);

async function ladeVerlauf() {
  const el = document.getElementById("verlauf");
  const d = await hole("/api/zeitachse");
  if (!d.vorhanden) {
    el.innerHTML = `<div class="zustand"><b>Noch keine Zeitachse</b><p>${roh(d.hinweis)}</p></div>`;
    setze("verlauf-hinweis", "");
    return;
  }
  const fehlerGesamt = beruehrtFehler(d.gemessen_ab, d.bis);
  const unsicher = liste => liste.length ? liste.map(f => f.kurz).join("; ") : "";
  document.getElementById("kz-rendite").innerHTML =
    kz("Rendite p. a.", d.geldgewichtet_jaehrlich != null
        ? `<span class="${vorzeichen(d.geldgewichtet_jaehrlich)}">${vz1(d.geldgewichtet_jaehrlich)}</span>` : "–",
       "geldgewichtet");
  setze("verlauf-zeitraum", `${tag(d.gemessen_ab)} – ${tag(d.bis)}`);

  zeichneBaustein(el, "wertentwicklung", d,
    {datenfehler: DATENFEHLER.map(({von, bis, text}) => ({von, bis, text})), ohneText: true});

  setze("verlauf-hinweis", fehlerGesamt.length
    ? `<span class="datenfehler-hinweis">* nicht belastbar</span> · Schraffur = ${roh(unsicher(fehlerGesamt))}` : "");
  // Erklaerung, Quelle und Warnungen gesammelt in die Fussnote der Seite
  depotFuss.verlauf = `Wertentwicklung: Linie zeitgewichtet, Start = 100, logarithmisch; unteres Feld Depotwert in €, Säulen Einzahlungen der Woche. Quelle: Depot-Schnappschüsse und Kurse des Brokers, wöchentlich, eigene Rechnung. `
    + roh(d.hinweis) + " " + d.warnungen.map(roh).join(" ");
  zeigeDepotFuss();
}

// Konzentration und Ergebnisbeitrag. Die effektive Anzahl steht vorn, weil sie
// die Frage beantwortet, die die blosse Zahl der Namen offenlaesst.
async function ladeKennzahlen() {
  const d = await hole("/api/kennzahlen");
  const leiste = document.getElementById("kennzahlenleiste");
  const ziel = document.getElementById("beitraege");
  if (!d.vorhanden) { leiste.innerHTML = ""; ziel.innerHTML = ""; return; }

  const k = d.konzentration.nach_durchschau;
  leiste.innerHTML =
    kz("Firmen", k ? k.anzahl : "–", k && k.effektive_anzahl != null
        ? `effektiv ${zahl1(k.effektive_anzahl)} Namen` : "über alle Fonds und Direktbestände")
    + kz("Größte Firma", k ? pct(k.groesste, 1) : "–", "des Depots")
    + kz("Top 5 / Top 10", k ? `${pct(k.top_fuenf, 1)} <span class="stand" style="font-weight:400">/</span> ${pct(k.top_zehn, 1)}` : "–",
        "nach Durchschau");

  const b = d.beitraege;
  const kurz = document.getElementById("beitrag-kurz");
  if (!b.posten.length) {
    kurz.textContent = "kein Einstand erfasst";
    ziel.innerHTML = `<p class="leer">Zu keiner Position ist ein Einstand erfasst.</p>`;
    setze("beitraege-hinweis", "");
    return;
  }

  // Die Kurzfassung im Klappkopf: wer nicht aufklappt, soll trotzdem wissen,
  // worum es geht. Ein zugeklappter Block ohne Inhaltsangabe ist eine Tuer
  // ohne Schild.
  const groesster = b.posten[0];
  kurz.innerHTML = groesster
    ? `${roh(groesster.name)} trägt <span class="zahl ${vorzeichen(groesster.beitrag)}">${
        vorzeichenText(groesster.beitrag)}</span> von <span class="zahl ${
        vorzeichen(b.rendite_gesamt)}">${vorzeichenText(b.rendite_gesamt)}</span>`
    : "";

  // Bild: beitraege.js (J-Timmer) - dieselbe Auswahl wie bisher, 5 Treiber,
  // 3 Bremsen, der Rest als eine Zeile, darunter die Summe als Probe.
  zeichneBaustein(ziel, "beitraege", b, {ohneText: true});
  // Nur wenn die Probe nicht aufgeht, steht etwas direkt am Bild; der Rest geht in die Fussnote.
  setze("beitraege-hinweis", b.probe_geht_auf ? "" : "<strong>Die Beiträge addieren sich nicht zur Gesamtrendite.</strong>");
  depotFuss.beitraege = `Woran lag das Ergebnis: Beitrag jeder Position zur Gesamtrendite in Prozentpunkten, rechts ihre eigene Rendite. ${b.warnungen.map(roh).join(" ")}`;
  zeigeDepotFuss();
}

// Gewinn und Verlust tragen ihr Vorzeichen im Text; die Farbe ist die zweite,
// redundante Auskunft und traegt die Aussage nie allein.
const vorzeichen = n => n == null ? "" : n > 0 ? "gewinn" : n < 0 ? "verlust" : "";
const vorzeichenText = q => (q > 0 ? "+" : "") + pct(q);

// --- Risikoprofil ---------------------------------------------------------
// Bild: risikoprofil.js (J-Timmer) - eine Skala 0 bis 100 mit den vier Stufen,
// darauf die Note und die fuenf Felder; die Skala jeder Messung im Tooltip.
const FELD_MIT_ARTIKEL = {Konzentration: "die Konzentration", Schwankung: "die Schwankung",
  Gleichlauf: "der Gleichlauf", Substanz: "die Substanz", Einseitigkeit: "die Einseitigkeit"};

function zeigeProfil(p) {
  const ziel = document.getElementById("risikoprofil");
  const stand = document.getElementById("profil-stand");
  const fuss = document.getElementById("profil-hinweis");
  if (!p || p.punkte === null) {
    ziel.innerHTML = `<div class="zustand"><b>Nicht messbar</b><p>Ohne Durchschau gibt es keine Zahlen.</p></div>`;
    stand.textContent = ""; fuss.textContent = "";
    setze("kopf-risiko", "Das Risikoprofil ist noch nicht messbar");
    setze("zahl-risiko", "–"); setze("zahl-risiko-neben", "");
    return;
  }
  zeichneBaustein(ziel, "risikoprofil", p, {ohneText: true});
  stand.textContent = `${p.gemessene_felder} von ${p.felder_gesamt} Feldern messbar`
    + ((p.nicht_messbar || []).length ? ` · ohne ${p.nicht_messbar.join(", ")}` : "");
  fuss.textContent = (p.hinweise || []).join(" ");

  // Der Seitenkopf: Note und das Feld, das am meisten wiegt.
  const staerkstes = p.felder.filter(f => f.punkte != null).sort((a, b) => b.punkte - a.punkte)[0];
  setze("kopf-risiko", `Das Risiko ist ${roh(p.stufe)}` + (staerkstes
    ? `, am stärksten wiegt ${roh(FELD_MIT_ARTIKEL[staerkstes.name] || staerkstes.name)}` : ""));
  setze("zahl-risiko", `${p.punkte}<span class="einheit">von 100</span>`);
  setze("zahl-risiko-neben", `<span class="pille ${/erhöht|hoch/.test(p.stufe) ? "warn" : "blau"}">${roh(p.stufe)}</span>`);
}

// --- Hinweise -------------------------------------------------------------
// Nach Schaerfe sortiert. Die ersten vier stehen offen, der Rest unter einer
// Klappe: acht Bloecke untereinander liest niemand, und der wichtigste steht
// dann so weit oben wie der unwichtigste.
const FELDWORT = {konzentration: "Konzentration", schwankung: "Schwankung",
  gleichlauf: "Gleichlauf", substanz: "Substanz", einseitigkeit: "Einseitigkeit"};

function hinweisBlock(h, rang) {
  const stufe = h.schaerfe >= 2 ? "scharf" : h.schaerfe >= 1.3 ? "" : "mild";
  return `<div class="hzeile ${stufe}">
      <span class="hrang">${rang}</span>
      <div class="hkopf"><b>${text(h.titel)}</b><span class="hfeld">${FELDWORT[h.feld] || roh(h.feld)}</span></div>
      <div class="htext">${text(h.bedeutung)}<span class="hlage-leise"> ${text(h.lage)}</span></div>
      <div class="hfrage">${text(h.frage)}</div>
    </div>`;
}

function zeigeHinweise(liste) {
  const ziel = document.getElementById("hinweisliste");
  document.getElementById("hinweis-bilanz").textContent = liste.length
    ? viele(liste.length, "Hinweis", "Hinweise") : "";
  if (!liste.length) {
    ziel.innerHTML = `<p class="fussnote">Keine Depotregel reißt eine Schwelle.
      Was geprüft wurde, steht unter „Alle geprüften Regeln“.</p>`;
    return;
  }
  // Alle, nicht die ersten fuenf. In einer eigenen Spalte ist Platz, und ein
  // Hinweis, der zugeklappt ist, faellt niemandem auf - das ist das Gegenteil
  // von dem, wozu er dasteht.
  ziel.innerHTML = liste.map((h, i) => hinweisBlock(h, i + 1)).join("");
}

// --- Simulation -----------------------------------------------------------
function simZeile(w) {
  const form = (x) => {
    if (x === null || x === undefined) return "–";
    if (w.einheit === "%") return pct(x);
    if (w.einheit === "EUR") return eur(x);
    if (w.name === "Firmen") return String(Math.round(x));
    if (w.name === "Gewichtetes Beta") return zahl2(x);
    return zahl1(x);
  };
  // Nicht zusaetzlich "nur-absolut": eur() verbirgt den Betrag schon selbst,
  // und beides zusammen liess die Zeile ganz verschwinden.
  // Ob eine Aenderung guenstig ist, haengt an der Richtung: mehr Streuung ist
  // breiter, mehr Klumpen ist enger. Was sich nicht einordnen laesst, bleibt grau.
  const breiter = w.name === "Effektive Anzahl" || w.name === "Firmen";
  const neutral = w.name === "Depotwert";
  let klasse = "gleich";
  if (!neutral && w.abstand !== null && Math.abs(w.abstand) > 1e-9) {
    klasse = (breiter ? w.abstand > 0 : w.abstand < 0) ? "besser" : "schlechter";
  }
  const wechsel = w.bemerkung_nachher && w.bemerkung_nachher !== w.bemerkung_vorher
    ? ` <span class="ruhig">${roh(w.bemerkung_nachher)}</span>` : "";
  return `<tr>
    <td>${roh(w.name)}${w.bemerkung_vorher ? ` <span class="ruhig">${roh(w.bemerkung_vorher)}</span>` : ""}</td>
    <td class="zahl blass">${form(w.vorher)}</td>
    <td class="pfeil">→</td>
    <td class="zahl ${klasse}">${form(w.nachher)}${wechsel}</td></tr>`;
}

const LAGEWORT = {gerechnet: "", uebernommen: "übernommen", teilweise: "teils übernommen"};

// Drei Zahlen, die dem Betrag einen Bezugspunkt geben. Ohne sie steht da
// nur "86,2 % in den Vereinigten Staaten", und niemand weiss, ob 2.000 Euro
// dafuer viel sind.
function simKennzeile(d) {
  const depot = (d.werte.find(w => w.name === "Depotwert") || {}).nachher;
  const posten = d.position || {};
  const anteilText = posten.bestandteile > 1
    ? `verteilt auf ${posten.bestandteile} Titel`
    : "als eine Position";

  let uebertext;
  if (posten.bestandteile > 1) {
    uebertext = d.ueberschneidung > 0
      ? "Anteil des Betrags, der in Firmen fließt, die schon im Depot liegen"
      : "Keine der Firmen des Fonds liegt bereits im Depot";
  } else if (posten.im_depot) {
    uebertext = "Diese Position liegt bereits im Depot - der Kauf stockt auf";
  } else {
    uebertext = "Neue Firma im Depot";
  }

  // Liegt der eingegebene Betrag schon darueber, ist die Regel nicht mehr
  // Spielraum, sondern gerissen. Beides gleich zu beschriften waere die
  // Auskunft, die der Rechner gerade geben soll.
  const erste = (d.spielraum || [])[0];
  const darueber = erste && erste.ab_betrag_eur <= posten.betrag_eur;
  const spielText = erste
    ? `<div class="gross">${eur(erste.ab_betrag_eur)}</div>
       <div class="unterzeile">${darueber
         ? `schon überschritten: ${roh(erste.regel)}`
         : `dann reißt: ${roh(erste.regel)}`}</div>`
    : `<div class="gross">–</div>
       <div class="unterzeile">Keine der heute erfüllten Regeln kippt, auch nicht
         beim Zehnfachen des Depotwerts.</div>`;

  return `<div class="simkennzeile">
    <div class="simkennzahl">
      <div class="beschriftung">Gewicht nach dem Kauf</div>
      <div class="gross">${pct(d.gewicht_danach)}</div>
      <div class="unterzeile">${eur(posten.betrag_eur)} ${anteilText},
        Depot dann ${eur(depot)}</div>
    </div>
    <div class="simkennzahl">
      <div class="beschriftung">Davon schon im Depot</div>
      <div class="gross">${pct(d.ueberschneidung)}</div>
      <div class="unterzeile">${uebertext}</div>
    </div>
    <div class="simkennzahl">
      <div class="beschriftung">Erste Regel kippt ab</div>
      ${spielText}
    </div>
  </div>`;
}

// Welche Depotregeln der Kauf verschiebt. Das verbindet den Rechner mit der
// Bewertung weiter oben: dort steht, was auffaellt, hier, was der Kauf daran
// aendert. Regeln, die die Simulation nicht nachrechnet (Kassenreichweite,
// Gleichlauf), stehen nicht darin.
function simRegeln(d) {
  const r = d.regeln || {};
  const bloecke = [
    ["kippt", "✕", "reißt durch den Kauf", r.neu_gerissen || []],
    ["heilt", "✓", "wäre danach wieder erfüllt", r.geheilt || []],
    ["bleibt", "•", "war schon gerissen und bleibt es", r.weiter_gerissen || []],
  ].filter(b => b[3].length);

  const spielraum = (d.spielraum || []).slice(1);
  if (!bloecke.length && !spielraum.length) return "";

  const liste = bloecke.map(([klasse, zeichen, wort, namen]) => namen.map(n =>
    `<li class="regelzeile ${klasse}"><span class="zeichen">${zeichen}</span>
      <span>${roh(n)} <span class="nachsatz">${wort}</span></span></li>`).join("")
  ).join("");

  const weitere = spielraum.map(e =>
    `<li class="regelzeile"><span class="zeichen">·</span>
      <span>${roh(e.regel)} <span class="nachsatz">ab ${eur(e.ab_betrag_eur)}</span></span></li>`
  ).join("");

  return `<div class="simband">
    <div><h3 class="ausklapptitel">Was der Kauf an den Regeln ändert</h3>
      <div class="rahmen">${liste
        ? `<ul class="regelliste">${liste}</ul>`
        : `<p class="fussnote">Keine der geprüften Regeln ändert ihren Stand.</p>`}</div></div>
    <div><h3 class="ausklapptitel">Spielraum der übrigen Regeln</h3>
      <div class="rahmen">${weitere
        ? `<ul class="regelliste">${weitere}</ul>`
        : `<p class="fussnote">Darüber hinaus kippt keine weitere Regel.</p>`}</div></div>
  </div>`;
}

function zeigeSimulation(d) {
  const ziel = document.getElementById("simulationsergebnis");
  if (d.fehler) { ziel.innerHTML = `<p class="fussnote">${text(d.fehler)}</p>`; return; }
  // Dieselbe Antwort noch einmal zu zeichnen kostet nichts und haelt die
  // Betraege am Schalter: die Rechnung selbst steckt in d, nicht im Aufruf.
  merkeZeichnung("simulation", () => zeigeSimulation(d));
  const vor = d.profil_vorher, nach = d.profil_nachher;
  const felder = vor.felder.map((f, i) => {
    const b = nach.felder[i];
    const lage = LAGEWORT[d.feldlage[f.schluessel]] || "";
    const gleich = f.punkte === null || b.punkte === null
      || Math.abs(b.punkte - f.punkte) < 0.05;
    const klasse = gleich ? "gleich" : (b.punkte < f.punkte ? "besser" : "schlechter");
    return `<tr><td>${roh(f.name)}${lage ? ` <span class="ruhig">${lage}</span>` : ""}</td>
      <td class="zahl blass">${f.punkte === null ? "–" : Math.round(f.punkte)}</td>
      <td class="pfeil">→</td>
      <td class="zahl ${klasse}">${b.punkte === null ? "–" : Math.round(b.punkte)}</td></tr>`;
  }).join("");
  // Bild: simulation.js (J-Timmer) - heute und nach dem Kauf auf derselben
  // Skala, Note und fuenf Felder. Die Tabellen darunter bleiben.
  ziel.innerHTML = `
    <div class="chart chart-simulation simgrafik"></div>
    ${simKennzeile(d)}
    ${simRegeln(d)}
    <div class="simband">
      <div><h3 class="ausklapptitel">Kennzahlen</h3>
        <div class="rahmen rollbar"><table class="simtabelle">
          <thead><tr><th></th><th class="zahl">heute</th><th></th><th class="zahl">danach</th></tr></thead>
          ${d.werte.map(simZeile).join("")}</table></div></div>
      <div><h3 class="ausklapptitel">Felder des Profils</h3>
        <div class="rahmen rollbar"><table class="simtabelle">
          <thead><tr><th></th><th class="zahl">heute</th><th></th><th class="zahl">danach</th></tr></thead>
          ${felder}</table></div></div>
    </div>
    ${d.zugang_gesamt > 1 ? `<p class="fussnote">Eingerechnet als ${d.zugang_gesamt}
       Posten, größte: ${d.zugang.slice(0, 5).map(z => roh(z.name)).join(", ")}.</p>` : ""}
    <p class="fussnote">${[...d.aufloesung, ...d.hinweise].map(h => text(h)).join(" ")}</p>`;
  zeichneBaustein(ziel.querySelector(".simgrafik"), "simulation", d);
}

// Vorschlaege zum getippten Namen. Der Server sucht in dem, was das Depot
// kennt; was er nicht findet, laesst sich trotzdem eingeben - dann rechnet
// die Simulation mit Sektor und Land von Hand.
let sim_suchlauf = null;
document.getElementById("sim-name").addEventListener("input", e => {
  const begriff = e.target.value.trim();
  clearTimeout(sim_suchlauf);
  if (begriff.length < 2) return;
  sim_suchlauf = setTimeout(async () => {
    try {
      const d = await hole(`/api/wertpapiersuche?q=${encodeURIComponent(begriff)}`);
      document.getElementById("sim-namen").innerHTML = (d.treffer || [])
        .map(t => `<option value="${roh(t.name)}">${t.art === "fonds" ? "Fonds" : "Aktie"}</option>`)
        .join("");
    } catch (fehler) { /* ohne Vorschlaege tippt es sich auch */ }
  }, 220);
});

document.getElementById("sim-rechnen").onclick = async e => {
  const meldung = document.getElementById("sim-meldung");
  const betrag = Number(document.getElementById("sim-betrag").value);
  const name = document.getElementById("sim-name").value.trim();
  if (!name) { meldung.textContent = "Name fehlt."; return; }
  if (!betrag) { meldung.textContent = "Betrag fehlt."; return; }
  e.target.disabled = true; meldung.textContent = "rechnet …";
  try {
    const antwort = await fetch("/api/simulation", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        name: name,
        betrag_eur: betrag,
        art: document.getElementById("sim-art").value,
        sektor: document.getElementById("sim-sektor").value.trim(),
        land: document.getElementById("sim-land").value.trim(),
      }),
    });
    const d = await antwort.json();
    meldung.textContent = antwort.ok ? "" : (d.fehler || "nicht möglich");
    if (antwort.ok) zeigeSimulation(d);
  } catch (fehler) {
    meldung.textContent = String(fehler);
  } finally {
    e.target.disabled = false;
  }
};

async function ladeAnalyse() {
  const d = await hole("/api/analyse");
  zeigeProfil(d.risikoprofil);
  zeigeHinweise(d.hinweise || []);
  const karten = document.getElementById("analyse-kennzahlen");
  const liste = document.getElementById("befundliste");
  const k = d.kennzahlen;
  const karte = (b, w, n = "") => `<div class="karte"><div class="beschriftung">${b}</div>
    <div class="wert">${w ?? "–"}</div>${n ? `<div class="neben">${n}</div>` : ""}</div>`;
  karten.innerHTML = k ? [
    karte("Größte Firma", k.groesste_firma ? pct(k.groesste_firma.gewicht) : "–",
          k.groesste_firma ? roh(k.groesste_firma.name) : ""),
    karte("Top 5", pct(k.top_fuenf), `Top 10: ${pct(k.top_zehn)}`),
    karte("Effektive Anzahl", zahl1(k.effektive_anzahl),
          `${firmen(k.firmen)} nach Durchschau · ${zahl1(k.effektive_anzahl_positionen)} auf ${
            viele(k.positionen, "Position", "Positionen")}`),
    karte("Größter Sektor", k.spitzen.sektor ? pct(k.spitzen.sektor.gewicht) : "–",
          k.spitzen.sektor ? `${roh(k.spitzen.sektor.name)} · ${firmen(k.spitzen.sektor.firmen)}` : ""),
    karte("Größtes Land", k.spitzen.land ? pct(k.spitzen.land.gewicht) : "–",
          k.spitzen.land ? `${roh(k.spitzen.land.name)} · ${firmen(k.spitzen.land.firmen)}` : ""),
    karte("Direkt gehalten", pct(k.direkt), `${pct(1 - k.direkt)} über Fonds · ${pct(k.aufloesung)} aufgelöst`),
  ].join("") : `<div class="karte"><div class="beschriftung">Depot</div><div class="neben">${roh(d.hinweis || "kein Schnappschuss")}</div></div>`;

  zeigeManagement(d.management);

  const b = d.bilanz;
  const teile = [];
  if (b.frist) teile.push(viele(b.frist, "Frist", "Fristen"));
  if (b.beachten) teile.push(`${b.beachten} zu beachten`);
  if (b.hinweis) teile.push(viele(b.hinweis, "Hinweis", "Hinweise"));
  const depotbefunde = d.befunde.filter(
    f => f.bereich === "depot" && f.dringlichkeit !== "frist").length;
  document.getElementById("befund-bilanz").innerHTML =
    (teile.length ? teile.join(" · ") : "keine Befunde")
    + (depotbefunde
        ? ` · ${viele(depotbefunde, "Depotbefund steht", "Depotbefunde stehen")} oben unter „Was auffällt“`
        : "")
    + (d.stichtag ? ` · Stand ${tag(d.stichtag)}` : "");

  const BEREICH = {depot: "Depot", steuer: "Steuer", betrieb: "Betrieb"};
  const STUFE = {frist: "Frist", beachten: "Beachten", hinweis: "Hinweis"};
  // Was links schon als Satz steht, steht hier nicht noch einmal: die
  // Depotbefunde SIND die Hinweise, nur in anderen Worten. Uebrig bleiben
  // Steuer und Betrieb - und jede Frist, die laeuft, denn eine Frist darf
  // kein Filter verschlucken.
  const uebrig = d.befunde.filter(
    f => f.bereich !== "depot" || f.dringlichkeit === "frist");
  liste.innerHTML = uebrig.length ? uebrig.map(f => `
    <div class="hzeile befundzeile ${f.dringlichkeit}">
      <span class="marke ${{frist: "frist", beachten: "warn"}[f.dringlichkeit] || "schlicht"}">${STUFE[f.dringlichkeit]}</span>
      <div class="hkopf"><b>${text(f.titel)}</b><span class="hfeld">${BEREICH[f.bereich] || roh(f.bereich)}</span></div>
      <div class="htext">${text(f.text)}</div>
      <div class="hschritt">${f.naechster_schritt ? roh(f.naechster_schritt) : f.schwelle ? "Schwelle: " + roh(f.schwelle) : ""}</div>
    </div>`).join("") : "";

  const erfuellt = d.regeln.filter(r => r.bestanden === true).length;
  const gerissen = d.regeln.filter(r => r.bestanden === false).length;
  const offen = d.regeln.filter(r => r.bestanden === null).length;
  document.getElementById("regel-bilanz").textContent =
    `${d.regeln.length} Regeln · ${erfuellt} erfüllt · ${gerissen} gerissen` + (offen ? ` · ${offen} nicht prüfbar` : "");
  // Drei Spalten statt vier: in der halben Seitenbreite lief die vierte
  // hinaus, und "Ist" ohne "Schwelle" ist keine Auskunft. Beide stehen jetzt
  // uebereinander in einer Zelle - dieselben zwei Zahlen, halb so breit.
  tabelle(document.getElementById("regeltabelle"),
    [{t: "Status"}, {t: "Regel"}, {t: "Ist"}, {t: "Schwelle"}],
    d.regeln.map(r => `<tr class="regel ${r.bestanden === true ? "ok" : r.bestanden === false ? "gerissen" : "offen"}">
      <td class="statuszelle"><span class="zellinhalt"><i class="status"></i>${
        r.bestanden === true ? "erfüllt" : r.bestanden === false ? "gerissen" : "offen"}</span></td>
      <td class="haupt regelname">${roh(r.name)}<span class="einheit">${BEREICH[r.bereich] || roh(r.bereich)}</span></td>
      <td class="istzelle">${pegel(r)}<span class="istwert">${roh(r.ist)}</span></td>
      <td class="schwellzelle">${roh(r.schwelle)}</td>
    </tr>`), "Keine Regeln.");
  ladeZiel();
}

// Der Kommentar: gespeicherter Text eines Modells, mit Datum und Modellname.
// Ein kleiner Markdown-Leser reicht - Ueberschriften, Listen, Absaetze, fett.
// Jede Ueberschrift beginnt einen eigenen Abschnitt. Vorher war das Ergebnis
// eine flache Folge, die in zwei Spalten floss - und weil eine Ueberschrift
// ihren Absatz nicht verlassen darf, landeten zwei Abschnitte links und drei
// rechts. Die linke Spalte war dann ein Viertel leer.
// Als eigene Kaesten legt sie ein Raster nebeneinander, und jeder ist so hoch
// wie sein Text.
function markdown(text) {
  const zeilen = roh(text).split("\n");
  let html = "", liste = false, absatz = [], offen = false;
  // Fett wird erst ausgezeichnet, wenn der Absatz vollstaendig ist. Zeile fuer
  // Zeile ging es nicht: ein **fetter Ausdruck**, der ueber einen
  // Zeilenumbruch laeuft, blieb unerkannt und die Sternchen standen im Text.
  // [Wort](adresse) wird zum Verweis - das Briefing belegt damit jede Aussage
  // an der Meldung, aus der sie stammt. Nur http und https: der Text kommt
  // aus einem Modell, und aus einem Modelltext soll kein javascript: werden.
  // Entschaerft ist er an dieser Stelle schon, roh() lief vor der Zerlegung.
  const verweisen = t => t.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
    // roh() laesst Anfuehrungszeichen stehen; im Attribut waeren sie ein Ausgang.
    (_, wort, adresse) =>
      `<a href="${adresse.replace(/"/g, "&quot;")}" target="_blank" rel="noopener">${wort}</a>`);
  const auszeichnen = t => verweisen(t.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"));
  const schliesseAbsatz = () => {
    if (absatz.length) { html += `<p>${auszeichnen(absatz.join(" "))}</p>`; absatz = []; }
  };
  const schliesseListe = () => { if (liste) { html += "</ul>"; liste = false; } };
  const schliesseAbschnitt = () => { if (offen) { html += "</section>"; offen = false; } };
  for (const z of zeilen) {
    const t = z.trim();
    if (/^#{2,4}\s/.test(t)) {
      schliesseAbsatz(); schliesseListe(); schliesseAbschnitt();
      html += `<section class="kabschnitt"><h4>${auszeichnen(t.replace(/^#+\s*/, ""))}</h4>`;
      offen = true;
    }
    else if (/^[-*•]\s/.test(t)) { schliesseAbsatz(); if (!liste) { html += "<ul>"; liste = true; } html += `<li>${auszeichnen(t.replace(/^[-*•]\s*/, ""))}</li>`; }
    else if (!t) { schliesseAbsatz(); schliesseListe(); }
    else absatz.push(t);
  }
  schliesseAbsatz(); schliesseListe(); schliesseAbschnitt();
  return html;
}

async function ladeKommentar() {
  const d = await hole("/api/kommentar?art=manager");
  const el = document.getElementById("kommentar");
  const knopf = document.getElementById("kommentar-erstellen");
  knopf.hidden = !d.modell_bereit;
  document.getElementById("kommentar-hinweis").textContent = d.modell_bereit
    ? `Modell laut .env: ${d.modell}. Der Text stützt sich auf die Zahlen dieser Seite zum Stand des Kommentars und wird mit ihnen gespeichert.`
    : `Kein Modell konfiguriert (${d.grund}). Ein Kommentar lässt sich auch von Hand ablegen: uv run skripte/kommentar.py --aus-datei text.md --modell "…".`;
  if (!d.kommentar) {
    el.innerHTML = `<p class="leer">Noch kein Kommentar.</p>`;
    document.getElementById("kommentar-stand").textContent = "";
    baueInhalt();
    return;
  }
  const k = d.kommentar;
  document.getElementById("kommentar-stand").textContent = `vom ${tag(k.datum)} · ${k.modell}`;
  el.innerHTML = `<div class="blatttext">${markdown(k.text)}</div>` + (k.hinweise.length
    ? `<div class="hinweisfeld nein">Prüfung des Textes: ${k.hinweise.map(roh).join(" · ")}</div>` : "");
  baueInhalt();
}

document.getElementById("kommentar-erstellen").onclick = async e => {
  const knopf = e.currentTarget;
  const meldung = document.getElementById("kommentar-meldung");
  knopf.disabled = true;
  meldung.textContent = "das Modell schreibt …";
  try {
    const antwort = await fetch("/api/kommentar/erstellen", {method: "POST"});
    const d = await antwort.json();
    meldung.textContent = d.fehler ? d.fehler : `neu vom ${tag(d.datum)}`;
    await ladeKommentar();
  } catch (fehler) {
    meldung.textContent = "fehlgeschlagen";
  } finally {
    knopf.disabled = false;
  }
};

function zeigeManagement(m) {
  const karten = document.getElementById("management-kennzahlen");
  const leer = (id, text) => tabelle(document.getElementById(id), [], [], text);
  if (!m || !m.vorhanden) {
    karten.innerHTML = "";
    ["thementabelle", "szenariotabelle", "risikotabelle", "korrelationstabelle",
     "korrelationstabelle2"].forEach(id => leer(id, "Noch keine Daten."));
    return;
  }
  const v = m.volatilitaet;
  const karte = (b, w, n = "") => `<div class="karte"><div class="beschriftung">${b}</div>
    <div class="wert">${w ?? "–"}</div>${n ? `<div class="neben">${n}</div>` : ""}</div>`;
  karten.innerHTML = [
    karte("Volatilität p. a.", v.depot != null ? pct(v.depot, 1) : "–",
          v.depot != null ? `${v.wochen} Wochen · ${pct(v.abdeckung, 0)} des Depots erfasst` : "zu kurze Kursreihen"),
    karte("Diversifikationsquote", v.diversifikationsquote != null ? zahl2(v.diversifikationsquote) : "–",
          v.gewichteter_schnitt != null ? `Einzeln im Schnitt ${pct(v.gewichteter_schnitt, 1)} · 1,00 = keine Streuung` : ""),
    karte("Gewichtetes Beta", m.beta.wert != null ? zahl2(m.beta.wert) : "–",
          m.beta.wert != null ? `${pct(m.beta.abdeckung, 0)} der Einzelwerte · laut Broker` : "kein Beta bekannt"),
    karte("Firmen mit Jahresverlust", m.verlustschreiber.abdeckung ? pct(m.verlustschreiber.gewicht, 1) : "–",
          m.verlustschreiber.abdeckung ? `des Depots · Abschluss zu ${pct(m.verlustschreiber.abdeckung, 0)} bekannt` : "keine Abschlüsse"),
    karte("Größtes Thema", m.groesstes_thema ? pct(m.groesstes_thema.gewicht, 1) : "–",
          m.groesstes_thema ? roh(m.groesstes_thema.name) : "keine Themen gepflegt"),
    karte("Mittlere Korrelation", m.korrelationen.mittel != null ? zahl2(m.korrelationen.mittel) : "–",
          `${m.korrelationen.paare} Paare mit genug gemeinsamen Wochen`),
  ].join("");
  document.getElementById("management-stand").innerHTML = `Depot ${eur(m.gesamt_eur)}`;

  const maxThema = Math.max(...m.themen.map(t => t.gewicht), 1e-9);
  tabelle(document.getElementById("thementabelle"),
    [{t: "Thema"}, {t: "Gewicht", r: 1}, {t: "Firmen"}],
    m.themen.map(t => `<tr>
      <td class="haupt">${roh(t.name)}</td>
      <td class="gewichtszelle"><span class="zellinhalt"><span class="gewichtsbalken" aria-hidden="true"><i
        style="width:${(t.gewicht / maxThema * 100).toFixed(1)}%"></i></span><span class="zahl">${pct(t.gewicht, 1)}</span></span></td>
      <td class="unter" title="${roh(t.firmen.join(", "))}">${t.anzahl > 4
        ? roh(t.firmen.slice(0, 3).join(", ")) + ` +${t.anzahl - 3}` : roh(t.firmen.join(", "))}</td>
    </tr>`), "Keine Themen gepflegt: uv run skripte/themen.py --setzen firmen_id=Thema");

  tabelle(document.getElementById("szenariotabelle"),
    [{t: "Position"}, {t: "Gewicht", r: 1}, {t: "−30 %", r: 1}, {t: "−50 %", r: 1}],
    m.szenarien.map(s => `<tr>
      <td class="haupt">${roh(s.name)}</td>
      <td class="r zahl">${pct(s.gewicht, 1)}</td>
      ${["-0.3", "-0.5"].map(k => `<td class="r zahl verlust">${pct(s.wirkung[k].anteil, 1)}<span
        class="zweitwert nur-absolut">${eur(s.wirkung[k].eur)}</span></td>`).join("")}
    </tr>`), "Keine Positionen.");

  tabelle(document.getElementById("risikotabelle"),
    [{t: "Firma"}, {t: "Gewicht", r: 1}, {t: "Beta", r: 1}, {t: "Volatilität", r: 1},
     {t: "Größter Rückgang", r: 1}, {t: "Nettoergebnis GJ", r: 1}, {t: "Kasse reicht", r: 1}],
    m.firmen.map(f => `<tr>
      <td class="haupt">${roh(f.name)}</td>
      <td class="r zahl">${pct(f.gewicht, 1)}</td>
      <td class="r zahl">${f.beta != null ? zahl2(f.beta) : ""}</td>
      <td class="r zahl" title="${f.wochen} Wochen">${f.volatilitaet != null ? pct(f.volatilitaet, 0) : `<span class="unter">${f.wochen} Wo.</span>`}</td>
      <td class="r zahl verlust">${f.rueckgang != null ? pct(f.rueckgang, 0) : ""}</td>
      <td class="r zahl${f.nettoergebnis && Number(f.nettoergebnis.wert) < 0 ? " verlust" : ""}">${f.nettoergebnis
        ? betrag(f.nettoergebnis.wert, f.nettoergebnis.einheit) + `<span class="einheit">${f.nettoergebnis.jahr}</span>` : ""}</td>
      <td class="r zahl">${f.kassenreichweite_monate != null
        ? `${Math.round(f.kassenreichweite_monate)} Monate`
        : (f.operativer_cashflow ? `<span class="unter">deckt sich selbst</span>` : "")}</td>
    </tr>`), "Keine Einzelwerte.");

  const paarzeile = p => `<tr><td class="haupt">${roh(p.a)} · ${roh(p.b)}</td>
    <td class="r zahl">${zahl2(p.r)}</td><td class="r zahl unter">${p.wochen}</td></tr>`;
  tabelle(document.getElementById("korrelationstabelle"),
    [{t: "Paar"}, {t: "r", r: 1}, {t: "Wochen", r: 1}], m.korrelationen.hoechste.map(paarzeile), "Keine Paare.");
  tabelle(document.getElementById("korrelationstabelle2"),
    [{t: "Paar"}, {t: "r", r: 1}, {t: "Wochen", r: 1}], m.korrelationen.niedrigste.map(paarzeile), "Keine Paare.");

  document.getElementById("management-hinweis").textContent =
    "Volatilität und Korrelation aus stetigen Wochenrenditen, mindestens 26 gemeinsame Wochen; "
    + (v.fehlend.length ? `ohne ${v.fehlend.join(", ")} (Kursreihe zu kurz). ` : "")
    + "Beta laut Broker. Nettoergebnis und Kassenreichweite aus dem letzten Geschäftsjahr bei der SEC: "
    + "Kasse geteilt durch den monatlichen Mittelabfluss, nur bei negativem operativem Cashflow.";
}

// Ein Pegel neben dem Istwert: wo Wert und Grenze in einer Einheit vorliegen,
// zeigt ein Strich, wie nah der Wert an der Grenze liegt. Die Skala reicht bis
// zum Doppelten der Grenze, die Grenze steht als Marke in der Mitte.
function pegel(r) {
  if (r.wert == null || r.grenze == null || r.grenze <= 0) return "";
  const skala = r.grenze * 2;
  const anteil = Math.max(0, Math.min(1, r.wert / skala));
  return `<span class="pegel${r.bestanden === false ? " gerissen" : ""}" title="${roh(r.ist)} gegen ${roh(r.schwelle)}"><i
    style="width:${(anteil * 100).toFixed(1)}%"></i><b></b></span>`;
}

// --- Durchschau ------------------------------------------------------------
const ACHSENNAME = {firma: "Firma", sektor: "Sektor", groessenklasse: "Größenklasse",
                    land: "Land", waehrung: "Währung"};
let achse = "firma";
// Gruppen der Firmenachse, nach Name: das Aufklappen braucht ihre Quellen.
let _gruppen = new Map();

async function ladeDurchschau() {
  heimHerkunft();
  const d = await hole("/api/durchschau?achse=" + achse);
  const bildEl = document.getElementById("achsenbild");
  const restEl = document.getElementById("achsenrest");
  bildEl.innerHTML = restEl.innerHTML = "";
  if (!d.vorhanden) {
    bildEl.innerHTML = `<div class="rahmen"><p class="leer">${roh(d.hinweis)}</p></div>`;
    tabelle(document.getElementById("durchschautabelle"), [{t: ""}], []);
    return;
  }

  const proFirma = achse === "firma";
  _gruppen = new Map(d.gruppen.map(g => [g.schluessel, g]));
  // Auf der Firmenachse steht die Groessenverteilung als Streifen ueber der
  // Tabelle. Eine eigene Achse war sie nicht wert: sie hat fuenf Gruppen und
  // beantwortet eine Frage, die man im Vorbeigehen stellt.
  if (proFirma) await zeigeGroessen();
  if (achse === "land") await zeigeLaenderring(d);

  // Kleine Gruppen wegklappen. Auf der Sektorachse steht sonst ein langer
  // Schwanz aus Zeilen unter einem Prozent, und der laesst die grossen drei
  // aussehen wie einen unter vielen.
  const SCHWELLE = 0.02;
  const klein = !proFirma && d.gruppen.filter(g => g.gewicht < SCHWELLE);
  const gross = klein && klein.length > 2
    ? d.gruppen.filter(g => g.gewicht >= SCHWELLE) : d.gruppen;
  const versteckt = klein && klein.length > 2 ? klein : [];

  const max = Math.max(...d.gruppen.map(g => g.gewicht), 1e-9);
  const kopf = proFirma
    ? [{t: "Firma"}, {t: "Sektor"}, {t: "Herkunft", k: "dehnbar"}, {t: "Gewicht", r: 1},
       {t: "Wert", r: 1, k: "nur-absolut"}, {t: "Wertentwicklung", r: 1}]
    : [{t: ACHSENNAME[achse] ?? achse}, {t: "Firmen", r: 1}, {t: "Gewicht", r: 1},
       {t: "Wert", r: 1, k: "nur-absolut"}];

  const zeile = g => `<tr${
      proFirma ? ` class="waehlbar" data-firma="${roh(g.schluessel)}"` : ""}>
    <td class="haupt"><span class="zellinhalt"><span class="zellname"
      title="${roh(g.schluessel)}">${roh(g.schluessel)}</span>${g.unsicher
      ? `<span class="marke warn">unsicher</span>` : ""}</span></td>
    ${proFirma ? sektor(g.sektor) + herkunft(g.quellen)
               : `<td class="r zahl">${g.firmenzahl}</td>`}
    <td class="gewichtszelle"><span class="zellinhalt"><span
      class="gewichtsbalken" aria-hidden="true"><i style="width:${
        (Math.max(0, Math.min(1, g.gewicht / max)) * 100).toFixed(2)}%"></i></span><span
      class="zahl">${pct(g.gewicht)}</span></span></td>
    <td class="r zahl nur-absolut">${eur(g.wert_eur)}</td>
    ${proFirma ? `<td class="r">${entwicklung(g.entwicklung)}</td>` : ""}
  </tr>`;

  tabelle(document.getElementById("durchschautabelle"), kopf, gross.map(zeile));
  const ZEIGEN = 20;
  if (proFirma && gross.length > ZEIGEN + 5) {
    const tab = document.getElementById("durchschautabelle");
    tab.querySelectorAll("tbody > tr").forEach((tr, i) => { if (i >= ZEIGEN) tr.classList.add("mehr"); });
    const rest = gross.slice(ZEIGEN);
    const fuss = document.createElement("div");
    fuss.className = "tabellenfuss";
    fuss.innerHTML = `<span>${viele(rest.length, "weitere Firma", "weitere Firmen")} mit zusammen ${pct(rest.reduce((s, g) => s + g.gewicht, 0), 1)}</span>
      <button class="knopf klein" aria-expanded="false">Alle zeigen</button>`;
    tab.closest(".rahmen").append(fuss);
    fuss.querySelector("button").onclick = e => {
      const alle = tab.classList.toggle("alle");
      e.currentTarget.textContent = alle ? "Weniger zeigen" : "Alle zeigen";
      e.currentTarget.setAttribute("aria-expanded", String(alle));
    };
  }

  if (versteckt.length) {
    const summe = versteckt.reduce((s, g) => s + g.gewicht, 0);
    restEl.innerHTML = `<details class="klappe" style="margin-top:8px">
      <summary><span class="klapptitel">${
          viele(versteckt.length, "kleinere Gruppe", "kleinere Gruppen")}</span>
        <span class="klappneben">zusammen ${pct(summe)} · jede unter ${
          pct(SCHWELLE, 0)}</span></summary>
      <div class="klappinhalt"><div class="rahmen rollbar" style="margin-top:12px">
        <table id="resttabelle"></table></div></div>
    </details>`;
    tabelle(document.getElementById("resttabelle"), kopf, versteckt.map(zeile));
  }

  document.getElementById("durchschautabelle")?.addEventListener("click", e => {
    const z = e.target.closest("tr[data-firma]");
    if (z) zeigeHerkunft(z.dataset.firma, z);
  });
  document.querySelectorAll("#durchschautabelle tr[data-firma]").forEach(z => {
    z.tabIndex = 0;
    z.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); zeigeHerkunft(z.dataset.firma, z); } });
  });
  document.getElementById("durchschau-hinweis").innerHTML = text(d.hinweis);

  // Wo eine Achse eine Restgruppe hat, gehoert die Erklaerung daneben. Sonst
  // liest sich "(nicht klassifiziert)" wie ein Fehler statt wie eine Grenze.
  const ohne = d.gruppen.find(g => /nicht klassifiziert/i.test(g.schluessel));
  document.getElementById("achse-hinweis").innerHTML = proFirma
    ? ""
    : `${d.gruppen.length} Gruppen` + (ohne
        ? ` · zu ${firmen(ohne.firmenzahl)} (${pct(ohne.gewicht)}) liegen keine `
          + `Stammdaten vor — <a href="#" data-zu="betrieb">warum</a>`
        : "");
  document.querySelector("#achse-hinweis [data-zu]")?.addEventListener("click", e => {
    e.preventDefault();
    document.querySelector(`#reiter button[data-ziel="betrieb"]`)?.click();
  });
  document.getElementById("herkunft").innerHTML = "";
}

// Seitenkopf der Durchschau: wie viele Firmen in wie vielen Papieren, und die groesste.
async function ladeDurchschauSeite() {
  const [u, f] = await Promise.all([hole("/api/uebersicht"), hole("/api/durchschau?achse=firma")]);
  if (u.vorhanden) {
    setze("kopf-durchschau", `In deinen ${u.buchgewinn.positionen_gesamt} Papieren stecken ${firmen(u.firmen)}`);
    setze("kopf-durchschau-neben", `Jeder Fonds in seine Firmen aufgelöst · ${pct(u.aufloesungsquote, 1)} des Depotwerts zugeordnet`);
  } else {
    setze("kopf-durchschau", "Noch kein Schnappschuss");
    setze("kopf-durchschau-neben", roh(u.hinweis));
  }
  const g = f.vorhanden && f.gruppen.length ? f.gruppen[0] : null;
  setze("zahl-durchschau", g ? pct(g.gewicht, 1) : "–");
  setze("zahl-durchschau-neben", g ? `${roh(g.schluessel)}, ${
    g.quellen.every(q => q.direkt) ? "direkt gehalten" : g.quellen.some(q => q.direkt) ? "direkt und über Fonds" : "über Fonds"}` : "");
  await ladeDurchschau();
}

// Ueber der Tabelle ein Band: auf der Firmenachse nach Unternehmensgroesse,
// auf der Laenderachse nach Sitzland (J-Timmer, anteilsband.js). Auf der
// Sektorachse gibt es wie bisher kein Bild.
async function zeigeGroessen() {
  const d = await hole("/api/durchschau?achse=groessenklasse");
  if (!d.vorhanden || !d.gruppen.length) return;
  document.getElementById("achsenbild").innerHTML = `<div class="chart chart-anteilsband band-schmal"></div>`;
  zeichneBaustein(document.querySelector("#achsenbild .chart"), "anteilsband", d, {modus: "groesse", ohneText: true});
}

async function zeigeLaenderring(d) {
  document.getElementById("achsenbild").innerHTML = `<div class="chart chart-anteilsband band-schmal"></div>`;
  zeichneBaustein(document.querySelector("#achsenbild .chart"), "anteilsband", d, {modus: "land", ohneText: true});
}

// Wertentwicklung einer Zeile. Fehlt der Einstand, steht der Grund als
// Hinweis - eine Null waere die Behauptung, die Position habe nichts gekostet.
function entwicklung(e) {
  if (!e) return `<span class="stand">–</span>`;
  if (!e.belastbar) {
    return `<span class="stand" title="${roh(e.grund)}">kein Einstand</span>`;
  }

  // Wo Fondsanteile eingerechnet sind, traegt dieser Teil die Rendite des
  // Fonds und nicht die der Firma. Frueher stand das als Marke darunter und
  // machte jede zweite Zeile doppelt hoch; jetzt ist die Quote angestrichen
  // und sagt es beim Darueberfahren. Aus welchem Fonds, steht ohnehin links.
  let anstrich = "";
  if (e.fondsanteil >= 0.999) {
    anstrich = ` class="abgeleitet" title="Diese Firma steckt nur über Fonds im ` +
      `Depot. Ausgewiesen ist die Rendite des Fonds auf den anteiligen Einstand ` +
      `— nicht die Kursentwicklung des Unternehmens."`;
  } else if (e.fondsanteil > 0) {
    anstrich = ` class="abgeleitet" title="${pct(e.fondsanteil, 1)} des Gewichts ` +
      `kommen über Fonds und tragen deren Rendite, nicht die des Unternehmens."`;
  }
  // Eine Luecke im Einstand ist eine Einschraenkung der Zahl davor, kein
  // eigener Befund - deshalb ein Zeichen an der Zahl statt einer Marke.
  const luecke = e.abgedeckt != null && e.abgedeckt < 0.999
    ? `<sup class="hinweis" title="Nur ${pct(e.abgedeckt, 0)} des Gewichts haben ` +
      `einen Einstand; die Quote gilt nur für diesen Teil.">*</sup>` : "";

  return `<span class="zahl ${vorzeichen(e.buchgewinn_eur)}"><span${anstrich}>${
    vorzeichenText(e.buchgewinn_quote)}</span>${luecke}</span><span
    class="zweitwert zahl nur-absolut">${e.buchgewinn_eur > 0 ? "+" : ""}${
    eur(e.buchgewinn_eur)}</span>`;
}

// Woher das Gewicht kommt, steht in der Zeile - nicht hinter einem Klick.
// Steckt eine Firma in einer Aktie UND in einem Fonds, ist genau das der Punkt
// des Projekts, und dann muss man es sehen, ohne danach zu suchen.
//
// Der Sektor, wie die Quelle ihn nennt - Broker und Emittent haben je ihr
// eigenes Vokabular, und ob "IT" und "Informationstechnologie" dasselbe
// meinen, entscheidet der Leser, nicht die Tabelle. Wo nichts bekannt ist,
// bleibt die Zelle leer: ein Strich saehe aus wie eine Angabe.
function sektor(name) {
  if (!name) return `<td class="sektorzelle"></td>`;
  return `<td class="sektorzelle"><span class="zellinhalt"><span class="zellname"
    title="${roh(name)}">${roh(name)}</span></span></td>`;
}

// Ein Wort je Art: "Aktie", "ETF" oder beides. Der Fondsname stand hier schon
// und kostete 24 Zeichen je Zeile fuer eine Auskunft, die in 181 Zeilen nur
// zweimal verschieden ausfaellt. Jetzt steht er im Titel der Zelle, mit den
// Anteilen - und nach einem Klick auf die Zeile im Block darunter. Blosser
// Text, keine Rahmen und keine Punkte: Marken setzen jede Zeile unter
// Spannung, und ueber 181 Zeilen ergibt das eine Perlenkette, in der nichts
// mehr hervorsticht. Unterschieden wird ueber die Schriftfarbe, und das Wort
// sagt dasselbe noch einmal, damit die Farbe die Auskunft nie allein traegt.
function herkunft(quellen) {
  if (!quellen || !quellen.length) return "<td></td>";
  // Aktie zuerst, dann Fonds nach Gewicht: die eigene Position ist die
  // unmittelbarere Auskunft und steht deshalb vorn, immer an derselben Stelle.
  const sortiert = [...quellen].sort((a, b) =>
    (b.direkt ? 1 : 0) - (a.direkt ? 1 : 0)
    || (b.anteil_am_klumpen ?? 0) - (a.anteil_am_klumpen ?? 0));
  const geteilt = sortiert.length > 1;

  // Der Titel traegt, was die Zelle nicht mehr zeigt: jede Quelle mit Namen,
  // ISIN und - bei mehr als einer - ihrem Anteil am Gewicht der Firma.
  const zeilen = sortiert.map(q => {
    const name = q.direkt ? "Aktie, unmittelbar im Depot"
      : q.name + (q.isin ? " · " + q.isin : "");
    const anteil = geteilt && q.anteil_am_klumpen != null
      ? " · " + pctKlein(q.anteil_am_klumpen) : "";
    return name + anteil + (q.ueber_index ? " · über Index zugeordnet" : "");
  });

  const worte = [];
  if (sortiert.some(q => q.direkt)) {
    worte.push(`<span class="hk" style="--farbe:var(--herkunft-1)">Aktie</span>`);
  }
  if (sortiert.some(q => !q.direkt)) {
    worte.push(`<span class="hk" style="--farbe:var(--herkunft-2)">ETF</span>`);
  }
  return `<td class="herkunftszelle"><span class="zellinhalt" title="${
    roh(zeilen.join("\n"))}">${worte.join(`<span class="hk-trenner">·</span>`)}</span></td>`;
}

// Die Herkunft klappt in der Zeile auf, die angeklickt wurde - nicht weit
// darunter, wo man sie suchen muesste. Ein zweiter Klick schliesst sie.
function heimHerkunft() {
  const el = document.getElementById("herkunft");
  const heim = document.getElementById("achsenrest");
  if (el.parentElement !== heim.parentElement) heim.after(el);
  el.innerHTML = "";
  document.querySelectorAll("#durchschautabelle tr.detail").forEach(r => r.remove());
  document.querySelectorAll("#durchschautabelle tr.offen").forEach(r => r.classList.remove("offen"));
}

// Aufgeklappt: woher das Gewicht kommt, als eine Zeile - und bei Firmen, die
// direkt im Depot liegen, dasselbe Detail wie auf der Seite Firmen (Kennzahlen,
// Kurs, Umsatz, Ergebnis, Quartale). Ueber Fonds gehaltene Firmen haben keine
// eigenen Kennzahlen; dort steht nur die Herkunft.
async function zeigeHerkunft(firma, zeile) {
  const war = zeile && zeile.classList.contains("offen");
  heimHerkunft();
  if (war) return;
  const g = _gruppen.get(firma);
  const direkt = g && g.quellen.find(q => q.direkt && q.isin);
  const el = document.getElementById("herkunft");
  if (zeile) {
    zeile.classList.add("offen");
    const tr = document.createElement("tr");
    tr.className = "detail";
    tr.innerHTML = `<td colspan="${zeile.children.length}"></td>`;
    zeile.after(tr);
    tr.firstElementChild.append(el);
  }
  el.innerHTML = `<div class="ausklappinhalt"><p class="leer" style="padding:10px 0">lädt …</p></div>`;
  const [h, f] = await Promise.all([
    hole("/api/durchschau/" + encodeURIComponent(firma)),
    direkt ? (_finanzdetails.get(direkt.isin) || hole(`/api/finanzen/${encodeURIComponent(direkt.isin)}`)) : null,
  ]);
  if (!zeile || !zeile.classList.contains("offen")) return;   // inzwischen zugeklappt
  if (f) _finanzdetails.set(direkt.isin, f);
  const quellen = (h.beitraege || []).map(b => {
    const istDirekt = direkt && b.quelle_isin === direkt.isin;
    return `<span class="hq"><b>${istDirekt ? "direkt als Aktie" : roh(b.quelle)}</b>${
      !istDirekt && b.gewicht_in_quelle != null ? ` · ${pct(b.gewicht_in_quelle, 2)} des Fonds` : ""}<span class="nur-absolut"> · ${eur(b.wert_eur)}</span>${
      b.ueber_index ? ` · über Index` : ""}${!b.sicher ? ` · unsicher` : ""}</span>`;
  }).join("");
  const inhalt = el.querySelector(".ausklappinhalt");
  inhalt.innerHTML = `<div class="herkunftzeile"><span class="etikett">Im Depot über</span>${quellen}</div>${
    f && f.gefunden ? '<div class="firmendetail"></div>'
      : '<p class="leise-hinweis">Über Fonds gehalten: eigene Kennzahlen und Abschlüsse gibt es nur für Firmen, die direkt im Depot liegen.</p>'}`;
  if (f && f.gefunden) bindeFinanzdetail(inhalt.querySelector(".firmendetail"), f);
  el.scrollIntoView({behavior: "smooth", block: "nearest"});
}

// --- Zielallokation --------------------------------------------------------
async function ladeZiel() {
  const a = document.getElementById("ziel-achse").value;
  const d = await hole("/api/abweichung?achse=" + a);
  const el = document.getElementById("zieltabelle");
  const quellen = d.vorhanden ? d.zeilen : (d.ist || []).map(
    z => ({schluessel: z.schluessel, ist: z.gewicht, soll: null,
           abweichung: null, abweichung_eur: null}));

  tabelle(el, [{t: "Schlüssel"}, {t: "Ist", r: 1}, {t: "Soll %", r: 1},
               {t: "Abweichung", r: 1}, {t: "entspricht", r: 1}],
    quellen.map(z => `<tr>
      <td><input value="${roh(z.schluessel)}" data-feld="schluessel" style="width:100%"></td>
      <td class="r zahl">${pct(z.ist)}</td>
      <td class="r"><input class="zahlfeld" data-feld="soll" type="number" step="0.1"
          min="0" max="100" value="${z.soll != null ? (z.soll * 100).toFixed(1) : ""}"></td>
      <td class="r zahl">${z.abweichung != null ? pct(z.abweichung) : "–"}</td>
      <td class="r zahl">${z.abweichung_eur != null ? eur(z.abweichung_eur) : "–"}</td>
    </tr>`), "Keine Gruppen vorhanden.");

  document.getElementById("ziel-meldung").innerHTML = d.hinweis
    ? `<p class="fussnote">${text(d.hinweis)}</p>` : "";
  summeZiel();
  document.getElementById("zieltabelle")?.addEventListener("input", summeZiel);
}

function summeZiel() {
  let s = 0;
  document.querySelectorAll("#zieltabelle input[data-feld=soll]")
    .forEach(i => { s += parseFloat(i.value) || 0; });
  const el = document.getElementById("ziel-summe");
  el.textContent = `Summe Soll: ${s.toFixed(1)} %`;
  el.style.color = s > 100.001 ? "var(--kritisch)" : "var(--ton-3)";
}

document.getElementById("ziel-zeile").onclick = () => {
  const tb = document.querySelector("#zieltabelle tbody");
  if (!tb) return;
  const tr = document.createElement("tr");
  tr.innerHTML = `<td><input data-feld="schluessel" style="width:100%" placeholder="Name"></td>
    <td class="r zahl">–</td>
    <td class="r"><input class="zahlfeld" data-feld="soll" type="number" step="0.1"></td>
    <td class="r">–</td><td class="r">–</td>`;
  tb.appendChild(tr);
};

document.getElementById("ziel-speichern").onclick = async () => {
  const eintraege = [];
  document.querySelectorAll("#zieltabelle tbody tr").forEach(tr => {
    const s = tr.querySelector("[data-feld=schluessel]")?.value?.trim();
    const w = parseFloat(tr.querySelector("[data-feld=soll]")?.value);
    if (s && w > 0) eintraege.push({schluessel: s, sollgewicht: w / 100});
  });
  const antwort = await fetch("/api/ziel", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({achse: document.getElementById("ziel-achse").value, eintraege}),
  });
  const d = await antwort.json();
  document.getElementById("ziel-meldung").innerHTML = d.gespeichert
    ? `<div class="hinweisfeld ja">Gespeichert. Summe ${pct(d.summe)}.</div>`
    : `<div class="hinweisfeld nein">${roh(d.fehler)}</div>`;
  if (d.gespeichert) { ladeZiel(); }
};
document.getElementById("ziel-achse").onchange = ladeZiel;

// --- Steuer ----------------------------------------------------------------
// Die Arten kommen als Feldnamen aus den Buchungen ("dividende"). Angezeigt
// wird ein Wort; was hier fehlt, erscheint mit grossem Anfangsbuchstaben.
const ERTRAGSNAME = {dividende: "Dividenden", zins: "Zinsen", verkauf: "Verkäufe", kauf: "Käufe",
  einzahlung: "Einzahlungen", auszahlung: "Auszahlungen", steuer: "Steuerbuchungen",
  sparplan: "Sparpläne", gebuehr: "Gebühren", vorabpauschale: "Vorabpauschale"};
const ertragsname = art => ERTRAGSNAME[art]
  ?? String(art).replace(/_/g, " ").replace(/^./, z => z.toUpperCase());

// Erträge im Jahr: dieselbe Tabelle auf Steuer und Depot, aus derselben Antwort.
function zeichneErtraege(id, d) {
  tabelle(document.getElementById(id),
    [{t: "Art"}, {t: "Betrag", r: 1}, {t: "einbehaltene Steuern", r: 1}, {t: "Buchungen", r: 1}],
    Object.entries(d.ertraege).map(([art, w]) => `<tr>
      <td class="haupt">${roh(ertragsname(art))}</td><td class="r zahl">${eur(w.betrag_eur)}</td>
      <td class="r zahl">${eur(w.steuern_eur)}</td>
      <td class="r zahl">${w.anzahl}</td></tr>`), "Keine Buchungen in diesem Jahr.");
}

async function ladeDepotErtraege() {
  const d = await hole("/api/steuerlage");
  if (!d.vorhanden) {
    setze("depot-ertraege-jahr", "");
    tabelle(document.getElementById("depot-ertragstabelle"), [], [], d.hinweis || "Noch keine Buchungen.");
    return;
  }
  setze("depot-ertraege-jahr", `${d.jahr} · aus den Buchungen`);
  zeichneErtraege("depot-ertragstabelle", d);
}

async function ladeSteuer() {
  const d = await hole("/api/steuerlage");
  const k = document.getElementById("steuerkarten");
  if (!d.vorhanden) {
    k.innerHTML = `<div class="karte"><div class="neben">${roh(d.hinweis)}</div></div>`;
    setze("kopf-steuer", "Noch keine Steuerlage");
    return;
  }
  const sp = d.sparerpauschbetrag;
  const genutzt = sp.gesamt_eur ? sp.genutzt_eur / sp.gesamt_eur : 0;
  const jahresende = `${d.jahr}-12-31`;
  setze("kopf-steuer", sp.offen_eur >= sp.gesamt_eur ? `Der Sparerpauschbetrag ist für ${d.jahr} noch ganz frei`
    : sp.offen_eur <= 0 ? `Der Sparerpauschbetrag ${d.jahr} ist ausgeschöpft`
    : `Vom Sparerpauschbetrag ${d.jahr} sind noch ${pct(1 - genutzt, 0)} frei`);
  setze("kopf-steuer-neben", `Steuerlage ${d.jahr} · Kapitalertragsteuer ${pct(d.saetze.kapitalertragsteuer, 0)} plus Soli${
    d.saetze.kirchensteuer > 0 ? " und Kirchensteuer" : ", keine Kirchensteuer"}`);
  setze("zahl-steuer", eur(sp.offen_eur));
  const rest = tageBis(jahresende);
  setze("zahl-steuer-neben", rest >= 0 ? viele(rest, "Tag", "Tage") + " bis Jahresende" : "Jahr abgeschlossen");
  setze("ertraege-jahr", `${d.jahr} · aus den Buchungen`);
  k.innerHTML = `
    <div class="karte"><div class="beschriftung">Sparerpauschbetrag offen</div>
      <div class="wert zahl">${eur(sp.offen_eur)}</div>
      <div style="margin-top:7px">${balken(genutzt, `${pct(genutzt)} ausgeschöpft`)}</div>
      <div class="neben">${pct(genutzt)} ausgeschöpft${
        sp.aus_brokermeldung ? "" : " · ohne Brokermeldung, ungeprüft"}</div></div>
    <div class="karte"><div class="beschriftung">Verlusttopf Aktien</div>
      <div class="wert zahl">${eur(d.verlusttoepfe.aktien_eur)}</div>
      <div class="neben">nur gegen Aktiengewinne</div></div>
    <div class="karte"><div class="beschriftung">Verlusttopf sonstige</div>
      <div class="wert zahl">${eur(d.verlusttoepfe.sonstige_eur)}</div>
      <div class="neben">gegen alle Kapitalerträge</div></div>
    <div class="karte"><div class="beschriftung">Belastung</div>
      <div class="wert zahl">${pct(d.saetze.kapitalertragsteuer)}</div>
      <div class="neben">zzgl. Soli${d.saetze.kirchensteuer > 0 ? " und Kirchensteuer" : ""}</div></div>`;

  zeichneErtraege("ertragstabelle", d);

  const pos = await hole("/api/positionen");
  document.getElementById("tv-isin").innerHTML = pos.positionen.map(p =>
    `<option value="${roh(p.isin)}">${roh(p.name)}</option>`).join("");
}

document.getElementById("tv-rechnen").onclick = async () => {
  const isin = document.getElementById("tv-isin").value;
  const stueck = document.getElementById("tv-stueck").value;
  const d = await hole(`/api/teilverkauf?isin=${encodeURIComponent(isin)}&stueck=${stueck}`);
  const el = document.getElementById("tv-ergebnis");
  if (!d.moeglich) { el.innerHTML = `<div class="hinweisfeld nein">${roh(d.hinweis)}</div>`; return; }
  const nachSchnitt = d.stueck * (d.kurs - d.durchschnittskurs);
  const weichtAb = Math.abs(nachSchnitt - d.gewinn_eur) >= 0.01;
  // Als Funktion, damit der Schalter fuer die Betraege dieselbe Antwort noch
  // einmal zeichnen kann; sonst blieben Erloes und Gewinn offen stehen.
  const zeichne = () => { el.innerHTML = `
    ${d.warnungen.length
      ? `<div class="hinweisfeld nein">${d.warnungen.map(text).join(" ")}</div>` : ""}
    <div class="karten" style="margin-top:10px">
      <div class="karte"><div class="beschriftung">Erlös</div>
        <div class="wert zahl">${eur(d.erloes_eur)}</div>
        <div class="neben">${stk(d.stueck)} Stück zu ${kurs(d.kurs)}</div></div>
      <div class="karte"><div class="beschriftung">Anschaffungskosten</div>
        <div class="wert zahl">${eur(d.anschaffungskosten_eur)}</div>
        <div class="neben">nach FIFO</div></div>
      <div class="karte"><div class="beschriftung">Gewinn vor Steuer</div>
        <div class="wert zahl">${eur(d.gewinn_eur)}</div>
        <div class="neben">${weichtAb
          ? "nach Durchschnittskurs wären es " + eur(nachSchnitt)
          : "hier gleich dem Durchschnittskurs — die Position wird ganz verkauft"}</div></div>
    </div>
    <p class="erklaerung" style="margin-top:16px">Diese Tranchen wären dran:</p>
    <div class="rahmen rollbar"><table>
      <thead><tr><th>Kaufdatum</th><th class="r">Stück</th><th class="r">Kaufkurs</th>
        <th class="r">Gewinn</th><th class="r">Haltedauer</th></tr></thead>
      <tbody>${d.tranchen.map(t => `<tr>
        <td class="haupt">${tag(t.kaufdatum)}</td><td class="r zahl">${stk(t.stueck)}</td>
        <td class="r zahl">${kurs(t.kaufkurs)}</td>
        <td class="r zahl">${eur(t.gewinn_eur)}</td>
        <td class="r zahl">${t.haltedauer_tage} Tage</td></tr>`).join("")}</tbody></table></div>
    <p class="fussnote">Vor Steuer. Die vollständige Rechnung samt Teilfreistellung,
      Verlusttöpfen und Sparerpauschbetrag liefert das Werkzeug <code>teilverkauf</code>
      in Claude Code. Analyse, keine Steuerberatung.</p>`; };
  merkeZeichnung("teilverkauf", zeichne);
  zeichne();
};

// --- Einschätzungen --------------------------------------------------------
async function ladePrognosen() {
  const d = await hole("/api/prognosen");
  const b = d.bilanz;
  const naechstes = d.prognosen.filter(p => p.status === "offen" && p.pruefdatum).map(p => p.pruefdatum).sort()[0];
  setze("kopf-einschaetzungen", b.ausgewertet
    ? `${b.eingetroffen} von ${b.ausgewertet} ausgewerteten Einschätzungen sind eingetroffen`
    : b.offen ? `${viele(b.offen, "Einschätzung wartet", "Einschätzungen warten")} auf ihr Prüfdatum`
    : "Noch keine Einschätzung eingetragen");
  setze("zahl-einschaetzungen", b.trefferquote != null ? pct(b.trefferquote, 1) : "–");
  setze("zahl-einschaetzungen-neben", b.ausgewertet ? `${b.ausgewertet} ausgewertet`
    : naechstes ? `noch keine ausgewertet · nächste am ${tag(naechstes)}` : "noch keine ausgewertet");
  document.getElementById("bilanz").innerHTML = `
    <div class="karte"><div class="beschriftung">Trefferquote</div>
      <div class="wert zahl">${b.trefferquote != null ? pct(b.trefferquote, 1) : "–"}</div>
      ${b.ausgewertet ? `<div style="margin-top:7px">${balken(b.trefferquote || 0,
        `${b.eingetroffen} von ${b.ausgewertet}`)}</div>` : ""}
      <div class="neben">${b.ausgewertet} ausgewertet</div></div>
    <div class="karte"><div class="beschriftung">Eingetroffen</div>
      <div class="wert zahl">${b.eingetroffen}</div></div>
    <div class="karte"><div class="beschriftung">Verfehlt</div>
      <div class="wert zahl">${b.verfehlt}</div></div>
    <div class="karte"><div class="beschriftung">Offen</div>
      <div class="wert zahl">${b.offen}</div>
      <div class="neben">${b.nicht_pruefbar} nicht prüfbar</div></div>
    <div class="karte"><div class="beschriftung">Abgelehnt</div>
      <div class="wert zahl">${b.abgelehnt}</div>
      <div class="neben">nicht falsifizierbar</div></div>`;

  const marke = s => ({eingetroffen: "gut", verfehlt: "frist",
    nicht_pruefbar: "warn"}[s] || "schlicht");
  tabelle(document.getElementById("prognosetabelle"),
    [{t: "Aussage"}, {t: "Prüfdatum"}, {t: "Kurs damals", r: 1},
     {t: "Istwert", r: 1}, {t: "Status"}],
    d.prognosen.map(p => `<tr>
      <td class="haupt">${roh(p.aussage)}<div class="unter">${roh(p.begruendung)}</div></td>
      <td>${tag(p.pruefdatum)}</td>
      <td class="r zahl">${kurs(p.kursstand)}</td>
      <td class="r zahl">${kurs(p.istwert)}</td>
      <td><span class="marke ${marke(p.status)}">${roh(p.status)}</span></td>
    </tr>`), "Noch keine Einschätzung eingetragen.");

  tabelle(document.getElementById("abgelehnttabelle"),
    [{t: "Aussage"}, {t: "Grund"}, {t: "Wann"}],
    d.abgelehnt.map(a => `<tr>
      <td class="haupt">${roh(a.aussage)}</td>
      <td class="unter" style="font-size:var(--t-klein)">${roh(a.grund)}</td>
      <td>${zeit(a.am)}</td></tr>`), "Keine abgelehnten Aussagen.");
}

document.getElementById("pruef-knopf").onclick = async () => {
  const antwort = await fetch("/api/prognose/pruefen", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({aussage: document.getElementById("pruef-text").value}),
  });
  const d = await antwort.json();
  document.getElementById("pruef-ergebnis").innerHTML = d.angenommen
    ? `<div class="hinweisfeld ja"><strong>Würde angenommen.</strong> ${roh(d.begruendung)}</div>`
    : `<div class="hinweisfeld nein"><strong>Würde abgelehnt.</strong> ${roh(d.begruendung)}</div>`;
};

// --- Dokumente -------------------------------------------------------------
async function ladeDokumente() {
  const d = await hole("/api/dokumente");
  tabelle(document.getElementById("dokumententabelle"),
    [{t: "Titel"}, {t: "Wertpapier"}, {t: "Art"}, {t: "Datum"}, {t: "Volltext"}],
    d.dokumente.map(k => `<tr>
      <td class="haupt">${k.pfad
        ? `<a href="${roh(k.pfad)}" target="_blank" rel="noopener">${roh(k.titel)}</a>`
        : roh(k.titel)}</td>
      <td>${roh(k.wertpapier || k.isin || "–")}</td>
      <td>${roh(k.art || "–")}</td>
      <td>${tag(k.datum)}</td>
      <td>${k.text_da ? `<span class="marke gut">gelesen</span>`
        : `<span class="marke schlicht">nur Verweis</span>`}</td></tr>`),
    "Keine Dokumente erfasst.");
}

// --- Betrieb ---------------------------------------------------------------
async function ladeEinstellungen() {
  const d = await hole("/api/einstellungen");
  document.getElementById("env-datei").textContent = d.datei;
  tabelle(document.getElementById("einstellungstabelle"),
    [{t: "Schalter"}, {t: "Stand"}, {t: "Zeile in der Datei"}, {t: "Wozu"}],
    d.eintraege.map(e => `<tr>
      <td class="haupt">${roh(e.name)}</td>
      <td><span class="marke ${e.an ? "gut" : ""}">${roh(e.wert)}</span></td>
      <td class="zahl" style="font-size:var(--t-klein)">${roh(e.zeile)}</td>
      <td class="unter" style="font-size:var(--t-klein)">${roh(e.erklaerung)}</td>
    </tr>`));
}

async function ladeBetrieb() {
  const u = await hole("/api/uebersicht");
  const lauf = u.letzter_lauf;
  const alter = u.vorhanden ? tageSeit(u.stichtag) : null;
  setze("kopf-betrieb", !lauf ? "Es gab noch keinen Abruf"
    : (lauf.status === "ok" && !u.letzter_fehler ? "Der letzte Abruf lief ohne Fehler" : "Der letzte Abruf ist nicht sauber durchgelaufen")
      + (alter > 3 ? `, die Daten sind aber ${alter} Tage alt` : ""));
  setze("zahl-betrieb", lauf ? kurzdatum(lauf.am) : "–");
  setze("zahl-betrieb-neben", lauf ? `${uhrzeit(lauf.am)} Uhr · ${lauf.status === "ok" && !u.letzter_fehler
    ? "ohne Fehler" : roh(u.letzter_fehler ? "Fehler" : lauf.status)}` : "");
  await ladeEinstellungen();
  await ladeStammdatenlage();
  await ladeProtokoll();
  await ladeDokumente();
}

async function ladeStammdatenlage() {
  const d = await hole("/api/stammdatenlage");
  // Die Zahl, auf die es ankommt, ist das Gewicht - nicht die Anzahl. "41 von
  // 181 offen" liest sich wie ein Viertel des Depots; es sind 2,3 %.
  document.getElementById("stammdatenlage").innerHTML = `
    <div class="karten">
      <div class="karte"><div class="beschriftung">Mit Stammdaten</div>
        <div class="anzahl zahl">${d.mit_kapital}</div>
        <div class="unter">von ${firmen(d.firmen)}</div></div>
      <div class="karte"><div class="beschriftung">Offen</div>
        <div class="anzahl zahl">${d.offen}</div>
        <div class="unter">Firmen ohne belegbare ISIN</div></div>
      <div class="karte"><div class="beschriftung">Offenes Gewicht</div>
        <div class="anzahl zahl ${d.offenes_gewicht > 0.05 ? "verlust" : ""}">${
          pct(d.offenes_gewicht)}</div>
        <div class="unter">des Depots ohne Größenklasse</div></div>
    </div>`;

  tabelle(document.getElementById("stammdatentabelle"),
    [{t: "Firma"}, {t: "Gewicht", r: 1}, {t: "Zuletzt gesucht als"},
     {t: "Warum offen"}],
    d.eintraege.map(e => `<tr>
      <td class="haupt">${roh(e.name)}${e.vorschlaege.length
        ? `<div class="quelle-text" title="Vorschläge, die nicht durchkamen">${
            roh(e.vorschlaege.join(" · "))}</div>` : ""}</td>
      <td class="r zahl">${pctKlein(e.gewicht)}</td>
      <td class="zahl" style="font-size:var(--t-klein)">${roh(e.frage || "–")}</td>
      <td class="unter" style="font-size:var(--t-klein)">${roh(e.grund)}</td>
    </tr>`),
    "Zu jeder Firma im Depot liegen Stammdaten vor.");
}

async function ladeProtokoll() {
  const d = await hole("/api/protokoll");
  const marke = s => ({ok: "gut", fehler: "frist", uebersprungen: "warn"}[s] || "schlicht");
  tabelle(document.getElementById("protokolltabelle"),
    [{t: "Wann"}, {t: "Schritt"}, {t: "Quelle"}, {t: "Status"},
     {t: "Zeilen", r: 1}, {t: "Dauer", r: 1}, {t: "Meldung"}],
    d.eintraege.map(e => `<tr>
      <td class="zahl" style="white-space:nowrap">${zeit(e.am)}</td>
      <td class="haupt">${roh(e.schritt)}</td><td>${roh(e.quelle || "–")}</td>
      <td><span class="marke ${marke(e.status)}">${roh(e.status)}</span></td>
      <td class="r zahl">${e.zeilen ?? "–"}</td>
      <td class="r zahl">${e.dauer_ms != null ? e.dauer_ms + " ms" : "–"}</td>
      <td class="unter" style="font-size:var(--t-klein)">${roh(e.meldung || "")}</td></tr>`),
    "Noch kein Abruf protokolliert.");
}

// --- Finanzdaten -----------------------------------------------------------
// Das Firmendetail in der aufgeklappten Zeile der Durchschau. Es zeigt
// Zahlen, wie sie kamen, und rechnet nur, was dabeisteht.
let finanzAnsicht = "quartal";
// Einmal geladen, bleibt eine Tiefe im Speicher: das Umschalten zwischen
// Quartalen und Jahren fragt den Server nicht noch einmal.
const _finanzdetails = new Map();

const zahl1 = n => n == null ? "" : Number(n).toLocaleString("de-DE",
  {minimumFractionDigits: 1, maximumFractionDigits: 1});
const zahl2 = n => n == null ? "" : Number(n).toLocaleString("de-DE",
  {minimumFractionDigits: 2, maximumFractionDigits: 2});
const ganz = n => n == null ? "" : Number(n).toLocaleString("de-DE");
// Ein Betrag in Mrd oder Mio, je nach Groesse - fuer eine einzelne Zahl.
function betrag(wert, waehrung) {
  if (wert == null) return "";
  const n = Number(wert);
  const [teiler, einheit] = Math.abs(n) >= 1e9 ? [1e9, "Mrd"] : [1e6, "Mio"];
  return `${zahl1(n / teiler)} ${einheit}${waehrung ? " " + waehrung : ""}`;
}
// Fuer eine ganze Zeile eine Einheit: Zellen, die zwischen Mrd und Mio
// wechseln, lassen sich nicht nebeneinander lesen. Entscheiden tut der
// Median, nicht der groesste Wert: ein einzelnes Milliardenjahr neben neun
// Jahren in Millionen machte sonst aus den neun lauter "0,0".
function zeileneinheit(werte) {
  const betraege = werte.filter(Boolean).map(z => Math.abs(Number(z.wert))).sort((a, b) => a - b);
  const mitte = betraege.length ? betraege[Math.floor(betraege.length / 2)] : 0;
  return mitte >= 1e9 ? [1e9, "Mrd"] : [1e6, "Mio"];
}

// Firmendetail zeichnen und den Umschalter 12 Quartale / 10 Jahre verdrahten.
// Genutzt in der aufgeklappten Zeile der Durchschau.
function bindeFinanzdetail(inhalt, d) {
  inhalt.innerHTML = finanzdetailHtml(d);
  zeichneFinanzbilder(inhalt, d);
  inhalt.querySelector(".finanzansicht")?.addEventListener("click", e => {
    const knopf = e.target.closest("button");
    if (!knopf) return;
    finanzAnsicht = knopf.dataset.ansicht;
    inhalt.querySelectorAll(".finanzansicht button")
      .forEach(b => b.setAttribute("aria-pressed", b === knopf));
    inhalt.querySelector(".abschlussblock").innerHTML = abschlussHtml(d);
    zeichneFinanzbilder(inhalt, d);
  });
}

// Kurs, Umsatz und Nettoergebnis als drei kleine Bilder in einer Reihe, wie in
// Fassung 1: sie zeigen die Form, die Zahlen stehen in der Tabelle darunter.
// Die Saeulen folgen dem Umschalter 12 Quartale / 10 Jahre wie die Tabelle.
const KB = {b: 720, h: 88, oben: 7, unten: 14, links: 4, rechts: 46};
const SB = {b: 360, h: 88, oben: 10, unten: 14, links: 4, rechts: 4};

function kleinerKurs(kurs) {
  if (!kurs || !kurs.kurse || kurs.kurse.length < 2)
    return `<div class="diagramm"><div class="titel">Kurs</div><p class="leer" style="padding:10px 0">keine Kursreihe</p></div>`;
  const werte = kurs.kurse.map(p => Number(p.kurs));
  const min = Math.min(...werte), max = Math.max(...werte), spanne = (max - min) || 1;
  const ib = KB.b - KB.links - KB.rechts, ih = KB.h - KB.oben - KB.unten;
  const x = i => KB.links + i / (werte.length - 1) * ib;
  const y = v => KB.oben + ih - (v - min) / spanne * ih;
  const pfad = werte.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const boden = (KB.oben + ih).toFixed(1);
  const marken = [min, (min + max) / 2, max].map(v => `<line class="gitter" x1="${KB.links}" x2="${KB.links + ib}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"></line>
    <text class="achsentext" x="${KB.links + ib + 5}" y="${(y(v) + 3).toFixed(1)}">${zahl1(v)}</text>`).join("");
  const von = kurs.kurse[0].datum, bis = kurs.kurse[kurs.kurse.length - 1].datum;
  return `<div class="diagramm"><div class="titel">Kurs · ${roh(kurs.waehrung || "")} · ${tag(von)} – ${tag(bis)}</div>
    <svg viewBox="0 0 ${KB.b} ${KB.h}" preserveAspectRatio="none" role="img" aria-label="Kursverlauf">${marken}
      <path class="flaeche" d="${pfad}L${x(werte.length - 1).toFixed(1)},${boden}L${x(0).toFixed(1)},${boden}Z"></path>
      <path class="linie" d="${pfad}"></path></svg></div>`;
}

function kleineSaeulen(titel, reihen, schluessel) {
  const zeile = reihen && reihen.zeilen.find(z => z.schluessel === schluessel);
  if (!zeile) return `<div class="diagramm"><div class="titel">${titel}</div><p class="leer" style="padding:10px 0">keine Abschlüsse</p></div>`;
  const paare = reihen.spalten.map((sp, i) => ({sp, w: zeile.werte[i]})).filter(p => p.w);
  if (!paare.length) return "";
  const [teiler, einheit] = zeileneinheit(paare.map(p => p.w));
  const werte = paare.map(p => Number(p.w.wert) / teiler);
  const max = Math.max(0, ...werte), min = Math.min(0, ...werte);
  const ib = SB.b - SB.links - SB.rechts, ih = SB.h - SB.oben - SB.unten;
  const y = v => SB.oben + ih - (v - min) / ((max - min) || 1) * ih;
  const schritt = ib / paare.length, breite = Math.min(22, schritt * 0.62);
  const kurz = sp => finanzAnsicht === "jahr" ? sp.beschriftung.slice(-2) : sp.beschriftung.split(" ")[0];
  const saeulen = paare.map((p, i) => {
    const v = werte[i], x0 = SB.links + i * schritt + (schritt - breite) / 2;
    return `<rect class="saeule ${v < 0 ? "minus" : "plus"}${p.w.abgeleitet ? " abgeleitet" : ""}" x="${x0.toFixed(1)}"
        y="${Math.min(y(v), y(0)).toFixed(1)}" width="${breite.toFixed(1)}" height="${Math.max(1, Math.abs(y(v) - y(0))).toFixed(1)}" rx="2">
        <title>${roh(p.sp.beschriftung)}: ${zahl1(v)} ${einheit}</title></rect>
      <text class="achsentext" x="${(x0 + breite / 2).toFixed(1)}" y="${SB.h - 3}" text-anchor="middle">${roh(kurz(p.sp))}</text>`;
  }).join("");
  return `<div class="diagramm"><div class="titel">${titel} je ${finanzAnsicht === "jahr" ? "Jahr" : "Quartal"} · ${einheit} ${roh((zeile.waehrung || "").replace("/shares", ""))}</div>
    <svg viewBox="0 0 ${SB.b} ${SB.h}" role="img" aria-label="${titel}">
      <line class="gitter" x1="${SB.links}" x2="${SB.b - SB.rechts}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"></line>${saeulen}</svg></div>`;
}

function zeichneFinanzbilder(inhalt, d) {
  const reihen = finanzAnsicht === "jahr" ? d.reihen_jahr : d.reihen_quartal;
  const hatReihen = reihen && reihen.spalten && reihen.spalten.length;
  inhalt.querySelector(".finanzbilder").innerHTML = kleinerKurs(d.kurs)
    + (hatReihen ? kleineSaeulen("Umsatz", reihen, "umsatz") + kleineSaeulen("Nettoergebnis", reihen, "nettoergebnis") : "");
}

const TERMINART = {quartalszahlen: "Quartalszahlen", earnings_call: "Earnings Call",
  dividende: "Dividende", hauptversammlung: "Hauptversammlung"};

function finanzdetailHtml(d) {
  if (!d.gefunden) return `<p class="leer">Nichts zu dieser Position bekannt.</p>`;
  const k = d.kennzahlen || {};
  const termin = d.termine && d.termine[0];
  const spanne = d.kurs && d.kurs.spanne_52w;
  const karte = (b, w, n = "") => `<div class="karte klein"><div class="beschriftung">${b}</div>
    <div class="wert">${w || "–"}</div>${n ? `<div class="neben">${n}</div>` : ""}</div>`;
  const karten = [
    karte("Gewinn je Aktie", k.gewinn_je_aktie != null
          ? zahl2(k.gewinn_je_aktie) + " " + roh(k.gewinn_je_aktie_waehrung || "") : "", "laut Broker"),
    karte("KGV", zahl1(k.kgv), k.kgv == null ? "kein positiver Gewinn" : "Kurs zu Gewinn je Aktie"),
    karte("KBV", zahl1(k.kbv), "Kurs zu Buchwert"),
    karte("Beta", zahl2(k.beta), "Schwankung zum Markt"),
    karte("Mitarbeiter", ganz(k.mitarbeiter)),
    karte("52 Wochen", spanne
          ? `${zahl2(spanne.tief)} – ${zahl2(spanne.hoch)}` : "",
          spanne ? `zuletzt ${zahl2(spanne.letzter)} ${roh(d.kurs.waehrung || "")} · ${tag(spanne.stand)}` : "kein Kurs"),
    karte("Nächster Termin", termin ? tag(termin.datum) : "",
          termin ? (TERMINART[termin.art] || termin.titel) : "keiner bekannt"),
  ].join("");


  const sec = d.sec;
  const dividenden = d.dividenden.length ? `<h3 class="ausklapptitel">Dividenden</h3>
    <div class="rahmen rollbar"><table><thead><tr><th>Ex-Tag</th><th>Zahltag</th><th class="r">Je Aktie</th></tr></thead><tbody>${
      d.dividenden.map(v => `<tr><td class="zahl">${tag(v.ex_datum)}</td><td class="zahl">${tag(v.zahltag)}</td>
        <td class="r zahl">${zahl2(v.betrag)} ${roh(v.waehrung || "")}</td></tr>`).join("")}</tbody></table></div>` : "";

  return `<div class="ausklappkopf"><span class="klappneben">${roh(d.rechtsname || d.name)} · ${roh(d.isin)}${
      sec.cik ? ` · SEC-CIK ${sec.cik}` : ""}</span></div>
    <div class="karten eng">${karten}</div>
    <div class="finanzbilder"></div>
    <div class="reihe" style="margin-top:16px; margin-bottom:8px">
      <div class="achsen finanzansicht">
        <button data-ansicht="quartal" aria-pressed="${finanzAnsicht === "quartal"}">12 Quartale</button>
        <button data-ansicht="jahr" aria-pressed="${finanzAnsicht === "jahr"}">10 Jahre</button>
      </div>
      <span class="stand">${sec.letzter_bericht
        ? `letzter Bericht ${roh(sec.letzter_bericht.formular)} vom ${tag(sec.letzter_bericht.eingereicht_am)}` : ""}</span>
    </div>
    <div class="abschlussblock">${abschlussHtml(d)}</div>
    ${dividenden}`;
}

function abschlussHtml(d) {
  const sec = d.sec;
  const r = finanzAnsicht === "jahr" ? d.reihen_jahr : d.reihen_quartal;
  if (!r || !r.spalten.length) {
    return `<p class="leer" style="text-align:left; padding:10px 0">Keine Abschlüsse: ${
      roh(sec.grund || sec.begruendung || "")}</p>`;
  }
  const letzte = r.spalten.length - 1;
  const kopf = `<thead><tr><th>Kennzahl</th>${r.spalten.map((s, i) =>
    `<th class="r${i === letzte ? " juengst" : ""}" title="${roh(s.start ? tag(s.start) + " – " : "bis ")}${roh(tag(s.ende))}${
      s.formular ? " · " + roh(s.formular) : ""}">${roh(s.beschriftung)}${
      s.abgeleitet ? "<sup class=\"hinweis\">*</sup>" : ""}</th>`).join("")}</tr></thead>`;
  // Vier Gruppen in der Reihenfolge eines Berichts. Eine Gruppe ohne Zeilen
  // bekommt keine Ueberschrift.
  const GRUPPEN = [
    ["Gewinn und Verlust", ["umsatz", "umsatzwachstum", "bruttogewinn", "bruttomarge",
      "operatives_ergebnis", "nettoergebnis", "nettomarge", "gewinn_je_aktie", "forschung_entwicklung"]],
    ["Cashflow", ["operativer_cashflow"]],
    ["Bilanz", ["kasse", "bilanzsumme", "verbindlichkeiten", "eigenkapital", "eigenkapitalquote"]],
    ["Aktien", ["aktien_verwaessert"]],
  ];
  const zeileHtml = z => {
    let einheit = "";
    let wandle;
    if (z.einheit === "geld") {
      const [teiler, e] = zeileneinheit(z.werte);
      einheit = `${e} ${roh((z.waehrung || "").replace("/shares", ""))}`;
      wandle = w => zahl1(Number(w) / teiler);
    } else if (z.einheit === "je_aktie") {
      einheit = roh((z.waehrung || "").replace("/shares", ""));
      wandle = w => zahl2(w);
    } else if (z.einheit === "stueck") {
      einheit = "Mio";
      wandle = w => zahl1(Number(w) / 1e6);
    } else {
      wandle = w => pct(Number(w), 1);
    }
    return `<tr class="${z.art}"><td>${roh(z.name)}${einheit ? `<span class="einheit">${einheit}</span>` : ""}</td>${
      z.werte.map((w, i) => `<td class="r zahl${w && w.abgeleitet ? " abgeleitet" : ""}${
        w && Number(w.wert) < 0 ? " minus" : ""}${i === letzte ? " juengst" : ""}"${
        w && w.abgeleitet ? ' title="abgeleitet: Jahr minus Quartale bzw. kumulierter Zeitraum minus Vorquartale"' : ""}>${
        w ? wandle(w.wert) : ""}</td>`).join("")}</tr>`;
  };
  const zeilen = GRUPPEN.map(([titel, schluessel]) => {
    const drin = r.zeilen.filter(z => schluessel.includes(z.schluessel));
    if (!drin.length) return "";
    return `<tr class="gruppe"><td colspan="${r.spalten.length + 1}">${titel}</td></tr>`
      + drin.map(zeileHtml).join("");
  }).join("");
  return `<div class="rahmen rollbar"><table class="abschlusstabelle">${kopf}<tbody>${zeilen}</tbody></table></div>
    <p class="fussnote">Quelle: SEC EDGAR, XBRL-Daten der eingereichten Berichte (${roh(sec.sec_name || "")}, CIK ${sec.cik}).
      Beträge in der Berichtswährung. * abgeleitet: Jahr minus Quartale, kumulierter Zeitraum minus Vorquartale. Kursiv: gerechnet.
      Quartale heißen nach dem Monat, in dem sie enden.
      <a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${sec.cik}&type=10-&dateb=&owner=include&count=40" target="_blank" rel="noopener">Berichte bei der SEC</a></p>`;
}

// --- Nachrichten -----------------------------------------------------------
// Der Feed liest, was der Abruf gesammelt hat. Er bewertet nichts und fasst
// nichts zusammen: jede Zeile ist Zeitpunkt, Firma, Schlagzeile, Verlag, Weg.
const WEGNAME = {trade_republic: "Trade Republic", google_news: "Google News"};
let nachrichtenTage = 14;
let nachrichtenFirma = null;

// --- Das Briefing ----------------------------------------------------------
// Der einzige Text auf der Seite, der von aussen kommt. Er steht ueber dem
// Feed, weil er ihn zusammenfasst - und die Maszzeile darueber sagt, wieviel
// er dabei weggelassen hat. Ohne diese Zahl haelt man ein Dutzend Geschichten
// fuer alles, was gestern passiert ist.
// Die Grundlage steht am Rand als kurze Liste: wieviel gelesen wurde und
// wieviel weggelassen. Ohne diese Zahl haelt man ein Dutzend Geschichten fuer
// alles, was passiert ist.
const MASSFELDER = [
  ["Zeitraum", m => m.zeitraum_tage === 1 ? "1 Tag" : `${m.zeitraum_tage} Tage`],
  ["Meldungen", m => m.im_fenster ?? "–"],
  ["Firmen", m => m.firmen_im_fenster ?? "–"],
  ["Geschichten", m => m.geschichten],
  ["Im Volltext", m => m.mit_volltext],
  ["Fortsetzungen", m => m.fortsetzungen],
  ["Ausgelassen", m => m.ausgelassen, m => gruende(m).join("\n")],
];
const gruende = m => Object.entries(m.ausgelassen_je_grund)
  .sort((a, b) => b[1] - a[1]).map(([grund, n]) => `${GRUNDNAME[grund] ?? grund} ${n}`);
const GRUNDNAME = {
  kurskommentar: "nur Kurs", nur_erwaehnt: "nur erwähnt",
  automatentext: "Automat", nicht_mehr_untergebracht: "nicht untergebracht",
};

async function ladeBriefing() {
  const d = await hole("/api/briefing");
  const el = document.getElementById("briefing");
  const masse = document.getElementById("briefing-masse");
  const knopf = document.getElementById("briefing-erstellen");
  knopf.hidden = !d.modell_bereit;
  document.getElementById("briefing-tage").hidden = !d.modell_bereit;
  // Der naechtliche Lauf ist ein eigener Schalter, und er steht in einer Datei,
  // nicht auf der Seite. Wer das nicht liest, wartet auf einen Dienst, der
  // nicht laeuft. Der Stand steht unter Betrieb, die Zeile hier.
  const naechtlich = d.im_tageslauf
    ? "Der nächtliche Lauf schreibt es mit."
    : "Der nächtliche Lauf schreibt es nicht mit (BRIEFING_IM_TAGESLAUF in der .env, siehe Betrieb).";
  document.getElementById("briefing-hinweis").textContent = d.modell_bereit
    ? `Modell laut .env: ${d.modell}. Das Briefing geht mit den Schlagzeilen des Fensters an das Modell — der einzige Weg, auf dem Daten dieses Dashboards das Haus verlassen. ${naechtlich}`
    : `Kein Modell konfiguriert (${d.grund}). Ein Briefing lässt sich auch von Hand ablegen: uv run skripte/briefing.py --aus-datei text.md --modell "…".`;
  if (!d.briefing) {
    masse.innerHTML = "";
    el.innerHTML = `<div class="zustand"><b>Noch kein Briefing</b><p>${d.modell_bereit
      ? "„Briefing neu schreiben“ lässt das Modell die Meldungen des Fensters lesen."
      : "Ohne Modell lässt sich ein Briefing von Hand ablegen (Hinweis unten)."}</p></div>`;
    document.getElementById("briefing-stand").textContent = "";
    setze("kopf-lage-neben", "Noch kein Briefing");
    masse.innerHTML = "";
    baueInhalt();
    return;
  }
  const b = d.briefing, m = d.masszahlen;
  // Kopf: Wochentag und Datum, dann in einer Zeile, worauf der Text beruht.
  const stichtag = new Date(`${m.stichtag || b.datum}T12:00:00`).toLocaleDateString("de-DE",
    {weekday: "long", day: "numeric", month: "long", year: "numeric"});
  setze("kopf-lage-neben", [stichtag,
    `${m.im_fenster ?? "–"} Meldungen zu ${viele(m.firmen_im_fenster ?? 0, "Firma", "Firmen")}`,
    viele(m.geschichten ?? 0, "Geschichte", "Geschichten")].map(roh).join(" · "));
  document.getElementById("briefing-stand").textContent = `vom ${tag(b.datum)} · ${b.modell}`;
  masse.innerHTML = `<div class="randkopf">Grundlage</div>` + MASSFELDER.map(([name, wert, titel]) =>
    `<div class="randzeile"${titel ? ` title="${roh(titel(m))}"` : ""}><dt>${name}</dt><dd>${roh(wert(m))}</dd></div>`).join("");
  el.innerHTML = `<div class="blatttext">${markdown(b.text)}</div>` + (b.hinweise.length
    ? `<div class="hinweisfeld nein">Prüfung des Textes: ${b.hinweise.map(roh).join(" · ")}</div>` : "");
  baueInhalt();
}

// Inhaltsverzeichnis am Rand: jede Ueberschrift des Blatts, unter "Im Fokus"
// zusaetzlich jede Firma, mit der ein Absatz beginnt. Gebaut wird aus dem,
// was im Blatt steht - nichts wird nachformuliert. Spruenge laufen ueber
// scrollIntoView, nicht ueber #anker: der Anker ist schon der Bereich.
let _inhaltZaehler = 0;
function baueInhalt() {
  const nav = document.getElementById("briefing-inhalt");
  const ziel = el => (el.dataset.inhalt ||= `bl${++_inhaltZaehler}`);
  const eintrag = (el, text, klasse = "") =>
    `<button class="${klasse}" data-sprung="${ziel(el)}">${roh(text)}</button>`;
  let html = "";
  for (const teil of document.querySelectorAll("#lage .blatt > .blatt-teil")) {
    if (teil.tagName === "DETAILS") {
      html += `<div class="randgruppe">${eintrag(teil, teil.querySelector("summary h3").textContent, "randteil")}</div>`;
      continue;
    }
    const kapitel = [...teil.querySelectorAll(".kabschnitt")];
    if (!kapitel.length) continue;
    const titel = teil.querySelector(".blatt-kicker span").textContent;
    html += `<div class="randgruppe"><div class="randkopf">${roh(titel)}</div>` + kapitel.map(k => {
      const h = k.querySelector("h4");
      // Absaetze, die mit einem fetten Namen beginnen, sind die Geschichten.
      const firmen = [...k.querySelectorAll(":scope > p")].filter(p =>
        p.firstElementChild?.tagName === "B"
        && p.textContent.trimStart().startsWith(p.firstElementChild.textContent));
      return eintrag(k, h ? h.textContent : "") + (firmen.length > 1
        ? firmen.map(p => eintrag(p, p.firstElementChild.textContent, "randfirma")).join("") : "");
    }).join("") + `</div>`;
  }
  nav.innerHTML = html;

  markiereInhalt();
}
// Wo man gerade liest, ist im Verzeichnis hervorgehoben: der letzte Eintrag,
// dessen Anfang schon unter der Kopfleiste durch ist.
// Am Seitenende kommen die letzten Abschnitte nie oben an; dort gilt der
// letzte, der ueberhaupt im Bild ist.
let _sprungBis = 0;
function markiereInhalt() {
  if (Date.now() < _sprungBis) return;
  const nav = document.getElementById("briefing-inhalt");
  const amEnde = innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
  const grenze = amEnde ? innerHeight - 80 : Math.max(200, innerHeight * .3);
  let aktiv = null, erster = null;
  for (const k of nav.querySelectorAll("[data-sprung]")) {
    const el = document.querySelector(`#lage [data-inhalt="${k.dataset.sprung}"]`);
    if (!el) continue;
    erster ||= k;
    if (el.getBoundingClientRect().top <= grenze) aktiv = k;
    k.removeAttribute("aria-current");
  }
  (aktiv || erster)?.setAttribute("aria-current", "true");
}
window.addEventListener("scroll", () => { if (aktuell === "lage") markiereInhalt(); }, {passive: true});
window.addEventListener("scrollend", () => { _sprungBis = 0; if (aktuell === "lage") markiereInhalt(); });
document.getElementById("briefing-inhalt").addEventListener("click", e => {
  const k = e.target.closest("[data-sprung]");
  if (!k) return;
  const el = document.querySelector(`#lage [data-inhalt="${k.dataset.sprung}"]`);
  if (!el) return;
  if (el.tagName === "DETAILS") el.open = true;
  // Der angeklickte Eintrag ist der aktive, auch wenn er am Seitenende
  // nicht bis nach oben kommt; waehrend der Fahrt markiert der Lauf nicht um.
  k.parentElement.parentElement.querySelectorAll("[aria-current]").forEach(x => x.removeAttribute("aria-current"));
  k.setAttribute("aria-current", "true");
  _sprungBis = Date.now() + 1200;
  el.scrollIntoView({behavior: "smooth", block: "start"});
});

document.getElementById("briefing-erstellen").onclick = async e => {
  const knopf = e.currentTarget;
  const meldung = document.getElementById("briefing-meldung");
  const tage = document.getElementById("briefing-tage").value;
  knopf.disabled = true;
  meldung.textContent = "das Modell liest …";
  try {
    const d = await (await fetch(`/api/briefing/erstellen?tage=${tage}`, {method: "POST"})).json();
    meldung.textContent = d.fehler ? d.fehler : `neu vom ${tag(d.datum)}`;
    await ladeBriefing();
  } catch (fehler) {
    meldung.textContent = "fehlgeschlagen";
  } finally {
    knopf.disabled = false;
  }
};

async function ladeNachrichten() {
  const adresse = `/api/nachrichten?tage=${nachrichtenTage}`
    + (nachrichtenFirma ? `&firma=${encodeURIComponent(nachrichtenFirma)}` : "");
  const d = await hole(adresse);
  const liste = document.getElementById("nachrichten-liste");
  const chips = document.getElementById("nachrichten-firmen");
  if (!d.vorhanden) {
    chips.innerHTML = "";
    liste.innerHTML = `<p class="leer">${roh(d.hinweis)}</p>`;
    return;
  }
  document.querySelectorAll("#zeitraum button")
    .forEach(b => b.setAttribute("aria-pressed", Number(b.dataset.tage) === d.tage));

  const gesamt = d.firmen.reduce((s, f) => s + f.anzahl, 0);
  chips.innerHTML = [
    `<button class="chip" data-firma="" aria-pressed="${!nachrichtenFirma}">Alle<span
      class="zahl">${gesamt}</span></button>`,
    ...d.firmen.map(f => `<button class="chip${f.anzahl ? "" : " still"}"
      data-firma="${roh(f.firmen_id ?? "")}" aria-pressed="${nachrichtenFirma === f.firmen_id}"
      title="${pct(f.gewicht)} des Depots">${roh(f.name)}<span class="zahl">${f.anzahl}</span></button>`),
  ].join("");

  const stand = document.getElementById("nachrichten-stand");
  stand.textContent = d.stand.length
    ? "zuletzt geholt: " + d.stand.map(s => `${WEGNAME[s.quelle] ?? s.quelle} ${zeit(s.stand)}`).join(" · ")
    : "noch nie geholt";

  if (!d.meldungen.length) {
    liste.innerHTML = `<p class="leer">Keine Meldungen in den letzten ${d.tage} Tagen${
      nachrichtenFirma ? " zu dieser Firma" : ""}.</p>`;
  } else {
    // Ein Kasten je Tag, juengster zuerst - die Reihenfolge kommt vom Server.
    const heute = new Date().toLocaleDateString("de-DE");
    const tage = new Map();
    for (const m of d.meldungen) {
      const schluessel = new Date(m.veroeffentlicht_am).toLocaleDateString("de-DE");
      if (!tage.has(schluessel)) tage.set(schluessel, []);
      tage.get(schluessel).push(m);
    }
    liste.innerHTML = [...tage].map(([schluessel, ms]) => {
      const wann = new Date(ms[0].veroeffentlicht_am).toLocaleDateString("de-DE",
        {weekday: "long", day: "numeric", month: "long", year: "numeric"});
      return `<h3 class="tagkopf">${schluessel === heute ? "Heute · " : ""}${wann}<span
          class="klappneben">${viele(ms.length, "Meldung", "Meldungen")}</span></h3>
        <div class="rahmen"><div class="meldungen feed">${
          ms.map(m => meldungszeile(m, schluessel === heute)).join("")}</div></div>`;
    }).join("");
  }
  document.getElementById("nachrichten-hinweis").textContent = d.hinweis
    + (d.meldungen.length >= d.hoechstzahl
       ? ` Gezeigt werden die ${d.hoechstzahl} jüngsten; die Auswahl oben zählt alle.` : "");
}

function meldungszeile(m, mitUhrzeit) {
  const uhr = mitUhrzeit
    ? new Date(m.veroeffentlicht_am).toLocaleTimeString("de-DE", {hour: "2-digit", minute: "2-digit"})
    : "";
  const titel = m.url
    ? `<a href="${roh(m.url)}" target="_blank" rel="noopener">${roh(m.schlagzeile)}</a>`
    : roh(m.schlagzeile);
  const weg = [m.anbieter, m.sprache ? m.sprache.toUpperCase() : null,
               WEGNAME[m.quelle] ?? m.quelle].filter(Boolean).map(roh).join(" · ");
  return `<div class="meldung"><div class="kopf">
      <span class="datum zahl">${uhr}</span>
      <button class="firmenmarke" data-firma="${roh(m.firmen_id ?? "")}"
        title="Nur diese Firma">${roh(m.firma)}</button>
      <span class="schlagzeile">${titel}</span>
      <span class="quelle">${weg}</span>
    </div>${m.zusammenfassung ? `<div class="abriss">${roh(m.zusammenfassung)}</div>` : ""}</div>`;
}

document.getElementById("zeitraum").onclick = e => {
  const knopf = e.target.closest("button");
  if (!knopf) return;
  nachrichtenTage = Number(knopf.dataset.tage);
  ladeNachrichten();
};
// Firma waehlen - ueber die Auswahl oben oder ueber den Namen in der Zeile.
document.getElementById("nachrichtenblock").addEventListener("click", e => {
  const knopf = e.target.closest("[data-firma]");
  if (!knopf) return;
  nachrichtenFirma = knopf.dataset.firma || null;
  ladeNachrichten();
});
document.getElementById("nachrichten-abruf").onclick = async e => {
  const knopf = e.currentTarget;
  const meldung = document.getElementById("nachrichten-meldung");
  knopf.disabled = true;
  meldung.textContent = "holt …";
  try {
    const d = await (await fetch("/api/nachrichten/abruf", {method: "POST"})).json();
    meldung.textContent = `${d.gesamt} gelesen, ${viele(d.neu, "neue", "neue")}`
      + (d.warnungen.length ? ` · ${viele(d.warnungen.length, "Anfrage", "Anfragen")} fehlgeschlagen` : "");
    meldung.title = d.warnungen.join("\n");
    await ladeNachrichten();
  } catch (fehler) {
    meldung.textContent = "Abruf fehlgeschlagen";
  } finally {
    knopf.disabled = false;
  }
};

// --- Reiter und Schalter ---------------------------------------------------
// Das Briefing haengt nicht am Zeitraum des Feeds darunter: wer dort auf
// 30 Tage stellt, laedt die Meldungen neu, nicht den Text.
const ladeNachrichtenblatt = () => Promise.all([ladeBriefing(), ladeKommentar(), ladeNachrichten()]);
const lader = {depot: () => Promise.all([ladePortfolio(), ladeDepotErtraege()]), durchschau: ladeDurchschauSeite, risiko: ladeAnalyse,
  lage: ladeNachrichtenblatt, steuer: ladeSteuer,
  einschaetzungen: ladePrognosen, betrieb: ladeBetrieb};
let aktuell = "depot";

function zeigeBereich(ziel) {
  if (!lader[ziel]) ziel = "depot";
  aktuell = ziel;
  document.querySelectorAll("#reiter button[data-ziel]")
    .forEach(b => b.setAttribute("aria-selected", String(b.dataset.ziel === ziel)));
  document.querySelectorAll("main > section")
    .forEach(s => s.hidden = s.id !== ziel);
  if (location.hash.slice(1) !== ziel) history.replaceState(null, "", "#" + ziel);
  scrollTo(0, 0);
  lader[ziel]();
}

document.getElementById("reiter").onclick = e => {
  const knopf = e.target.closest("button[data-ziel]");
  if (!knopf) return;
  zeigeBereich(knopf.dataset.ziel);
};

document.getElementById("achsen").onclick = e => {
  const knopf = e.target.closest("button");
  if (!knopf) return;
  achse = knopf.dataset.achse;
  document.querySelectorAll("#achsen button")
    .forEach(b => b.setAttribute("aria-pressed", b === knopf));
  // Nur die Durchschau: Kennzahlen und Zeitachse haengen nicht an der Achse.
  ladeDurchschau();
}
// --- Abruf von Hand -------------------------------------------------------
// Derselbe Lauf wie nachts um 22:30, nur jetzt. Er dauert Minuten, deshalb
// startet der Server ihn im Nebenfaden und die Seite fragt nach - eine
// Antwort, auf die man zwei Minuten wartet, sieht aus wie ein Fehler.
const ABRUF_TAKT = 3000;
let abruf_uhr = null;

function abrufKnopf(stand) {
  const knopf = document.getElementById("abruf-knopf");
  if (stand.laeuft) {
    knopf.dataset.laeuft = "ja";
    knopf.disabled = true;
    const seit = stand.begonnen ? Math.round((Date.now() - new Date(stand.begonnen)) / 1000) : 0;
    knopf.textContent = `Abruf läuft … ${Math.floor(seit / 60)}:${
      String(seit % 60).padStart(2, "0")}`;
    return;
  }
  delete knopf.dataset.laeuft;
  knopf.disabled = false;
  knopf.textContent = "Daten abrufen";
}

async function abrufVerfolgen() {
  let stand;
  try { stand = await hole("/api/abruf"); } catch (f) { return; }
  abrufKnopf(stand);
  if (stand.laeuft) return;

  clearInterval(abruf_uhr); abruf_uhr = null;
  const meldung = document.getElementById("import-stand");
  if (stand.fehler) {
    if (meldung) meldung.innerHTML =
      `<span class="marke frist">Abruf fehlgeschlagen</span> ${text(stand.fehler)}`;
    return;
  }
  if (stand.ergebnis) {
    // Die ganze Seite neu aufbauen: nach einem Abruf ist jede Zahl darauf
    // eine andere, nicht nur die im Kopf.
    hole("/api/uebersicht").then(zeigeStand).catch(() => {});
    lader[aktuell]();
    nachzeichner.forEach(zeichne => zeichne());
  }
}

document.getElementById("abruf-knopf").onclick = async e => {
  const knopf = e.currentTarget;
  knopf.disabled = true;
  knopf.textContent = "startet …";
  try {
    const antwort = await fetch("/api/abruf", {method: "POST"});
    const stand = await antwort.json();
    abrufKnopf(stand);
    if (!abruf_uhr) abruf_uhr = setInterval(abrufVerfolgen, ABRUF_TAKT);
  } catch (fehler) {
    knopf.disabled = false;
    knopf.textContent = "Daten abrufen";
    const meldung = document.getElementById("import-stand");
    if (meldung) meldung.textContent = "Abruf nicht startbar: " + fehler;
  }
};

// Laeuft beim Laden der Seite schon einer, wird er weiterverfolgt - sonst
// stuende der Knopf bereit, waehrend im Hintergrund gearbeitet wird.
hole("/api/abruf").then(stand => {
  abrufKnopf(stand);
  if (stand.laeuft && !abruf_uhr) abruf_uhr = setInterval(abrufVerfolgen, ABRUF_TAKT);
}).catch(() => {});

const schalter = document.getElementById("diskret");
schalter.checked = diskret;
document.body.dataset.diskret = diskret ? "an" : "aus";
schalter.onchange = () => {
  diskret = schalter.checked;
  localStorage.setItem("diskret", diskret ? "an" : "aus");
  document.body.dataset.diskret = diskret ? "an" : "aus";
  lader[aktuell]();   // neu aufbauen, damit auch Zwischenergebnisse verschwinden
  nachzeichner.forEach(zeichne => zeichne());   // und die Rechner dazu
  if (aktuell === "durchschau") heimHerkunft();
};

// Beim Start: der Bereich aus der Adresse (#risiko …), sonst das Depot. Die
// Zaehler in der Leiste fuellen sich nebenbei, damit sie auf jedem Bereich stimmen.
hole("/api/uebersicht").then(zeigeStand).catch(() => {});
addEventListener("hashchange", () => { const z = location.hash.slice(1); if (z !== aktuell && lader[z]) zeigeBereich(z); });
const params = new URLSearchParams(location.search);
if (params.get("video") === "1") document.body.classList.add("video");
zeigeBereich(location.hash.slice(1));
// --- Nur fuer die neue Huelle ---------------------------------------------
// Das Skript darueber ist Zeile fuer Zeile das der ersten Fassung. Was hier
// steht, bedient ausschliesslich die beiden Teile, die es dort nicht gibt:
// den Bereichstitel in der Kopfleiste und die Wahl der Darstellung.

// Der Bereichsname stand dreimal in derselben Ecke: in der Marke, im Menue
// und als Ueberschrift der Kopfleiste. Die Ueberschrift ist gegangen - wo man
// ist, sagt der hervorgehobene Eintrag in der Leiste.
//
// Verloren ist der Name deshalb nicht, er steht jetzt im Reiter des Browsers.
// Dort war er bisher fuer alle sieben Bereiche derselbe, und wer zwei Fenster
// offen hat, konnte sie nicht auseinanderhalten.
const BEREICHSNAME = {
  depot: "Depot", durchschau: "Allokation & KPIs", risiko: "Risiko",
  lage: "Lage", steuer: "Steuer", einschaetzungen: "Einschätzungen", betrieb: "Betrieb",
};

// Zusaetzlich angemeldet, nicht ersetzt: der Umschalter der ersten Fassung
// haengt als onclick an derselben Leiste und bleibt unberuehrt.
function benenneReiter(ziel) {
  const name = BEREICHSNAME[ziel];
  if (name) document.title = `${name} · Portfolio Agent`;
}
document.getElementById("reiter").addEventListener("click", e => {
  const knopf = e.target.closest("button[data-ziel]");
  if (knopf) benenneReiter(knopf.dataset.ziel);
});
addEventListener("hashchange", () => benenneReiter(aktuell));
// Auch beim Laden: sonst hiesse der erste Reiter anders als jeder spaetere.
benenneReiter(aktuell);

// Drei Zustaende, nicht zwei: System, Hell, Dunkel. Die erste Fassung kennt
// nur das, was das Betriebssystem sagt - wer am hellen Schreibtisch dunkel
// arbeiten will, konnte das nicht sagen.
const THEMA_MARKE = "thema";
const themawahl = document.getElementById("themawahl");

function setzeThema(wahl) {
  if (wahl === "system") delete document.documentElement.dataset.thema;
  else document.documentElement.dataset.thema = wahl;
  try { localStorage.setItem(THEMA_MARKE, wahl); } catch (f) { /* geht auch ohne */ }
  for (const b of themawahl.querySelectorAll("button"))
    b.setAttribute("aria-pressed", String(b.dataset.thema === wahl));
}

themawahl.addEventListener("click", e => {
  const knopf = e.target.closest("button[data-thema]");
  if (knopf) setzeThema(knopf.dataset.thema);
});

let gemerkt = "system";
try { gemerkt = localStorage.getItem(THEMA_MARKE) || "system"; } catch (f) { /* egal */ }
setzeThema(gemerkt);
