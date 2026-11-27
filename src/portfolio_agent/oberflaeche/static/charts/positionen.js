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

/* Portfolio-Agent 2.0 (J-Timmer): positionen(el, positionen, {diskret})
   Eingabe: GET /api/positionen, unverändert. Vor der Durchschau: ein Balken je Papier, Länge = Anteil am Depot.
   Oben ein Band Einzelwerte ↔ Fonds (dieselbe Summe, anders geteilt). Ersetzt den 17-Farben-Ring aus Video 01. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const ART = { aktie: "Einzelwerte", fonds: "Fonds und ETFs", unbekannt: "ohne Zuordnung" };
  window.Bausteine.positionen = function render(el, d, opt = {}) {
    const W = B.breite(el, 300), breit = W > 760, mittel = !breit && W > 560, diskret = !!opt.diskret;
    const posten = (d.positionen || []).filter(p => p.gewicht != null).sort((a, b) => b.gewicht - a.gewicht);
    if (!posten.length) { const { svg } = B.buehne(el, W, 60, false); B.text(svg, "bs-unter", 0, 30, "Keine Positionen."); return; }
    const farbe = art => art === "fonds" ? B.css("--akzent-2") : art === "aktie" ? B.css("--akzent") : B.css("--ton-3");
    const zh = breit ? 26 : 24, bandY = opt.ohneText ? 2 : 70, listeY = bandY + 34 + (opt.ohneText ? 18 : 40);
    const fussT = `Quelle: Depot-Schnappschuss (Broker), Kurse des Stichtags · ${posten.length} Papiere${diskret ? "" : `, zusammen ${B.eur(d.gesamtwert_eur)}`} · Anteil am Wertpapierbestand ohne Verrechnungskonto`;
    const fz = opt.ohneText ? 0 : B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const H = listeY + posten.length * zh + 12 + fz * 15 + 6;
    const { svg } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    const g = svg.append("g");
    const mess = document.createElement("canvas").getContext("2d"); mess.font = "13px " + (B.css("--schrift") || "system-ui");
    if (!opt.ohneText) B.unter(g, W, ["Balken = Anteil des Papiers am Depot, vor der Durchschau. Blau = Einzelwert, Türkis = Fonds oder ETF."], 18);
    // Band Einzelwerte ↔ Fonds
    const arten = d3.rollups(posten, v => ({ anteil: d3.sum(v, p => p.gewicht), wert: d3.sum(v, p => p.wert_eur || 0), zahl: v.length }), p => ART[p.art] ? p.art : "unbekannt")
      .sort((a, b) => b[1].anteil - a[1].anteil);
    const summe = d3.sum(arten, a => a[1].anteil) || 1;
    let acc = 0;
    if (!opt.ohneText) B.text(g, "bs-zone", 0, bandY - 10, "EINZELWERTE UND FONDS");
    arten.forEach(([art, a]) => {
      const x0 = acc / summe * W, w = a.anteil / summe * W - 2; acc += a.anteil;
      g.append("rect").attr("x", x0).attr("y", bandY).attr("width", Math.max(0, w)).attr("height", 30).attr("rx", 3).attr("fill", farbe(art)).attr("opacity", .82)
        .on("mousemove", ev => B.tip(ev, `<b>${ART[art]}</b>: ${B.pr(a.anteil / summe)}<br>${a.zahl} Papiere${diskret ? "" : " · " + B.eur(a.wert)}`)).on("mouseleave", B.tipWeg);
      const t = `${ART[art]} ${B.de(a.anteil / summe * 100, 0)} % · ${a.zahl} Papiere`;
      const kurz = `${B.de(a.anteil / summe * 100, 0)} %`;
      const txt = mess.measureText(t).width < w - 14 ? t : mess.measureText(kurz).width < w - 10 ? kurz : "";
      if (txt) B.text(g, "bs-achse", x0 + 8, bandY + 20, txt).style("fill", B.css("--flaeche")).style("font-weight", 600).style("pointer-events", "none");
    });
    // Rangbalken
    const L = breit ? 220 : mittel ? 180 : 120, R = breit ? 170 : 64;
    const max = posten[0].gewicht;
    const x = d3.scaleLinear().domain([0, max]).range([0, W - L - R]);
    if (!opt.ohneText) B.text(g, "bs-zone", 0, listeY - 14, "ANTEIL JE PAPIER");
    const zeilen = [];
    posten.forEach((p, i) => {
      const y = listeY + i * zh, gz = g.append("g");
      const name = p.name.length > (breit ? 28 : mittel ? 24 : 14) ? p.name.slice(0, breit ? 27 : mittel ? 23 : 13) + "…" : p.name;
      B.text(gz, "bs-leg", 0, y + zh / 2 + 5, name);
      if (p.art === "fonds" && breit) B.text(gz, "bs-achse", L - 12, y + zh / 2 + 5, "Fonds", "end").style("fill", B.css("--akzent-2"));
      gz.append("rect").attr("x", L).attr("y", y + 4).attr("width", Math.max(1.5, x(p.gewicht))).attr("height", zh - 8).attr("rx", 2).attr("fill", farbe(p.art)).attr("opacity", .82);
      B.text(gz, i === 0 && !opt.ohneText ? "bs-wert" : "bs-leg", L + x(p.gewicht) + 8, y + zh / 2 + 5, B.pr(p.gewicht, p.gewicht < .001 ? 2 : 1)).style("fill", i === 0 ? null : B.css("--ton-1"));
      if (breit && !diskret) B.text(gz, "bs-achse", W, y + zh / 2 + 5, B.eur(p.wert_eur), "end");
      gz.append("rect").attr("x", 0).attr("y", y).attr("width", W).attr("height", zh).attr("fill", "transparent")
        .on("mousemove", ev => { markiere(i); B.tip(ev, `<b>${p.name}</b><br>${B.pr(p.gewicht, 2)} des Depots${diskret ? "" : " · " + B.eur(p.wert_eur)}<br>${ART[p.art] || "ohne Zuordnung"}`); })
        .on("mouseleave", () => { markiere(null); B.tipWeg(); });
      zeilen.push(gz);
    });
    // Anmerkung am größten Papier, im freien Raum rechts davon
    const gp = posten[0], frei = posten.length > 5 ? L + x(posten[3].gewicht) + 90 : 0;
    if (!opt.ohneText && breit && frei && frei < W - R - 260) B.anm(g, Math.max(frei, L + x(max) * .5), listeY + zh * 3.6 + 4, [`GRÖSSTES PAPIER: ${gp.name.toUpperCase()}`, `${B.pr(gp.gewicht)} des Depots in einem Titel`]);
    function markiere(i) { zeilen.forEach((z, j) => z.attr("opacity", i == null || i === j ? 1 : .35)); }
    if (!opt.ohneText) B.fuss(g, W, H, fussT);
    const api = { markiere(isin) { const i = posten.findIndex(p => p.isin === isin); markiere(i < 0 ? null : i); } }; el.baustein = api; return api;
  };
})();
