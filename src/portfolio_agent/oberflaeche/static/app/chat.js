/* chat.js – AI-Agent im Portfolio Agent. Aufbau und Gestaltung wie das Claude-Panel in iC Delta (agent/web/panel.js),
   aber ohne eigenen Agenten-Dienst: die Fragen gehen an POST /api/chat (NDJSON-Strom, portfolio_agent/chat/).
   Anbieter: Claude Code, Codex, OpenRouter (und Probe ohne Modell). Einstellungen bleiben im Browser (localStorage). */
(() => {
  'use strict';
  if (window.__kiPanel) return;
  window.__kiPanel = true;
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const merke = (k, v) => { try { localStorage.setItem('ki.' + k, v); } catch (e) { /* privat */ } };
  const gemerkt = (k, s) => { try { return localStorage.getItem('ki.' + k) ?? s; } catch (e) { return s; } };
  const SCHNELL = {
    depot: ['Erklär mir diese Seite.', 'Woran lag das Ergebnis vor allem?', 'Wie konzentriert ist das Depot?', 'Welche Positionen bremsen?'],
    durchschau: ['Erklär mir diese Seite.', 'Welche Firmen stecken über mehrere Fonds drin?', 'Wie hoch ist der USA-Anteil nach Durchschau?'],
    risiko: ['Erklär mir diese Seite.', 'Welche Regel ist gerissen und warum?', 'Wie würde ein breiter ETF die Konzentration ändern?'],
    firmen: ['Erklär mir diese Seite.', 'Was gab es zuletzt an Nachrichten zu meinen Einzelwerten?'],
    lage: ['Fass das Briefing in drei Sätzen zusammen.', 'Welche Geschichte betrifft mein Depot am stärksten?', 'Was davon ist Meinung, was Meldung?'],
    steuer: ['Erklär mir diese Seite.', 'Wie viel vom Freibetrag ist genutzt?', 'Was würde ein Teilverkauf der größten Position steuerlich bedeuten?'],
    einschaetzungen: ['Erklär mir diese Seite.', 'Wie ist die Trefferbilanz?', 'Welche Einschätzungen sind bald fällig?'],
    betrieb: ['Erklär mir diese Seite.', 'Wann wurden die Daten zuletzt abgerufen?'],
  };
  const WERKZEUG = { bestand: 'liest den Bestand', durchschau: 'rechnet die Durchschau', durchschau_firma: 'zerlegt eine Firma', abweichung: 'vergleicht mit dem Ziel',
    position_detail: 'liest eine Position', risikoprofil: 'liest das Risikoprofil', position_pruefen: 'rechnet einen Kauf durch', nachrichtenfeed: 'liest Nachrichten',
    finanzdaten: 'liest Finanzdaten', kommentar: 'liest den Managerkommentar', briefing: 'liest das Briefing', transaktionen: 'liest Buchungen', steuerlage: 'liest die Steuerlage',
    teilverkauf: 'rechnet einen Teilverkauf', kosten: 'liest Kosten', dokument: 'liest Dokumente', prognose_eintragen: 'schreibt ins Logbuch', prognose_pruefen: 'prüft das Logbuch' };

  // ---------------- Gestaltung: aus iC Delta übernommen ----------------
  const css = document.createElement('style');
  css.textContent = `

  :root { --ki-breite: 440px; }
  #ki-knopf { position: fixed; right: 22px; bottom: 22px; z-index: 900; display: inline-flex; align-items: center; gap: 9px; padding: 11px 18px 11px 14px;
    font: 600 13px/1 -apple-system, BlinkMacSystemFont, system-ui, sans-serif; letter-spacing: .01em; color: var(--ton-1); cursor: pointer;
    border: 1px solid color-mix(in srgb, var(--akzent) 38%, transparent); border-radius: 14px;
    background: linear-gradient(120deg, color-mix(in srgb, var(--akzent) 24%, var(--karte)), var(--karte) 75%); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    box-shadow: inset 0 1px 0 rgb(255 255 255 / .07), 0 10px 28px rgb(0 0 0 / .35), 0 0 22px color-mix(in srgb, var(--akzent) 16%, transparent);
    transition: border-color .2s, box-shadow .2s, transform .2s; }
  #ki-knopf .ki-stern { color: var(--akzent); font-size: 15px; text-shadow: 0 0 8px color-mix(in srgb, var(--akzent) 70%, transparent); }
  #ki-knopf:hover { transform: translateY(-1px); border-color: color-mix(in srgb, var(--akzent) 65%, transparent);
    box-shadow: inset 0 1px 0 rgb(255 255 255 / .09), 0 12px 32px rgb(0 0 0 / .4), 0 0 28px color-mix(in srgb, var(--akzent) 26%, transparent); }
  body.ki-offen #ki-knopf { display: none; }
  body.ki-offen .spalte { margin-right: var(--ki-breite); }
  .spalte { transition: margin-right .25s ease; }
  #ki-panel { position: fixed; top: 0; right: 0; height: 100vh; width: var(--ki-breite); z-index: 950; display: flex; flex-direction: column;
    background: var(--karte); border-left: 1px solid var(--linie); color: var(--ton-1); font: 400 13px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; -webkit-font-smoothing: antialiased; }
  #ki-panel[hidden] { display: none; }
  #ki-kopf { display: flex; align-items: center; gap: 8px; padding: 12px 14px; border-bottom: 1px solid var(--linie); }
  #ki-kopf .ki-titel { font-weight: 600; font-size: 13.5px; }
  #ki-kopf .ki-titel small { color: var(--ton-3); font-weight: 400; margin-left: 6px; font-size: 11px; }
  #ki-kopf .ki-status { margin-left: auto; display: flex; align-items: center; gap: 6px; color: var(--ton-3); font-size: 11px; }
  #ki-kopf .ki-status i { width: 7px; height: 7px; border-radius: 50%; background: var(--ton-3); display: inline-block; }
  #ki-kopf .ki-status.ki-live i { background: var(--gut); } #ki-kopf .ki-status.ki-off i { background: var(--kritisch); }
  #ki-kopf button { border: 0; background: none; color: var(--ton-2); font: inherit; font-size: 15px; cursor: pointer; padding: 2px 5px; border-radius: 6px; }
  #ki-kopf button:hover { background: var(--karte-tief); color: var(--ton-1); }
  #ki-lauf { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
  .ki-msg { max-width: 100%; padding: 9px 12px; border-radius: 12px; font-size: 13px; line-height: 1.5; word-wrap: break-word; }
  .ki-msg.user { align-self: flex-end; background: var(--akzent-weich); color: var(--ton-1); border-bottom-right-radius: 4px; max-width: 88%; }
  .ki-msg.assistant { align-self: stretch; background: var(--karte-tief); border-bottom-left-radius: 4px; }
  .ki-msg.error { align-self: stretch; background: var(--kritisch-weich); color: var(--ton-1); font-size: 12px; }
  .ki-msg p { margin: 0 0 6px; } .ki-msg p:last-child { margin: 0; } .ki-msg ul, .ki-msg ol { margin: 2px 0 6px; padding-left: 18px; } .ki-msg li { margin: 1px 0; }
  .ki-msg code { font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; background: var(--karte); border: 1px solid var(--linie); border-radius: 4px; padding: 0 4px; }
  .ki-msg pre { background: var(--karte); border: 1px solid var(--linie); border-radius: 6px; padding: 8px 10px; overflow-x: auto; font-size: 11.5px; margin: 4px 0 6px; } .ki-msg pre code { border: 0; padding: 0; background: none; }
  .ki-msg b { font-weight: 600; }
  .ki-schritt { align-self: flex-start; display: inline-flex; align-items: center; gap: 7px; font-size: 11.5px; color: var(--ton-2); padding: 2px 10px 2px 8px; border: 1px solid var(--linie); border-radius: 999px; background: var(--karte); }
  .ki-schritt i { width: 6px; height: 6px; border-radius: 50%; background: var(--warn); flex: none; }
  .ki-schritt.done i { background: var(--gut); } .ki-schritt.err i { background: var(--kritisch); } .ki-schritt.run i { animation: ki-puls 1s infinite; }
  .ki-schritt span { color: var(--ton-3); font-family: ui-monospace, Menlo, monospace; font-size: 10.5px; max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @keyframes ki-puls { 50% { opacity: .3; } }
  #ki-heute { padding: 0 14px; flex: none; max-height: 55vh; overflow-y: auto; overscroll-behavior: contain; }
  #ki-heute .ki-mehr { position: sticky; bottom: 0; background: var(--karte-tief); width: 100%; text-align: left; padding: 4px 0 2px; }
  #ki-lauf { min-height: 0; }
  .ki-chips { flex: none; }
  .ki-karte { background: var(--karte-tief); border: 1px solid var(--linie); border-radius: 10px; padding: 10px 12px; margin-top: 12px; font-size: 12.5px; }
  .ki-karte .ki-ueber { color: var(--ton-3); font-size: 10.5px; text-transform: uppercase; letter-spacing: .07em; margin-bottom: 4px; display: flex; gap: 8px; }
  .ki-karte .ki-ueber span:last-child { margin-left: auto; text-transform: none; letter-spacing: 0; }
  .ki-karte.zu .ki-inhalt { max-height: 110px; overflow: hidden; -webkit-mask-image: linear-gradient(#000 60%, transparent); mask-image: linear-gradient(#000 60%, transparent); }
  .ki-karte .ki-mehr { border: 0; background: none; color: var(--akzent); font: inherit; font-size: 11.5px; cursor: pointer; padding: 2px 0 0; }
  .ki-chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 12px 14px 0; }
  .ki-chips button { font: inherit; font-size: 12px; color: var(--ton-2); background: var(--karte); border: 1px solid var(--linie); border-radius: 999px; padding: 5px 11px; cursor: pointer; text-align: left; }
  .ki-chips button:hover { border-color: var(--linie-stark); color: var(--ton-1); }
  #ki-fuss { border-top: 1px solid var(--linie); padding: 8px 14px 12px; }
  #ki-kosten { color: var(--ton-3); font-size: 10.5px; min-height: 14px; margin-bottom: 6px; font-variant-numeric: tabular-nums; }
  .ki-eingabe { display: flex; gap: 8px; align-items: flex-end; }
  .ki-eingabe textarea { flex: 1; resize: none; font: inherit; font-size: 13px; color: var(--ton-1); background: var(--karte-tief); border: 1px solid var(--linie); border-radius: 10px; padding: 8px 10px; max-height: 140px; }
  .ki-eingabe textarea:focus { outline: none; border-color: var(--akzent); }
  .ki-eingabe button { border: 0; border-radius: 10px; padding: 9px 14px; font: 600 12.5px/1 inherit; font-family: inherit; background: var(--akzent); color: var(--karte); cursor: pointer; }
  .ki-eingabe button#ki-stopp { background: var(--kritisch); }
  .ki-eingabe button[disabled] { opacity: .5; cursor: default; }
  #ki-einst { padding: 12px 14px; font-size: 12.5px; border-bottom: 1px solid var(--linie); display: grid; gap: 8px; }
  #ki-einst[hidden] { display: none; }
  #ki-einst label { display: grid; grid-template-columns: 130px 1fr; align-items: center; gap: 8px; color: var(--ton-2); font-size: 12px; }
  #ki-einst input[type=text], #ki-einst select, #ki-einst input[type=time] { font: inherit; font-size: 12.5px; color: var(--ton-1); background: var(--karte-tief); border: 1px solid var(--linie); border-radius: 6px; padding: 5px 8px; }
  #ki-einst .ki-reihe { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  #ki-einst .ki-reihe button { font: inherit; font-size: 12px; color: var(--ton-2); background: var(--karte); border: 1px solid var(--linie); border-radius: 999px; padding: 5px 12px; cursor: pointer; }
  #ki-einst .ki-hinweis { color: var(--ton-3); font-size: 11px; }
  .ki-fragen { order: 3; flex: none; margin-left: 4px; border: 1px solid var(--linie); background: var(--karte); color: var(--ton-3); border-radius: 999px; font: inherit; font-size: 10.5px; padding: 2px 9px; cursor: pointer; }
  .ki-fragen:hover { color: var(--akzent); border-color: var(--akzent); }
  .ki-hervor { outline: 2px solid var(--akzent) !important; outline-offset: 3px; border-radius: 9px; animation: ki-hervor 1.2s ease-in-out 3; }
  @keyframes ki-hervor { 50% { outline-color: transparent; } }
  @media (max-width: 1100px) { body.ki-offen .spalte { margin-right: 0; } #ki-panel { width: min(100vw, 480px); box-shadow: -8px 0 30px rgb(0 0 0 / .25); } }

  /* ===== Gestaltung (21.10.2026): Glas, blaues Licht, klare Kopfzeile, Eingabe als eine Fläche – Grün bleibt den Kursen ===== */
  #ki-panel { background: radial-gradient(460px 280px at 100% -4%, color-mix(in srgb, var(--akzent) 14%, transparent), transparent 70%),
    linear-gradient(180deg, rgb(255 255 255 / .02), transparent 35%), color-mix(in srgb, var(--flaeche) 88%, transparent);
    backdrop-filter: blur(22px) saturate(1.2); -webkit-backdrop-filter: blur(22px) saturate(1.2);
    border-left: 1px solid rgb(255 255 255 / .07); box-shadow: -18px 0 50px rgb(0 0 0 / .35); }
  #ki-kopf { gap: 11px; padding: 14px 14px 14px 16px; border-bottom: 1px solid var(--linie); }
  .ki-avatar { width: 34px; height: 34px; flex: none; border-radius: 11px; display: grid; place-items: center; font-size: 15px; color: #fff;
    background: linear-gradient(135deg, #63bdf7, #2a83d6); box-shadow: inset 0 1px 0 rgb(255 255 255 / .25), 0 4px 14px color-mix(in srgb, var(--akzent) 32%, transparent); }
  .ki-titelblock { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
  #ki-kopf .ki-titel { font-size: 14px; font-weight: 650; letter-spacing: -.01em; line-height: 1.25; }
  #ki-kopf #ki-modell { color: var(--ton-3); font-size: 11px; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  #ki-kopf .ki-status { margin-left: auto; flex: none; gap: 7px; padding: 4px 10px 4px 9px; border-radius: 999px; font-size: 11px; color: var(--ton-2);
    background: rgb(255 255 255 / .04); border: 1px solid var(--linie); white-space: nowrap; }
  #ki-kopf .ki-status i { width: 6px; height: 6px; }
  #ki-kopf .ki-status.ki-live i { background: var(--akzent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--akzent) 18%, transparent), 0 0 8px var(--akzent); }
  .ki-aktionen { display: flex; gap: 2px; flex: none; }
  #ki-kopf .ki-aktionen button { width: 30px; height: 30px; padding: 0; display: grid; place-items: center; border-radius: 9px; font-size: 14px; color: var(--ton-3); }
  #ki-kopf .ki-aktionen button:hover { background: rgb(255 255 255 / .06); color: var(--ton-1); }
  #ki-heute { padding: 0 16px; }
  .ki-karte { background: linear-gradient(180deg, rgb(255 255 255 / .035), rgb(255 255 255 / .012)); border: 1px solid rgb(255 255 255 / .07); border-radius: 14px;
    padding: 12px 14px 10px; margin-top: 14px; box-shadow: inset 0 1px 0 rgb(255 255 255 / .04); }
  .ki-karte .ki-ueber { margin-bottom: 6px; }
  #ki-heute .ki-mehr { background: none; }
  .ki-chips { padding: 16px 16px 0; gap: 7px; }
  .ki-chips-titel { width: 100%; font-size: 10.5px; text-transform: uppercase; letter-spacing: .08em; color: var(--ton-3); margin-bottom: 1px; }
  .ki-chips button { background: rgb(255 255 255 / .03); border: 1px solid rgb(255 255 255 / .08); border-radius: 12px; padding: 7px 12px; color: var(--ton-2);
    transition: border-color .15s, background .15s, color .15s; }
  .ki-chips button:hover { border-color: color-mix(in srgb, var(--akzent) 45%, transparent); background: color-mix(in srgb, var(--akzent) 10%, transparent); color: var(--ton-1); }
  #ki-lauf { padding: 16px; gap: 12px; }
  .ki-msg { font-size: 13.2px; line-height: 1.6; }
  .ki-msg.user { background: linear-gradient(135deg, color-mix(in srgb, var(--akzent) 32%, var(--karte-tief)), color-mix(in srgb, var(--akzent) 16%, var(--karte-tief)));
    border: 1px solid color-mix(in srgb, var(--akzent) 28%, transparent); border-radius: 16px 16px 4px 16px; padding: 9px 13px; }
  .ki-msg.assistant { background: rgb(255 255 255 / .03); border: 1px solid rgb(255 255 255 / .06); border-radius: 16px 16px 16px 4px; padding: 11px 14px;
    box-shadow: inset 0 1px 0 rgb(255 255 255 / .03); }
  .ki-msg.error { border-radius: 12px; }
  .ki-schritt { background: rgb(255 255 255 / .03); border-color: rgb(255 255 255 / .07); }
  .ki-schritt i, .ki-schritt.done i { background: var(--akzent); }
  .ki-schritt.done i { opacity: .55; } .ki-schritt.run i { box-shadow: 0 0 6px var(--akzent); }
  #ki-fuss { border-top: 0; padding: 10px 16px 14px; }
  .ki-eingabe { align-items: flex-end; gap: 4px; background: rgb(255 255 255 / .035); border: 1px solid rgb(255 255 255 / .09); border-radius: 16px;
    padding: 5px 5px 5px 3px; transition: border-color .2s, box-shadow .2s; }
  .ki-eingabe:focus-within { border-color: color-mix(in srgb, var(--akzent) 60%, transparent);
    box-shadow: 0 0 0 4px color-mix(in srgb, var(--akzent) 12%, transparent), 0 0 24px color-mix(in srgb, var(--akzent) 10%, transparent); }
  .ki-eingabe textarea, .ki-eingabe textarea:focus { background: transparent; border: 0; padding: 8px 10px; font-size: 13.5px; }
  .ki-eingabe button { width: 36px; height: 36px; padding: 0; display: grid; place-items: center; border-radius: 11px; flex: none; color: #fff;
    background: linear-gradient(135deg, #63bdf7, #2a83d6); box-shadow: inset 0 1px 0 rgb(255 255 255 / .25), 0 4px 12px color-mix(in srgb, var(--akzent) 28%, transparent); }
  .ki-eingabe button svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
  .ki-eingabe button#ki-stopp { background: var(--kritisch); box-shadow: none; } .ki-eingabe button#ki-stopp svg { fill: currentColor; stroke: none; }
  .ki-eingabe button[hidden] { display: none; }
  #ki-kosten { margin: 7px 4px 0; min-height: 13px; }
  /* Einstellungen: Gruppen als Glas-Karten, Felder untereinander, Schalter statt Häkchen */
  #ki-einst { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px 16px; flex: 1 1 auto; min-height: 0; overflow-y: auto; border-bottom: 1px solid var(--linie);
    background: linear-gradient(180deg, rgb(255 255 255 / .015), transparent); }
  #ki-einst[hidden] { display: none; }
  .ke-gruppe { display: flex; flex-direction: column; gap: 10px; padding: 12px 14px 13px; border-radius: 14px; background: rgb(255 255 255 / .03);
    border: 1px solid rgb(255 255 255 / .07); box-shadow: inset 0 1px 0 rgb(255 255 255 / .04); }
  .ke-titel { font-size: 10.5px; text-transform: uppercase; letter-spacing: .08em; color: var(--ton-3); }
  .ke-zwei { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  #ki-einst .ke-feld { display: flex; flex-direction: column; align-items: stretch; gap: 5px; min-width: 0; text-align: left; grid-template-columns: none; }
  /* Offene Einstellungen bekommen das ganze Panel; Morgenlage, Vorschläge und Verlauf kommen beim Schließen zurück */
  #ki-panel:has(#ki-einst:not([hidden])) :is(#ki-heute, .ki-chips, #ki-lauf, #ki-fuss) { display: none; }
  #ki-einst .ke-feld > span { font-size: 11.5px; color: var(--ton-2); }
  #ki-einst .ke-feld select, #ki-einst .ke-feld input[type=time] { width: 100%; min-width: 0; box-sizing: border-box; font: inherit; font-size: 12.5px; color: var(--ton-1);
    background: rgb(255 255 255 / .04); border: 1px solid rgb(255 255 255 / .09); border-radius: 10px; padding: 8px 10px; text-overflow: ellipsis; }
  #ki-einst .ke-feld select:focus, #ki-einst .ke-feld input:focus { outline: none; border-color: color-mix(in srgb, var(--akzent) 60%, transparent); box-shadow: 0 0 0 3px color-mix(in srgb, var(--akzent) 12%, transparent); }
  #ki-einst .ke-feld input[type=time] { font-variant-numeric: tabular-nums; }
  #ki-einst .ke-schalter { display: flex; align-items: center; justify-content: space-between; gap: 14px; cursor: pointer; grid-template-columns: none; }
  .ke-schalter > span { display: flex; flex-direction: column; gap: 1px; text-align: left; }
  .ke-schalter b { font-weight: 600; font-size: 12.5px; color: var(--ton-1); }
  .ke-schalter small { font-size: 11.5px; color: var(--ton-3); }
  .ke-schalter input { appearance: none; -webkit-appearance: none; flex: none; width: 36px; height: 21px; margin: 0; border-radius: 999px; position: relative; cursor: pointer;
    background: rgb(255 255 255 / .1); border: 1px solid rgb(255 255 255 / .08); transition: background .2s, box-shadow .2s; }
  .ke-schalter input::after { content: ""; position: absolute; top: 2px; left: 2px; width: 15px; height: 15px; border-radius: 50%; background: #fff;
    box-shadow: 0 1px 3px rgb(0 0 0 / .35); transition: transform .2s; }
  .ke-schalter input:checked { background: linear-gradient(135deg, #63bdf7, #2a83d6); box-shadow: 0 0 10px color-mix(in srgb, var(--akzent) 35%, transparent); }
  .ke-schalter input:checked::after { transform: translateX(15px); }
  #ki-einst .ki-hinweis { font-size: 11px; line-height: 1.5; color: var(--ton-3); }
  #ki-einst .ki-hinweis code { font-size: 10.5px; background: rgb(255 255 255 / .05); border: 1px solid rgb(255 255 255 / .07); border-radius: 5px; padding: 0 4px; }
  .ke-da { color: var(--akzent); font-weight: 600; } .ke-fehlt { color: var(--warn); font-weight: 600; }
  .ke-knoepfe { display: flex; flex-wrap: wrap; gap: 8px; }
  .ke-knoepfe button { font: inherit; font-size: 12px; color: var(--ton-2); background: rgb(255 255 255 / .035); border: 1px solid rgb(255 255 255 / .09);
    border-radius: 11px; padding: 8px 13px; cursor: pointer; transition: border-color .15s, color .15s; }
  .ke-knoepfe button:hover { border-color: color-mix(in srgb, var(--akzent) 45%, transparent); color: var(--ton-1); }
  .ke-knoepfe .ke-haupt { color: #fff; font-weight: 600; border: 0; background: linear-gradient(135deg, #63bdf7, #2a83d6);
    box-shadow: inset 0 1px 0 rgb(255 255 255 / .25), 0 4px 12px color-mix(in srgb, var(--akzent) 25%, transparent); }
  .ke-knoepfe button:disabled { opacity: .5; cursor: default; }
  #ke-meldung:empty { display: none; }
  :root[data-thema="hell"] #ki-panel { background: var(--karte); backdrop-filter: none; box-shadow: -12px 0 32px rgb(0 0 0 / .08); }
  @media (prefers-color-scheme: light) { :root:not([data-thema="dunkel"]) #ki-panel { background: var(--karte); backdrop-filter: none; box-shadow: -12px 0 32px rgb(0 0 0 / .08); } }  #ki-knopf { font-family: var(--schrift); }
  #ki-panel { font-family: var(--schrift); }
  .ki-msg table { width: 100%; border-collapse: collapse; margin: 4px 0 6px; font-size: 12px; font-variant-numeric: tabular-nums; }
  .ki-msg th { text-align: left; color: var(--ton-3); font-weight: 500; } .ki-msg th, .ki-msg td { padding: 3px 6px; border-bottom: 1px solid var(--linie); }
  #ki-einst .ke-feld input[type=text] { width: 100%; box-sizing: border-box; font: inherit; font-size: 12.5px; color: var(--ton-1); background: rgb(255 255 255 / .04);
    border: 1px solid rgb(255 255 255 / .09); border-radius: 10px; padding: 8px 10px; }
  #ki-panel .ki-eingabe textarea, #ki-panel .ki-eingabe textarea:focus { border: 0; outline: none; box-shadow: none; background: transparent; color: var(--ton-1); }
  /* Hell: die Glasflächen aus iC Delta sind auf Weiß unsichtbar, hier mit dunklen Tönen */
  :root[data-thema="hell"] #ki-panel { --ki-glas: rgb(13 30 50 / .04); --ki-glasrand: rgb(13 30 50 / .1); }
  @media (prefers-color-scheme: light) { :root:not([data-thema="dunkel"]) #ki-panel { --ki-glas: rgb(13 30 50 / .04); --ki-glasrand: rgb(13 30 50 / .1); } }
  #ki-panel:is(:root[data-thema="hell"] *) .ki-msg.assistant, #ki-panel:is(:root[data-thema="hell"] *) .ke-gruppe, #ki-panel:is(:root[data-thema="hell"] *) .ki-chips button,
  #ki-panel:is(:root[data-thema="hell"] *) .ki-schritt, #ki-panel:is(:root[data-thema="hell"] *) .ki-eingabe, #ki-panel:is(:root[data-thema="hell"] *) .ke-knoepfe button,
  #ki-panel:is(:root[data-thema="hell"] *) #ki-kopf .ki-status { background: var(--ki-glas); border-color: var(--ki-glasrand); }
  @media (prefers-color-scheme: light) {
    :root:not([data-thema="dunkel"]) #ki-panel :is(.ki-msg.assistant, .ke-gruppe, .ki-chips button, .ki-schritt, .ki-eingabe, .ke-knoepfe button, .ki-status),
    :root:not([data-thema="dunkel"]) #ki-einst .ke-feld :is(select, input[type=text]) { background: var(--ki-glas); border-color: var(--ki-glasrand); }
    :root:not([data-thema="dunkel"]) .ke-schalter input { background: rgb(13 30 50 / .15); }
  }
  :root[data-thema="hell"] #ki-einst .ke-feld :is(select, input[type=text]) { background: var(--ki-glas); border-color: var(--ki-glasrand); }
  :root[data-thema="hell"] .ke-schalter input { background: rgb(13 30 50 / .15); }`;
  document.head.appendChild(css);

  // ---------------- Aufbau ----------------
  const knopf = document.createElement('button'); knopf.id = 'ki-knopf'; knopf.innerHTML = '<span class="ki-stern">✦</span>AI-Agent'; knopf.title = 'AI-Agent fragen (⌘K)';
  const panel = document.createElement('aside'); panel.id = 'ki-panel'; panel.hidden = true; panel.setAttribute('aria-label', 'AI-Agent');
  panel.innerHTML = `
    <div id="ki-kopf"><span class="ki-avatar" aria-hidden="true">✦</span>
      <div class="ki-titelblock"><span class="ki-titel">AI-Agent</span><small id="ki-modell"></small></div>
      <span class="ki-status" id="ki-status"><i></i><span>…</span></span>
      <div class="ki-aktionen"><button id="ki-neu" title="Neues Gespräch">⟳</button><button id="ki-zahnrad" title="Einstellungen">⚙</button><button id="ki-zu" title="Schließen (Esc)">×</button></div></div>
    <div id="ki-einst" hidden></div>
    <div id="ki-heute"></div>
    <div id="ki-lauf"></div>
    <div id="ki-fuss"><div class="ki-eingabe"><textarea id="ki-text" rows="2" placeholder="Frag den AI-Agent zu Depot, Allokation, Briefing, Steuer …"></textarea>
      <button id="ki-senden" title="Senden (Enter)" aria-label="Senden"><svg viewBox="0 0 24 24"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/></svg></button>
      <button id="ki-stopp" hidden title="Antwort abbrechen" aria-label="Stopp"><svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/></svg></button></div>
      <div id="ki-kosten"></div></div>`;
  document.body.append(knopf, panel);
  const lauf = $('#ki-lauf'), text = $('#ki-text');

  // ---------------- Kleines Markdown (wie iC Delta, plus Tabellen) ----------------
  function md(src) {
    const parts = String(src).split(/```/); let out = '';
    parts.forEach((p, i) => {
      if (i % 2) { out += `<pre><code>${esc(p.replace(/^\w*\n/, ''))}</code></pre>`; return; }
      let h = esc(p).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/^#{1,6}\s*(.+)$/gm, '<b>$1</b>');
      h = h.split(/\n{2,}/).map((para) => {
        const z = para.trim().split('\n');
        if (z.length >= 2 && z.every((l) => l.trim().startsWith('|'))) {
          const zellen = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
          const rumpf = z.slice(1).filter((l) => !/^\s*\|?\s*:?-{2,}/.test(l));
          return `<table><thead><tr>${zellen(z[0]).map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>${rumpf.map((r) => `<tr>${zellen(r).map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
        }
        if (/^(\s*[-*•] .*\n?)+$/.test(para)) return '<ul>' + para.trim().split('\n').map((l) => `<li>${l.replace(/^\s*[-*•] /, '')}</li>`).join('') + '</ul>';
        if (/^(\s*\d+[.)] .*\n?)+$/.test(para)) return '<ol>' + para.trim().split('\n').map((l) => `<li>${l.replace(/^\s*\d+[.)] /, '')}</li>`).join('') + '</ol>';
        return `<p>${para.replace(/\n/g, '<br>')}</p>`;
      }).join('');
      out += h;
    });
    return out;
  }
  function blase(rolle, html) { const d = document.createElement('div'); d.className = 'ki-msg ' + rolle; d.innerHTML = html; lauf.appendChild(d); lauf.scrollTop = lauf.scrollHeight; return d; }
  function schritt(name) {
    const d = document.createElement('div'); d.className = 'ki-schritt run'; d.dataset.name = name;
    d.innerHTML = `<i></i><b>${esc(WERKZEUG[name] || name)}</b><span>${esc(name)}</span>`; lauf.appendChild(d); lauf.scrollTop = lauf.scrollHeight; return d;
  }
  const schritteFertig = (art = 'done') => lauf.querySelectorAll('.ki-schritt.run').forEach((d) => { d.className = 'ki-schritt ' + art; });
  let cur = null, curText = '';
  function anhaengen(t) { schritteFertig(); if (!cur) { cur = blase('assistant', ''); curText = ''; } curText += t; cur.innerHTML = md(curText); lauf.scrollTop = lauf.scrollHeight; }
  function fertig() { cur = null; curText = ''; }

  // ---------------- Kontext: was Niko sieht ----------------
  const reiter = () => ($('#reiter button[aria-selected="true"]') || {}).dataset?.ziel || location.hash.slice(1) || 'depot';
  function sichtbarText() {
    const s = $('main > section:not([hidden])'); if (!s) return '';
    return s.innerText.replace(/\s+/g, ' ').trim().slice(0, 1500);
  }

  // ---------------- Anbieter und Einstellungen ----------------
  let liste = null;
  async function anbieterListe() { if (!liste) liste = (await (await fetch('/api/chat/anbieter')).json()).anbieter; return liste; }
  const einst = () => ({ anbieter: gemerkt('anbieter', 'claude'), modell: gemerkt('modell.' + gemerkt('anbieter', 'claude'), ''), betraege: gemerkt('betraege', 'nein') === 'ja' });
  function status(art, t) { const s = $('#ki-status'); s.className = 'ki-status' + (art ? ' ki-' + art : ''); s.querySelector('span').textContent = t; }
  async function kopfZeigen() {
    const l = await anbieterListe().catch(() => []), e = einst(), a = l.find((x) => x.id === e.anbieter) || l[0] || {};
    const m = (a.modelle || []).find((x) => x.id === e.modell);
    $('#ki-modell').textContent = [a.name, m ? m.name : (e.modell || 'Vorgabe'), e.betraege ? 'mit Beträgen' : ''].filter(Boolean).join(' · ');
    if (a.verfuegbar) status('live', 'bereit'); else status('off', 'nicht eingerichtet');
  }

  async function einstellungen() {
    const box = $('#ki-einst');
    if (!box.hidden) { box.hidden = true; return; }
    box.hidden = false; box.innerHTML = '<div class="ki-hinweis">lädt …</div>';
    const l = await anbieterListe(), e = einst();
    box.innerHTML = `
      <div class="ke-gruppe"><div class="ke-titel">Modell</div>
        <label class="ke-feld"><span>Anbieter</span><select id="ke-anbieter">${l.map((a) => `<option value="${a.id}" ${a.id === e.anbieter ? 'selected' : ''}>${esc(a.name)} · ${esc(a.hinweis)}</option>`).join('')}</select></label>
        <label class="ke-feld"><span>Modell im Chat</span><select id="ke-modell"></select></label>
        <div class="ki-hinweis" id="ke-modellhinweis"></div></div>
      <div class="ke-gruppe"><div class="ke-titel">Datenschutz</div>
        <label class="ke-schalter"><span><b>Beträge an das Modell</b><small>Euro-Beträge und Stückzahlen. Aus: nur Anteile, Renditen und Kurse.</small></span><input type="checkbox" id="ke-betraege" ${e.betraege ? 'checked' : ''}></label>
        <div class="ki-hinweis">Die Frage, der sichtbare Text der Seite und die Werkzeugantworten gehen an den gewählten Anbieter. Das Prognose-Logbuch beschreibt der Agent nur auf ausdrücklichen Wunsch.</div></div>
      <div class="ke-knoepfe"><button id="ke-speichern">← Zurück</button></div>
      <div class="ki-hinweis" id="ke-meldung"></div>`;
    const preis = (x) => (isFinite(x) ? (x < 1 ? x.toFixed(2) : x.toFixed(1)).replace('.', ',') : '?');
    function fuellen(behalten) {
      const a = l.find((x) => x.id === $('#ke-anbieter').value) || {}, sel = $('#ke-modell');
      const aktuell = behalten ? e.modell : gemerkt('modell.' + a.id, '');
      if (a.id === 'openrouter') {
        const gruppen = {};
        for (const m of a.modelle || []) (gruppen[m.anbieter] = gruppen[m.anbieter] || []).push(m);
        const vorne = ['anthropic', 'openai', 'google', 'x-ai', 'deepseek', 'mistralai', 'meta-llama', 'qwen'];
        const reihe = [...vorne.filter((g) => gruppen[g]), ...Object.keys(gruppen).filter((g) => !vorne.includes(g))];
        sel.innerHTML = reihe.map((g) => `<optgroup label="${esc(g)}">${gruppen[g].map((m) => `<option value="${esc(m.id)}">${esc(m.name)} · ${preis(m.ein)} / ${preis(m.aus)} $</option>`).join('')}</optgroup>`).join('');
      } else {
        sel.innerHTML = `<option value="">Vorgabe</option>` + (a.modelle || []).map((m) => `<option value="${esc(m.id)}">${esc(m.name)}${m.hinweis ? ' · ' + esc(m.hinweis) : ''}</option>`).join('');
      }
      const ids = [...sel.options].map((o) => o.value);
      if (aktuell && !ids.includes(aktuell)) sel.insertAdjacentHTML('afterbegin', `<option value="${esc(aktuell)}">${esc(aktuell)} (gespeichert)</option>`);
      sel.value = aktuell && [...sel.options].some((o) => o.value === aktuell) ? aktuell : (a.vorgabe || sel.options[0]?.value || '');
      sel.disabled = a.id === 'probe';
      $('#ke-modellhinweis').innerHTML = !a.verfuegbar ? `<b class="ke-fehlt">nicht eingerichtet</b> · ${esc(a.einrichten || a.hinweis)}`
        : a.id === 'openrouter' ? `${(a.modelle || []).length} Modelle mit Werkzeugen, Preis je 1 Mio. Tokens Eingabe / Ausgabe`
        : a.id === 'probe' ? 'Antwortet ohne Modell, nur zum Testen der Oberfläche' : `<b class="ke-da">bereit</b> · ${esc(a.einrichten || '')}`;
    }
    fuellen(true);
    const werte = () => JSON.stringify([$('#ke-anbieter').value, $('#ke-modell').value, $('#ke-betraege').checked]);
    let gespeichert = werte();
    const knopfStand = () => { const neu = werte() !== gespeichert, k = $('#ke-speichern'); k.textContent = neu ? 'Speichern' : '← Zurück'; k.classList.toggle('ke-haupt', neu); };
    box.oninput = knopfStand; box.onchange = knopfStand;
    $('#ke-anbieter').onchange = () => { fuellen(false); knopfStand(); };
    $('#ke-speichern').onclick = () => {
      if (werte() === gespeichert) { box.hidden = true; return; }
      merke('anbieter', $('#ke-anbieter').value); merke('modell.' + $('#ke-anbieter').value, $('#ke-modell').value); merke('betraege', $('#ke-betraege').checked ? 'ja' : 'nein');
      sitzung = null; gespeichert = werte(); knopfStand(); kopfZeigen();
      $('#ke-meldung').textContent = 'gespeichert, gilt ab der nächsten Frage';
    };
  }

  // ---------------- Fragen ----------------
  let busy = false, sitzung = null, abbruch = null, verlauf = [];
  function beschaeftigt(b) { busy = b; $('#ki-senden').hidden = b; $('#ki-stopp').hidden = !b; text.disabled = b; }
  async function senden(t) {
    t = (t ?? text.value).trim(); if (!t || busy) return;
    $('.ki-chips')?.remove(); $('#ki-einst').hidden = true;
    blase('user', md(t)); text.value = ''; text.style.height = 'auto'; beschaeftigt(true);
    const e = einst(); let antwort = '', fehler = null, ende = null;
    abbruch = new AbortController();
    try {
      const r = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: abbruch.signal,
        body: JSON.stringify({ frage: t, anbieter: e.anbieter, modell: e.modell, mit_betraegen: e.betraege, seite: reiter(), sichtbar: sichtbarText(),
          verlauf, sitzung: e.anbieter === 'claude' ? sitzung : null }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).fehler || `HTTP ${r.status}`);
      const leser = r.body.getReader(), dek = new TextDecoder(); let puffer = '';
      for (;;) {
        const { value, done } = await leser.read(); if (done) break;
        puffer += dek.decode(value, { stream: true }); let i;
        while ((i = puffer.indexOf('\n')) >= 0) {
          const zeile = puffer.slice(0, i); puffer = puffer.slice(i + 1); if (!zeile.trim()) continue;
          const m = JSON.parse(zeile);
          if (m.typ === 'text') { antwort += m.text; anhaengen(m.text); }
          else if (m.typ === 'werkzeug') { fertig(); schritt(m.name); }
          else if (m.typ === 'sitzung') sitzung = m.id;
          else if (m.typ === 'fehler') fehler = m.text;
          else if (m.typ === 'fertig') ende = m;
        }
      }
    } catch (x) { fehler = x.name === 'AbortError' ? 'Abgebrochen.' : x.message; }
    schritteFertig(fehler ? 'err' : 'done'); fertig(); beschaeftigt(false); abbruch = null;
    if (fehler) blase('error', esc(fehler));
    if (antwort) verlauf.push({ rolle: 'nutzer', text: t }, { rolle: 'assistent', text: antwort });
    if (ende) {
      const c = ende.kosten_usd != null ? `${Number(ende.kosten_usd).toFixed(3).replace('.', ',')} $` : '';
      $('#ki-kosten').textContent = [ende.modell, c, ende.dauer_s != null ? `${String(ende.dauer_s).replace('.', ',')} s` : ''].filter(Boolean).join(' · ');
    }
    text.focus();
  }
  $('#ki-senden').onclick = () => senden();
  $('#ki-stopp').onclick = () => abbruch && abbruch.abort();
  $('#ki-neu').onclick = () => { if (abbruch) abbruch.abort(); lauf.innerHTML = ''; verlauf = []; sitzung = null; $('#ki-kosten').textContent = ''; heute(); };
  $('#ki-zahnrad').onclick = einstellungen;
  text.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); senden(); } });
  text.addEventListener('input', () => { text.style.height = 'auto'; text.style.height = Math.min(140, text.scrollHeight) + 'px'; });

  // ---------------- Vorschläge ----------------
  function heute() {
    if (lauf.children.length || $('.ki-chips')) return;
    const c = document.createElement('div'); c.className = 'ki-chips';
    c.innerHTML = `<div class="ki-chips-titel">Vorschläge</div>` + (SCHNELL[reiter()] || SCHNELL.depot).map((s) => `<button type="button">${esc(s)}</button>`).join('');
    c.querySelectorAll('button').forEach((b) => { b.onclick = () => senden(b.textContent); });
    $('#ki-heute').after(c);
  }
  addEventListener('hashchange', () => { if (!lauf.children.length) { $('.ki-chips')?.remove(); heute(); } });

  // ---------------- Öffnen und Schließen ----------------
  function oeffnen(auf) {
    panel.hidden = !auf; document.body.classList.toggle('ki-offen', auf);
    if (auf) { kopfZeigen(); heute(); setTimeout(() => text.focus(), 30); }
    // Die Charts messen ihre Breite beim Zeichnen: nach dem Ein- oder Ausfahren neu zeichnen (bildzeichner aus app.js)
    setTimeout(() => { try { bildzeichner.forEach((zeichne, el) => { if (el.offsetParent !== null) zeichne(); }); } catch (e) { /* app.js fehlt */ } }, 280);
  }
  knopf.onclick = () => oeffnen(true);
  $('#ki-zu').onclick = () => oeffnen(false);
  addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); oeffnen(panel.hidden); }
    else if (e.key === 'Escape' && !panel.hidden) oeffnen(false);
  });
  kopfZeigen();
})();
