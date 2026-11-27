// Einrichtung des Portfolio Agent – Schritte links, ein Schritt rechts (Vorbild iC Delta).
// Geheimes (PIN, Nummer, Schlüssel) wird nur gesendet, nie angezeigt oder im Browser gespeichert.
'use strict';

const SCHRITTE = [
  { id: 'start', titel: 'Willkommen' },
  { id: 'quelle', titel: 'Datenquelle' },
  { id: 'ki', titel: 'KI-Modell' },
  { id: 'steuer', titel: 'Steuer' },
  { id: 'sec', titel: 'SEC-Kontakt' },
  { id: 'test', titel: 'Überblick' },
];
const LAENDER = [['BW', 'Baden-Württemberg'], ['BY', 'Bayern'], ['BE', 'Berlin'], ['BB', 'Brandenburg'], ['HB', 'Bremen'],
  ['HH', 'Hamburg'], ['HE', 'Hessen'], ['MV', 'Mecklenburg-Vorpommern'], ['NI', 'Niedersachsen'], ['NW', 'Nordrhein-Westfalen'],
  ['RP', 'Rheinland-Pfalz'], ['SL', 'Saarland'], ['SN', 'Sachsen'], ['ST', 'Sachsen-Anhalt'], ['SH', 'Schleswig-Holstein'], ['TH', 'Thüringen']];
const CLAUDE_MODELLE = [['claude-sonnet-5-5', 'Claude Sonnet 5.5 (empfohlen)'], ['claude-opus-5-5', 'Claude Opus 5.5'], ['claude-haiku-5-5', 'Claude Haiku 5.5']];
const VIDEO = new URLSearchParams(location.search).get('video') === '1';

let S = null, aktiv = 0, wahl = null, ollamaListe = null;
let tr = { phase: 'bereit' }, trTakt = null, trNeu = false;
let csv = { pos: null, buch: null, pruefung: null, fehler: '', gespeichert: false, einlesen: '' };

const $ = (s, e = document) => e.querySelector(s);
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const zahl = (t, n = 2) => t == null ? '–' : Number(t).toLocaleString('de-DE', { minimumFractionDigits: 0, maximumFractionDigits: n });
const eur = t => t == null ? '–' : Number(t).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €';

async function api(pfad, daten) {
  const r = await fetch(pfad, daten === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten) });
  let d = null;
  try { d = await r.json(); } catch (e) { /* leer */ }
  if (!r.ok) throw new Error((d && d.fehler) || `Fehler ${r.status}`);
  return d;
}
async function laden() { S = await api('/api/einrichtung'); if (!wahl) wahlAusZustand(); }
async function speichern(werte) { S = await api('/api/einrichtung/speichern', { werte }); }

function wahlAusZustand() {
  const m = S.ki.kommentar_modell || '';
  const [art, name] = m.includes(':') ? [m.split(':')[0], m.slice(m.indexOf(':') + 1)] : ['keins', ''];
  wahl = {
    quelle: S.quelle || 'trade_republic',
    ki: art, claude: art === 'anthropic' && name ? name : 'claude-sonnet-5-5', ollama: art === 'ollama' ? name : '',
    ollamaAdresse: S.ki.ollama_adresse, betraege: S.ki.mit_betraegen,
    veranlagung: S.steuer.veranlagung, kirche: S.steuer.kirchensteuer, land: S.steuer.bundesland || '',
  };
}

const erledigt = id => ({ start: S.bestaetigt, quelle: S.quelle_bereit, ki: !!S.ki.kommentar_modell,
  steuer: S.steuer.gesetzt, sec: S.sec.gesetzt, test: false }[id]);

function navi() {
  $('#schritte').innerHTML = SCHRITTE.map((s, i) => {
    const gesperrt = i > 0 && !S.bestaetigt;
    const kl = i === aktiv ? 'aktiv' : !gesperrt && erledigt(s.id) ? 'erledigt' : '';
    return `<li class="${kl}" aria-disabled="${gesperrt}"><button data-i="${i}" ${gesperrt ? 'tabindex="-1"' : ''}>`
      + `<span class="nr">${kl === 'erledigt' ? '✓' : i + 1}</span><span class="titel">${s.titel}</span></button></li>`;
  }).join('');
}
$('#schritte').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (b && b.parentNode.getAttribute('aria-disabled') !== 'true') gehe(+b.dataset.i);
});

