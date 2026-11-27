/* Gemeinsame Hilfen für J-Timmers Bausteine (Portfolio-Agent 2.0: nur Tokens, damit Hell funktioniert). */
window.BS = window.BS || (() => {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const de = (v, s = 1) => v.toFixed(s).replace(".", ",");
  const pr = (v, s = 1) => v == null || isNaN(v) ? "–" : de(v * 100, s) + " %";
  const tsd = v => d3.format(",.0f")(v).replace(/,/g, ".");
  const eur = v => v == null ? "–" : tsd(v) + " €";
  const mrd = v => tsd(v) + " Mrd. €";
  const video = new URLSearchParams(location.search).get("video") === "1";
  if (!document.getElementById("bs-stil")) {
    const st = document.createElement("style"); st.id = "bs-stil";
    st.textContent = `
.bs-buehne{position:relative;width:100%}
.bs-buehne>canvas,.bs-buehne>svg{position:absolute;inset:0;width:100%;height:100%;display:block;overflow:hidden}
.bs-buehne svg text{font-family:var(--schrift);font-variant-numeric:tabular-nums}
.bs-buehne svg .bs-unter{font-size:calc(13px / var(--bs-k,1));fill:var(--ton-3)} .bs-buehne svg .bs-achse{font-size:calc(12.5px / var(--bs-k,1));fill:var(--ton-3)} .bs-buehne svg .bs-fuss{font-size:calc(11.5px / var(--bs-k,1));fill:var(--ton-3)}
.bs-buehne svg .bs-zone{font-size:calc(11px / var(--bs-k,1));fill:var(--ton-3);letter-spacing:.08em;font-weight:600}
.bs-buehne svg .bs-gruppe{font-size:calc(15px / var(--bs-k,1));font-weight:600;fill:var(--ton-1)} .bs-buehne svg .bs-gruppe-z{font-size:calc(12.5px / var(--bs-k,1));fill:var(--ton-3)}
.bs-buehne svg .bs-anm{font-size:calc(14px / var(--bs-k,1));fill:var(--ton-1)} .bs-buehne svg .bs-anm .sw{font-weight:700;letter-spacing:.02em}
.bs-buehne svg .bs-wert{font-size:calc(15px / var(--bs-k,1));font-weight:600;fill:var(--ton-1)} .bs-buehne svg .bs-leg{font-size:calc(13px / var(--bs-k,1));fill:var(--ton-2)}
.bs-buehne svg .bs-halo{paint-order:stroke;stroke:var(--flaeche);stroke-width:calc(4px / var(--bs-k,1));stroke-linejoin:round}
.bs-knoepfe{position:absolute;top:6px;right:6px;display:flex;gap:6px;z-index:2;flex-wrap:wrap;justify-content:flex-end}
.bs-knoepfe button{font:500 12.5px var(--schrift);color:var(--ton-2);background:var(--glas);border:1px solid var(--glas-rand);border-radius:9px;padding:5px 11px;cursor:pointer}
.bs-knoepfe button.an{color:var(--ton-1);border-color:var(--akzent);background:var(--ok-weich)}
.bs-knoepfe button.spielen{color:var(--akzent-2)}
.bs-tip{position:fixed;pointer-events:none;z-index:60;background:var(--karte-tief);border:var(--rand);border-radius:var(--radius-m);padding:8px 11px;font-size:13px;color:var(--ton-2);box-shadow:var(--schatten);display:none;max-width:320px}
.bs-tip b{color:var(--ton-1)}`;
    document.head.append(st);
  }
  let tipEl;
  const tip = (ev, html) => { if (!tipEl) { tipEl = document.createElement("div"); tipEl.className = "bs-tip"; document.body.append(tipEl); }
    tipEl.innerHTML = html; tipEl.style.display = "block"; tipEl.style.left = Math.min(innerWidth - 330, ev.clientX + 14) + "px"; const th = tipEl.offsetHeight; tipEl.style.top = (ev.clientY + 14 + th > innerHeight - 8 ? Math.max(8, ev.clientY - 14 - th) : ev.clientY + 14) + "px"; };
  const tipWeg = () => { if (tipEl) tipEl.style.display = "none"; };
  function buehne(el, lw, lh, mitCanvas) {
    el.innerHTML = ""; el.style.position = "relative";
    const box = document.createElement("div"); box.className = "bs-buehne"; box.style.aspectRatio = `${lw} / ${lh}`; el.append(box);
    box.style.setProperty("--bs-k", Math.max(.4, (el.clientWidth || lw) / lw).toFixed(3));
    let ctx = null, canvas = null;
    if (mitCanvas) { canvas = document.createElement("canvas"); const dpr = Math.min(2, devicePixelRatio || 1);
      canvas.width = lw * dpr; canvas.height = lh * dpr; box.append(canvas); ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr); }
    const id = "bs" + Math.random().toString(36).slice(2, 9);
    const svg = d3.select(box).append("svg").attr("viewBox", `0 0 ${lw} ${lh}`).attr("id", id);
    svg.append("defs").append("marker").attr("id", "sp" + id).attr("viewBox", "0 0 10 10").attr("refX", 9).attr("refY", 5)
      .attr("markerWidth", 7).attr("markerHeight", 7).attr("orient", "auto").append("path").attr("d", "M0,0 L10,5 L0,10 z").attr("fill", css("--ton-2"));
    return { box, svg, ctx, canvas, id };
  }
  function knoepfe(el, liste, cb) {
    const d = document.createElement("div"); d.className = "bs-knoepfe";
    d.innerHTML = liste.map(([w, t, an, spielen]) => `<button data-w="${w}" class="${an ? "an" : ""}${spielen ? " spielen" : ""}">${t}</button>`).join("");
    el.append(d);
    const markiere = w => d.querySelectorAll("button").forEach(b => { if (!b.classList.contains("spielen")) b.classList.toggle("an", b.dataset.w === w); });
    d.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; if (!b.classList.contains("spielen")) markiere(b.dataset.w); cb(b.dataset.w); });
    return markiere;
  }
  function anm(g, x, y, zeilen, anker = "start", sw = true) {
    const t = g.append("text").attr("class", "bs-anm bs-halo").attr("x", x).attr("y", y).attr("text-anchor", anker);
    zeilen.forEach((z, i) => t.append("tspan").attr("x", x).attr("dy", i ? "1.3em" : 0).attr("class", i === 0 && sw ? "sw" : null).text(z));
    return t;
  }
  function pfeil(g, id, x1, y1, x2, y2) {
    g.append("line").attr("x1", x1).attr("y1", y1).attr("x2", x2).attr("y2", y2).attr("stroke", css("--ton-2")).attr("stroke-width", 1).attr("marker-end", `url(#sp${id})`);
  }
  function text(g, cls, x, y, t, anker = "start") { return g.append("text").attr("class", cls).attr("x", x).attr("y", y).attr("text-anchor", anker).text(t); }
  // Zeilenumbruch nach geschätzter Zeichenbreite (px je Zeichen bei der Schriftgröße der Klasse)
  function umbruch(t, max) { const w = t.split(" "), z = [""]; w.forEach(x => { const k = z[z.length - 1]; if ((k + " " + x).trim().length > max && k) z.push(x); else z[z.length - 1] = (k + " " + x).trim(); }); return z; }
  function unter(g, W, zeilen, y0 = 22, rand = 0) { let y = y0; zeilen.forEach(t => umbruch(t, Math.floor((W - rand) / 6.5)).forEach(z => { text(g, "bs-unter", 0, y, z); y += 18; })); return y - 18; }
  function fuss(g, W, H, t) { const z = umbruch(t, Math.floor(W / 6.4)); z.forEach((s, i) => text(g, "bs-fuss", 0, H - 6 - (z.length - 1 - i) * 15, s)); return z.length; }
  const breite = (el, min = 320, max = 2400) => Math.round(Math.min(max, Math.max(min, el.clientWidth || 700)));
  return { breite, css, de, pr, tsd, eur, mrd, video, tip, tipWeg, buehne, knoepfe, anm, pfeil, text, umbruch, unter, fuss, breite };
})();