function fuss({ weiter = 'Weiter', zurueck = true, spaeter = false, weiterAus = false, weiterLink = '' } = {}) {
  const haupt = weiterLink ? `<a class="knopf haupt" href="${weiterLink}">${weiter}</a>`
    : `<button class="knopf haupt" data-akt="weiter" ${weiterAus ? 'disabled' : ''}>${weiter}</button>`;
  return `<div class="fuss"><div>${zurueck && aktiv > 0 ? '<button class="knopf leicht" data-akt="zurueck">← Zurück</button>' : ''}</div>
    <div class="rechts"><span class="meldung" id="meldung"></span>${spaeter ? '<button class="knopf leicht" data-akt="spaeter">Überspringen</button>' : ''}${haupt}</div></div>`;
}
const demoBand = () => S.demo && !VIDEO ? '<div class="demo-band">Demo · Es wird nichts gespeichert und nichts an Trade Republic geschickt.</div>' : '';
const meldung = t => { const m = $('#meldung'); if (m) m.textContent = t || ''; };

// --- Schritte -------------------------------------------------------------------

const SEITEN = {
  start() {
    return `${demoBand()}<h1>Willkommen beim Portfolio Agent</h1>
      <p class="lead">Der Portfolio Agent liest dein Depot, schaut durch Fonds und ETFs bis auf die einzelnen Firmen und zeigt, wo Klumpen und Risiken liegen. Alles läuft lokal auf deinem Rechner.</p>
      <h2>In wenigen Schritten startklar</h2>
      <ul class="bedingungen">
        <li><strong>Datenquelle:</strong> Trade Republic direkt koppeln oder eine CSV-Datei von jedem Broker hochladen.</li>
        <li><strong>KI-Modell:</strong> optional, für Managerkommentar, Briefing und den Chat.</li>
        <li><strong>Steuer:</strong> Freibetrag und Kirchensteuer für die Steuerlage.</li>
        <li><strong>SEC-Kontakt:</strong> optional, für Quartalszahlen von US-Firmen.</li>
      </ul>
      <h2>Haftungsausschluss</h2>
      <ul class="bedingungen">
        <li>Lernprojekt. Keine Anlageberatung und keine Steuerberatung.</li>
        <li>Für Trade Republic gibt es keine offizielle Schnittstelle. Genutzt wird die interne über die Open-Source-Bibliothek pytr, nur lesend. Sie kann sich jederzeit ändern.</li>
        <li>Deine Daten bleiben auf deinem Rechner, außer du schaltest ein Cloud-Modell ein.</li>
      </ul>
      <label class="haken"><input type="checkbox" id="bestaetigt" ${S.bestaetigt ? 'checked' : ''}> Ich habe das gelesen und nutze den Portfolio Agent auf eigenes Risiko.</label>
      ${fuss({ weiterAus: !S.bestaetigt })}`;
  },

  quelle() {
    const tr_ = wahl.quelle === 'trade_republic';
    return `${demoBand()}<h1>Woher kommen deine Depotdaten?</h1>
      <p class="lead">Wähle, wie der Portfolio Agent deine Positionen und Buchungen bekommt. Du kannst das später hier wieder ändern.</p>
      <div class="raster zwei">
        <button class="wahl" data-quelle="trade_republic" aria-pressed="${tr_}">
          ${S.tr.gekoppelt ? '<em>gekoppelt</em>' : ''}<b>Trade Republic</b>
          <span>Direkt aus deinem Konto: Positionen, Buchungen, Dokumente und Kursverlauf. Danach jede Nacht automatisch.</span>
          <div class="werte"><i class="da">automatisch</i><i>pytr, nur lesend</i></div></button>
        <button class="wahl" data-quelle="csv" aria-pressed="${!tr_}">
          ${S.csv.positionen ? `<em>${S.csv.positionen} Positionen</em>` : ''}<b>CSV-Import</b>
          <span>Von jedem Broker: eine Datei mit deinen Positionen, optional eine mit deinen Buchungen.</span>
          <div class="werte"><i class="da">jeder Broker</i><i>von Hand aktualisieren</i></div></button>
      </div>
      <div id="quellfeld">${tr_ ? trFeld() : csvFeld()}</div>
      ${fuss({ weiter: quelleBereit() ? 'Weiter' : 'Später einrichten' })}`;
  },

  ki() {
    const k = wahl.ki;
    return `${demoBand()}<h1>KI-Modell</h1>
      <p class="lead">Optional. Ein Sprachmodell schreibt den Managerkommentar und das Morgen-Briefing. Ohne Modell funktioniert alles andere genauso.</p>
      <h2>Kommentar und Briefing</h2>
      <div class="raster">
        <button class="wahl" data-ki="keins" aria-pressed="${k === 'keins'}"><b>Ohne Modell</b><span>Keine Kommentare. Nichts verlässt den Rechner.</span></button>
        <button class="wahl" data-ki="anthropic" aria-pressed="${k === 'anthropic'}"><b>Claude</b><span>Über die Anthropic-API. Braucht einen API-Schlüssel, ein Kommentar kostet wenige Cent.</span></button>
        <button class="wahl" data-ki="ollama" aria-pressed="${k === 'ollama'}"><b>Ollama, lokal</b><span>Ein offenes Modell auf deinem Rechner. Nichts geht nach außen.</span></button>
      </div>
      ${k === 'anthropic' ? `<div class="feldkarte"><div class="felder">
          <label>API-Schlüssel<input type="password" id="ki-schluessel" autocomplete="off" spellcheck="false" placeholder="${S.ki.anthropic_schluessel ? 'hinterlegt · leer lassen zum Behalten' : 'sk-ant-…'}"></label>
          <label>Modell<select id="ki-claude">${CLAUDE_MODELLE.map(([id, n]) => `<option value="${id}" ${id === wahl.claude ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div>
          <p class="leise" style="margin-top:10px">Den Schlüssel legst du in der <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">Anthropic Console</a> an. Er steht danach nur in deiner <code>${esc(S.datei)}</code>.</p></div>` : ''}
      ${k === 'ollama' ? `<div class="feldkarte"><div class="felder">
          <label>Adresse<input type="text" id="ki-adresse" value="${esc(wahl.ollamaAdresse)}" spellcheck="false"></label>
          <label>Modell${ollamaFeld()}</label></div>
          <p class="leise" style="margin-top:10px">Ollama gibt es unter <a href="https://ollama.com" target="_blank" rel="noopener">ollama.com</a>. Ein Modell holst du mit <code>ollama pull llama3.1</code>.</p></div>` : ''}
      ${k !== 'keins' ? `<label class="schalter"><input type="checkbox" id="ki-betraege" ${wahl.betraege ? 'checked' : ''}>
          <div><b>Beträge an das Modell</b><span>Aus: Das Modell sieht Gewichte in Prozent, nicht deine Euro-Beträge.</span></div></label>` : ''}
      <h2>Chat im Dashboard</h2>
      <p class="leise" style="margin:0 0 6px">Der Chat (✦ AI-Agent) nutzt ein Programm, bei dem du schon angemeldet bist, oder OpenRouter.</p>
      <table class="anbieter">
        <tr><td>Claude Code</td><td>${pille(S.ki.claude_code, 'gefunden', 'nicht gefunden')}</td><td class="leise">Nutzt deine Anmeldung bei Claude Code, ein Abo reicht.</td></tr>
        <tr><td>Codex</td><td>${pille(S.ki.codex, 'gefunden', 'nicht gefunden')}</td><td class="leise">Nutzt deine Anmeldung bei Codex.</td></tr>
        <tr><td>OpenRouter</td><td colspan="2"><input type="password" id="ki-openrouter" autocomplete="off" spellcheck="false" placeholder="${S.ki.openrouter_schluessel ? 'hinterlegt · leer lassen zum Behalten' : 'sk-or-… (optional)'}"></td></tr>
      </table>
      ${fuss({ spaeter: true })}`;
  },

  steuer() {
    return `${demoBand()}<h1>Steuer</h1>
      <p class="lead">Für die Steuerlage: wie viel vom Sparerpauschbetrag noch frei ist und was ein Verkauf an Steuern kosten würde. Sätze und Freibeträge stehen in der Datenbank, hier geht es nur um deine persönlichen Merkmale.</p>
      <h2>Veranlagung</h2>
      <div class="raster zwei">
        <button class="wahl" data-veranlagung="einzel" aria-pressed="${wahl.veranlagung !== 'zusammen'}"><b>Einzeln</b><span>1.000 € Sparerpauschbetrag im Jahr.</span></button>
        <button class="wahl" data-veranlagung="zusammen" aria-pressed="${wahl.veranlagung === 'zusammen'}"><b>Zusammen</b><span>2.000 € Sparerpauschbetrag, bei Ehe oder eingetragener Partnerschaft.</span></button>
      </div>
      <h2>Kirchensteuer</h2>
      <label class="schalter"><input type="checkbox" id="st-kirche" ${wahl.kirche ? 'checked' : ''}>
        <div><b>Ich zahle Kirchensteuer</b><span>In Bayern und Baden-Württemberg 8 %, sonst 9 % der Abgeltungsteuer.</span></div></label>
      <div class="felder" ${wahl.kirche ? '' : 'hidden'} id="st-landfeld"><label>Bundesland<select id="st-land"><option value="">bitte wählen</option>
        ${LAENDER.map(([k, n]) => `<option value="${k}" ${k === wahl.land ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div>
      ${fuss()}`;
  },

  sec() {
    const da = S.sec.gesetzt;
    return `${demoBand()}<h1>SEC-Kontakt</h1>
      <p class="lead">Optional. Für US-Firmen holt der Agent echte Quartalszahlen bei der US-Börsenaufsicht SEC (EDGAR), kostenlos und ohne Schlüssel. Die SEC verlangt dafür einen Namen und eine E-Mail-Adresse in jeder Anfrage.</p>
      <div class="feldkarte"><div class="fk-kopf"><b>Kontakt für die SEC</b>${da ? pille(true, 'hinterlegt') : ''}</div>
        <div class="felder">
          <label>Name<input type="text" id="sec-name" autocomplete="off" placeholder="${da ? 'hinterlegt · leer lassen zum Behalten' : 'Vorname Nachname'}"></label>
          <label>E-Mail<input type="email" id="sec-mail" autocomplete="off" placeholder="${da ? 'hinterlegt' : 'name@beispiel.de'}"></label>
        </div>
        <div class="hinweis">Die Angabe geht nur an die SEC, im Kopf jeder Anfrage. Ohne Kontakt werden keine Quartalszahlen geholt, der Rest funktioniert.</div>
        ${da ? '<div class="zeile"><button class="knopf leicht" data-akt="sec-weg">Kontakt entfernen</button></div>' : ''}
      </div>
      ${fuss({ spaeter: true })}`;
  },

  test() {
    const fehlt = S.pruefung.filter(p => p.status === 'fehler');
    return `${demoBand()}<h1>${fehlt.length ? 'Fast fertig' : 'Alles bereit'}</h1>
      <p class="lead">${fehlt.length ? 'Ein paar Punkte fehlen noch. Du kannst sie jederzeit hier nachholen.' : 'Die Einrichtung ist abgeschlossen. Mit „Daten abrufen“ im Dashboard holst du den ersten Stand.'}</p>
      <ul class="test">${S.pruefung.map(p => `<li><span class="z ${p.status}">${p.status === 'ok' ? '✓' : p.status === 'fehler' ? '!' : '–'}</span>
        <b>${esc(p.name)}</b><span class="t">${esc(p.text)}</span></li>`).join('')}</ul>
      <p class="leise" style="margin-top:16px">Alles steht in <code>${esc(S.datei)}</code>. Geheimes zeigt diese Seite nie an.</p>
      ${fuss({ weiter: 'Zum Dashboard', weiterLink: '/' })}`;
  },
};

const pille = (an, ja, nein = '') => an ? `<span class="pille ok">${ja}</span>` : (nein ? `<span class="pille">${nein}</span>` : '');
const quelleBereit = () => wahl.quelle === 'trade_republic' ? (S.tr.gekoppelt || tr.phase === 'fertig') : (S.csv.positionen > 0 || csv.gespeichert);

function ollamaFeld() {
  if (ollamaListe && ollamaListe.length)
    return `<select id="ki-ollama">${ollamaListe.map(m => `<option ${m === wahl.ollama ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select>`;
  return `<input type="text" id="ki-ollama" value="${esc(wahl.ollama)}" placeholder="${ollamaListe ? 'kein Modell gefunden, z. B. llama3.1' : 'z. B. llama3.1'}" spellcheck="false">`;
}

// --- Trade Republic ------------------------------------------------------------

function trFeld() {
  const p = tr.phase, laeuft = ['verbinde', 'app', 'code', 'pruefe'].includes(p);
  const fertig = p === 'fertig' || (S.tr.gekoppelt && !trNeu && !laeuft && p !== 'fehler');
  let inhalt;
  if (fertig) {
    inhalt = `<div class="ablauf ok"><span class="rund">✓</span><div><b>Gerät gekoppelt</b>
      <span class="leise">Die Sitzung ist geprüft. Telefonnummer und PIN sind nicht gespeichert.</span></div></div>
      <div class="zeile"><button class="knopf leicht" data-akt="neu-koppeln">Neu koppeln</button></div>`;
  } else if (p === 'verbinde') {
    inhalt = `<div class="ablauf"><span class="puls"></span><div><b>Verbinde mit Trade Republic …</b></div></div>`;
  } else if (p === 'app') {
    inhalt = `<div class="ablauf"><span class="puls"></span><div><b>Bitte in der Trade-Republic-App bestätigen</b>
      <span class="leise">Auf deinem Handy erscheint eine Anfrage. <span id="tr-rest">${tr.rest ? `Noch ${tr.rest} s.` : ''}</span></span></div></div>
      <div class="zeile"><button class="knopf leicht" data-akt="tr-abbrechen">Abbrechen</button></div>`;
  } else if (p === 'code') {
    inhalt = `<div class="ablauf"><span class="puls"></span><div><b>${tr.art === 'authenticator' ? 'Code aus deiner Authenticator-App' : 'Code aus der Trade-Republic-App oder SMS'}</b>
      <span class="leise"><span id="tr-rest">${tr.rest ? `Noch ${tr.rest} s.` : ''}</span></span></div></div>
      <div class="felder"><label class="kurz">Code<input type="text" class="code" id="tr-code" inputmode="numeric" autocomplete="one-time-code" maxlength="8"></label>
        <button class="knopf haupt" data-akt="tr-code">Bestätigen</button><button class="knopf leicht" data-akt="tr-abbrechen">Abbrechen</button></div>`;
  } else if (p === 'pruefe') {
    inhalt = `<div class="ablauf"><span class="puls"></span><div><b>Code wird geprüft …</b></div></div>`;
  } else {
    inhalt = `${p === 'fehler' ? `<div class="hinweis fehler">${esc(tr.fehler || 'Die Kopplung ist fehlgeschlagen.')}</div>` : ''}
      <div class="felder">
        <label>Telefonnummer<input type="tel" id="tr-nummer" autocomplete="off" spellcheck="false" placeholder="+49 170 1234567"></label>
        <label class="kurz">PIN<input type="password" id="tr-pin" inputmode="numeric" maxlength="4" autocomplete="off" placeholder="••••"></label>
        <button class="knopf haupt" data-akt="koppeln">Koppeln</button>
      </div>
      <div class="hinweis">Nummer und PIN gehen nur an Trade Republic, um dieses Gerät zu koppeln. Gespeichert wird beides nicht, nur der Sitzungsschlüssel unter <code>${esc(S.tr.sitzungsdatei)}</code>.</div>`;
  }
  return `<div class="feldkarte"><div class="fk-kopf"><b>Gerät mit Trade Republic koppeln</b>${fertig ? pille(true, 'gekoppelt') : ''}</div>
    <p class="leise">Einmalig, wie die Anmeldung im Browser. Danach liest der Agent ohne PIN weiter.</p>${inhalt}</div>`;
}

function zeigeQuellfeld() {
  const f = $('#quellfeld');
  if (f) f.innerHTML = wahl.quelle === 'trade_republic' ? trFeld() : csvFeld();
  const w = $('[data-akt="weiter"]');
  if (w) w.textContent = quelleBereit() ? 'Weiter' : 'Später einrichten';
}

function trBeobachten() {
  clearInterval(trTakt);
  trTakt = setInterval(async () => {
    let neu;
    try { neu = await api('/api/einrichtung/tr'); } catch (e) { return; }
    const wechsel = neu.phase !== tr.phase;
    tr = neu;
    if (wechsel) {
      if (tr.phase === 'fertig') { trNeu = false; await laden(); navi(); }
      if (aktiv === 1 && wahl.quelle === 'trade_republic') zeigeQuellfeld();
      if (aktiv === 1 && tr.phase === 'code') setTimeout(() => $('#tr-code')?.focus(), 30);
    } else {
      const r = $('#tr-rest');
      if (r) r.textContent = tr.rest ? `Noch ${tr.rest} s.` : '';
    }
    if (!['verbinde', 'app', 'code', 'pruefe'].includes(tr.phase)) clearInterval(trTakt);
  }, 1000);
}

// --- CSV ------------------------------------------------------------------------

function csvFeld() {
  return `<div class="feldkarte"><div class="fk-kopf"><b>CSV-Dateien hochladen</b>${S.csv.positionen && !csv.pruefung ? pille(true, `${S.csv.positionen} Positionen hinterlegt`) : ''}</div>
    <p class="leise">Spalten werden am Namen erkannt, Komma oder Semikolon, deutsche oder englische Zahlen. Pflicht ist nur die ISIN.</p>
    <div class="dateien">
      <label class="datei ${csv.pos ? 'gewaehlt' : ''}"><input type="file" accept=".csv,text/csv,text/plain" id="csv-pos">
        <b>Positionen</b><span>${esc(csv.pos?.name || 'Datei wählen')}</span><small>isin, bezeichnung, stueck, kurs, waehrung</small></label>
      <label class="datei ${csv.buch ? 'gewaehlt' : ''}"><input type="file" accept=".csv,text/csv,text/plain" id="csv-buch">
        <b>Buchungen <span class="leise" style="display:inline">optional</span></b><span>${esc(csv.buch?.name || 'Datei wählen')}</span><small>datum, art, isin, stueck, kurs, betrag_eur</small></label>
    </div>
    <div class="zeile leise">Vorlagen: <a href="/api/einrichtung/vorlage/positionen" download>positionen.csv</a> · <a href="/api/einrichtung/vorlage/buchungen" download>buchungen.csv</a>
      · Buchungsarten: kauf, verkauf, dividende, zins</div>
    <div id="csv-ergebnis">${csvErgebnis()}</div></div>`;
}

function csvErgebnis() {
  if (csv.fehler) return `<div class="hinweis fehler">${esc(csv.fehler)}</div>`;
  const p = csv.pruefung;
  if (!p) return '';
  const spalten = [...p.erkannt.positionen, ...p.erkannt.buchungen.map(s => 'buchung.' + s)];
  return `<div class="online"><div><small>Positionen</small><b>${p.positionen}</b></div><div><small>Buchungen</small><b>${p.buchungen}</b></div>
      <div><small>Wert laut Datei</small><b>${eur(p.summe_eur)}</b></div></div>
    <div class="chips">${spalten.map(s => `<i>${esc(s)}</i>`).join('')}</div>
    <table class="vorschau"><tr><th>ISIN</th><th>Bezeichnung</th><th class="r">Stück</th><th class="r">Kurs</th><th class="r">Wert</th></tr>
      ${p.beispiel.map(z => `<tr><td>${esc(z.isin)}</td><td>${esc(z.bezeichnung)}</td><td class="r">${zahl(z.stueck, 4)}</td>
        <td class="r">${z.kurs == null ? '–' : Number(z.kurs).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 4 }) + ' ' + esc(z.waehrung || '')}</td><td class="r">${eur(z.wert_eur)}</td></tr>`).join('')}</table>
    ${p.positionen > p.beispiel.length ? `<p class="leise">… und ${p.positionen - p.beispiel.length} weitere.</p>` : ''}
    ${p.warnungen.map(w => `<div class="hinweis warn">${esc(w)}</div>`).join('')}
    <div class="zeile">${csv.gespeichert
      ? `<span class="pille ok">gespeichert · Datenquelle ist CSV</span>
         <button class="knopf haupt" data-akt="einlesen" ${csv.einlesen === 'laeuft' ? 'disabled' : ''}>${csv.einlesen === 'laeuft' ? 'Liest ein …' : 'Jetzt einlesen'}</button>
         <span class="leise" id="csv-einlesen">${esc(csv.einlesen && csv.einlesen !== 'laeuft' ? csv.einlesen : '')}</span>`
      : '<button class="knopf haupt" data-akt="csv-speichern">Übernehmen</button>'}</div>`;
}

const csvZeigen = () => { const e = $('#csv-ergebnis'); if (e) e.innerHTML = csvErgebnis(); };

async function csvPruefen() {
  csv.fehler = ''; csv.pruefung = null; csv.gespeichert = false; csv.einlesen = '';
  if (!csv.pos) { zeigeQuellfeld(); return; }
  try {
    csv.pruefung = await api('/api/einrichtung/csv/pruefen', { positionen: csv.pos.text, buchungen: csv.buch?.text || '' });
  } catch (e) { csv.fehler = e.message; }
  zeigeQuellfeld();
}

async function leseDatei(eingabe, feld) {
  const f = eingabe.files[0];
  if (!f) return;
  if (f.size > 5e6) { csv.fehler = 'Die Datei ist zu groß (mehr als 5 MB).'; zeigeQuellfeld(); return; }
  csv[feld] = { name: f.name, text: await f.text() };
  await csvPruefen();
}

async function einlesen() {
  csv.einlesen = 'laeuft'; csvZeigen();
  if (S.demo) {
    await new Promise(r => setTimeout(r, 2200));
    csv.einlesen = `Eingelesen: ${csv.pruefung.positionen} Positionen, ${csv.pruefung.buchungen} Buchungen.`;
    csvZeigen(); return;
  }
  try {
    await api('/api/abruf', {});
  } catch (e) {
    if (!/409/.test(e.message) && !/laeuft/i.test(e.message)) { csv.einlesen = e.message; csvZeigen(); return; }
  }
  for (;;) {
    await new Promise(r => setTimeout(r, 1500));
    let st;
    try { st = await api('/api/abruf'); } catch (e) { continue; }
    if (st.laeuft) continue;
    csv.einlesen = st.fehler ? `Fehler: ${st.fehler}` : 'Eingelesen. Die Zahlen stehen jetzt im Dashboard.';
    csvZeigen(); await laden(); navi(); return;
  }
}

// --- Ablauf ------------------------------------------------------------------------

function zeige() {
  navi();
  $('#inhalt').innerHTML = SEITEN[SCHRITTE[aktiv].id]();
  if (SCHRITTE[aktiv].id === 'ki' && wahl.ki === 'ollama' && ollamaListe === null) holeOllama();
  scrollTo({ top: 0 });
}
function gehe(i) { aktiv = Math.max(0, Math.min(SCHRITTE.length - 1, i)); zeige(); }

async function holeOllama() {
  try { ollamaListe = (await api('/api/einrichtung/ollama')).modelle; } catch (e) { ollamaListe = []; }
  if (SCHRITTE[aktiv].id === 'ki' && wahl.ki === 'ollama') {
    if (!wahl.ollama && ollamaListe.length) wahl.ollama = ollamaListe[0];
    zeige();
  }
}

function merkeKi() {
  if ($('#ki-claude')) wahl.claude = $('#ki-claude').value;
  if ($('#ki-ollama')) wahl.ollama = $('#ki-ollama').value.trim();
  if ($('#ki-adresse')) wahl.ollamaAdresse = $('#ki-adresse').value.trim();
  if ($('#ki-betraege')) wahl.betraege = $('#ki-betraege').checked;
}

async function weiter() {
  const id = SCHRITTE[aktiv].id;
  if (id === 'start') {
    await speichern({ EINRICHTUNG_BESTAETIGT: 'ja' });
  } else if (id === 'quelle') {
    if (quelleBereit() && S.quelle !== wahl.quelle) await speichern({ DEPOT_QUELLE: wahl.quelle });
  } else if (id === 'ki') {
    merkeKi();
    const werte = { OPENROUTER_API_KEY: $('#ki-openrouter').value.trim() };
    if (wahl.ki === 'keins') werte.KOMMENTAR_MODELL = null;
    if (wahl.ki === 'anthropic') {
      const schluessel = $('#ki-schluessel').value.trim();
      if (!schluessel && !S.ki.anthropic_schluessel) throw new Error('Bitte den API-Schlüssel eintragen.');
      Object.assign(werte, { KOMMENTAR_MODELL: 'anthropic:' + wahl.claude, ANTHROPIC_API_KEY: schluessel });
    }
    if (wahl.ki === 'ollama') {
      if (!wahl.ollama) throw new Error('Bitte ein Ollama-Modell angeben.');
      Object.assign(werte, { KOMMENTAR_MODELL: 'ollama:' + wahl.ollama, OLLAMA_ADRESSE: wahl.ollamaAdresse });
    }
    if (wahl.ki !== 'keins') werte.KOMMENTAR_MIT_BETRAEGEN = wahl.betraege ? 'ja' : 'nein';
    await speichern(werte);
  } else if (id === 'steuer') {
    wahl.land = $('#st-land').value;
    if (wahl.kirche && !wahl.land) throw new Error('Bitte das Bundesland wählen.');
    await speichern({ STEUER_VERANLAGUNG: wahl.veranlagung, STEUER_KIRCHENSTEUER: wahl.kirche ? 'ja' : 'nein',
      STEUER_BUNDESLAND: wahl.kirche ? wahl.land : '' });
  } else if (id === 'sec') {
    const name = $('#sec-name').value.trim().replace(/\s+/g, ' '), mail = $('#sec-mail').value.trim();
    if (name || mail) {
      if (!name || !mail) throw new Error('Bitte Name und E-Mail angeben.');
      await speichern({ SEC_KONTAKT: `${name} ${mail}` });
    }
  }
  gehe(aktiv + 1);
}

$('#inhalt').addEventListener('click', async e => {
  const w = e.target.closest('.wahl');
  if (w) {
    if (w.dataset.quelle) { wahl.quelle = w.dataset.quelle; zeige(); }
    if (w.dataset.ki) { merkeKi(); wahl.ki = w.dataset.ki; zeige(); }
    if (w.dataset.veranlagung) { wahl.veranlagung = w.dataset.veranlagung; wahl.land = $('#st-land').value; zeige(); }
    return;
  }
  const b = e.target.closest('[data-akt]');
  if (!b) return;
  const akt = b.dataset.akt;
  try {
    if (akt === 'weiter') { b.disabled = true; await weiter(); }
    else if (akt === 'zurueck') gehe(aktiv - 1);
    else if (akt === 'spaeter') gehe(aktiv + 1);
    else if (akt === 'koppeln') {
      const nummer = $('#tr-nummer').value, pin = $('#tr-pin').value;
      tr = await api('/api/einrichtung/tr/start', { nummer, pin });
      $('#tr-pin').value = '';
      zeigeQuellfeld(); trBeobachten();
    } else if (akt === 'tr-code') {
      tr = await api('/api/einrichtung/tr/code', { code: $('#tr-code').value });
      zeigeQuellfeld();
    } else if (akt === 'tr-abbrechen') {
      tr = await api('/api/einrichtung/tr/abbrechen', {});
      clearInterval(trTakt); zeigeQuellfeld();
    } else if (akt === 'neu-koppeln') { trNeu = true; tr = { phase: 'bereit' }; zeigeQuellfeld(); }
    else if (akt === 'csv-speichern') {
      const d = await api('/api/einrichtung/csv/speichern', { positionen: csv.pos.text, buchungen: csv.buch?.text || '' });
      S = d.zustand; csv.gespeichert = true; navi(); zeigeQuellfeld();
    } else if (akt === 'einlesen') await einlesen();
    else if (akt === 'sec-weg') { await speichern({ SEC_KONTAKT: null }); zeige(); }
  } catch (fehler) {
    if (b.isConnected) b.disabled = false;
    const ort = $('#quellfeld .feldkarte');
    if (aktiv === 1 && ['koppeln', 'tr-code', 'csv-speichern'].includes(akt) && ort) {
      ort.querySelector('.hinweis.fehler.lokal')?.remove();
      ort.insertAdjacentHTML('beforeend', `<div class="hinweis fehler lokal">${esc(fehler.message)}</div>`);
    } else meldung(fehler.message);
  }
});

$('#inhalt').addEventListener('change', e => {
  if (e.target.id === 'bestaetigt') { const w = $('[data-akt="weiter"]'); if (w) w.disabled = !e.target.checked; }
  if (e.target.id === 'csv-pos') leseDatei(e.target, 'pos');
  if (e.target.id === 'csv-buch') leseDatei(e.target, 'buch');
  if (e.target.id === 'st-kirche') { wahl.kirche = e.target.checked; $('#st-landfeld').hidden = !wahl.kirche; }
  if (e.target.id === 'ki-adresse') { wahl.ollamaAdresse = e.target.value.trim(); }
});
$('#inhalt').addEventListener('keydown', e => {
  if (e.key !== 'Enter') return;
  if (e.target.id === 'tr-pin' || e.target.id === 'tr-nummer') $('[data-akt="koppeln"]')?.click();
  if (e.target.id === 'tr-code') $('[data-akt="tr-code"]')?.click();
});

(async () => {
  try {
    await laden();
    try { tr = await api('/api/einrichtung/tr'); } catch (e) { /* egal */ }
    if (['verbinde', 'app', 'code', 'pruefe'].includes(tr.phase)) trBeobachten();
    const ziel = SCHRITTE.findIndex(s => s.id === location.hash.slice(1));
    aktiv = !S.bestaetigt ? 0 : ziel >= 0 ? ziel : 0;
    zeige();
  } catch (e) {
    $('#inhalt').innerHTML = `<h1>Einrichtung nicht erreichbar</h1><div class="hinweis fehler">${esc(e.message)}</div>`;
  }
})();