/* Portfolio-Agent 2.0 (J-Timmer): anteilsband(el, durchschau, {modus: "groesse" | "land", diskret})
   Eingabe: GET /api/durchschau?achse=groessenklasse bzw. ?achse=land, unverändert.
   Ein gestapeltes Band (Klumpen-Stil aus Dividenden-KI), darunter die Legende mit allen Gruppen.
   groesse: feste Reihenfolge Mega → Micro Cap, Blaustufen. land: nach Gewicht, kleine Länder als „n weitere“. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const FOLGE = ["Mega Cap", "Large Cap", "Mid Cap", "Small Cap", "Micro Cap"];
  const ohneSpanne = n => n.replace(/^(.+?)\s*\(.*\)$/, "$1");
  window.Bausteine.anteilsband = function render(el, d, opt = {}) {
    const W = B.breite(el, 280), modus = opt.modus || "land", diskret = !!opt.diskret;
    if (!d || !d.vorhanden || !d.gruppen.length) { const { svg } = B.buehne(el, W, 60, false); B.text(svg, "bs-unter", 0, 30, (d && d.hinweis) || "Keine Durchschau vorhanden."); return; }
    const grau = n => /nicht klassifiziert|ohne angabe|unbekannt/i.test(n);
    let gruppen;
    if (modus === "groesse") {
      const rang = g => { const i = FOLGE.findIndex(n => g.schluessel.startsWith(n)); return i < 0 ? FOLGE.length : i; };
      gruppen = [...d.gruppen].sort((a, b) => rang(a) - rang(b)).map(g => ({ name: ohneSpanne(g.schluessel), voll: g.schluessel, anteil: g.gewicht, firmen: g.firmenzahl, wert: g.wert_eur, stufe: rang(g) }));
    } else {
      const s = [...d.gruppen].sort((a, b) => b.gewicht - a.gewicht);
      const zeigen = s.slice(0, 5), rest = s.slice(5);
      gruppen = zeigen.map(g => ({ name: g.schluessel, voll: g.schluessel, anteil: g.gewicht, firmen: g.firmenzahl, wert: g.wert_eur }));
      if (rest.length) gruppen.push({ name: `${rest.length} weitere Länder`, voll: rest.map(g => `${g.schluessel} ${B.pr(g.gewicht)}`).join("<br>"), anteil: d3.sum(rest, g => g.gewicht), firmen: d3.sum(rest, g => g.firmenzahl), rest: true });
    }
    const n = gruppen.length;
    const nurBand = !!opt.ohneText;
    // Farbe: groesse = Blaustufen (kräftig → blass), land = größtes Land kräftig, die übrigen gedämpft
    const farbe = (g, i) => grau(g.voll) ? B.css("--ton-3") : modus === "groesse"
      ? d3.interpolateRgb(B.css("--akzent"), B.css("--karte-tief"))([0, .3, .5, .66, .8][Math.min(g.stufe, 4)])
      : g.rest ? B.css("--linie-stark") : i === 0 ? B.css("--akzent") : d3.interpolateRgb(B.css("--akzent-2"), B.css("--linie-stark"))(i / (n + 1));
    const unterT = modus === "groesse" ? "Band = Anteil am Depot nach Börsenwert der Firma, Fonds in ihre Firmen aufgelöst. Die Grenzen sind eine Konvention und stehen im Tooltip."
      : "Band = Anteil am Depot nach Sitzland der Firma (nicht Börsenplatz, nicht Währung), Fonds in ihre Firmen aufgelöst.";
    const spalten = W > 900 ? 3 : W > 560 ? 2 : 1, legZ = Math.ceil(n / spalten);
    const fussT = `Quelle: Durchschau der Fonds (Bestandslisten der Anbieter) und Stammdaten · aufgelöst ${B.pr(d.aufloesungsquote)} des Depots`;
    const fz = B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const uZ = B.umbruch(unterT, Math.floor(W / 6.5)).length;
    const anmY = uZ * 18 + 22, bandY = nurBand ? 0 : anmY + 18, legY = bandY + 34 + 30;
    const H = nurBand ? 34 : legY + legZ * 24 + 8 + fz * 15 + 6;
    const { svg } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    const g = svg.append("g");
    if (!nurBand) B.unter(g, W, [unterT], 16);
    const gr = modus === "land" ? gruppen[0] : gruppen.reduce((a, b) => b.anteil > a.anteil ? b : a);
    if (!nurBand) B.anm(g, 0, anmY, [modus === "land" ? `${B.de(gr.anteil * 100, 0)} % IN EINEM LAND: ${gr.name.toUpperCase()} (${gr.firmen} Firmen)` : `GRÖSSTE STUFE: ${gr.name.toUpperCase()} MIT ${B.de(gr.anteil * 100, 0)} %`]);
    const mess = document.createElement("canvas").getContext("2d"); mess.font = "600 13px " + (B.css("--schrift") || "system-ui");
    const summe = d3.sum(gruppen, x => x.anteil) || 1;
    let acc = 0;
    gruppen.forEach((x, i) => {
      const x0 = acc / summe * W, w = Math.max(0, x.anteil / summe * W - 2); acc += x.anteil;
      const f = farbe(x, i);
      g.append("rect").attr("x", x0).attr("y", bandY).attr("width", w).attr("height", 34).attr("rx", 3).attr("fill", f)
        .on("mousemove", ev => B.tip(ev, `<b>${x.rest ? x.name : x.voll}</b>: ${B.pr(x.anteil)}<br>${x.firmen} Firmen${diskret || x.wert == null ? "" : " · " + B.eur(x.wert)}${x.rest ? "<br>" + x.voll : ""}`)).on("mouseleave", B.tipWeg);
      const t = `${x.name} ${B.de(x.anteil * 100, 0)} %`, k = `${B.de(x.anteil * 100, 0)} %`;
      const txt = mess.measureText(t).width < w - 14 ? t : mess.measureText(k).width < w - 10 ? k : "";
      const hell = d3.hsl(d3.color(f)).l > .55;
      if (txt) B.text(g, "bs-achse", x0 + 8, bandY + 22, txt).style("fill", hell ? B.css("--flaeche") : B.css("--ton-1")).style("font-weight", 600).style("pointer-events", "none");
    });
    // Legende: jede Gruppe mit Anteil und Firmenzahl, auch die zu schmalen
    const sw = W / spalten;
    if (!nurBand) gruppen.forEach((x, i) => {
      const sx = Math.floor(i / legZ) * sw, sy = legY + (i % legZ) * 24;
      g.append("rect").attr("x", sx).attr("y", sy - 10).attr("width", 11).attr("height", 11).attr("rx", 2).attr("fill", farbe(x, i));
      B.text(g, "bs-leg", sx + 18, sy, x.name);
      B.text(g, "bs-wert", sx + Math.min(sw - 18, 300), sy, B.pr(x.anteil), "end").style("font-size", null);
    });
    if (!nurBand) B.fuss(g, W, H, fussT);
    const api = { markiere() {} }; el.baustein = api; return api;
  };
})();
