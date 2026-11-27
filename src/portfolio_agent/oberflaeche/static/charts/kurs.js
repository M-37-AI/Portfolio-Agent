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

/* Portfolio-Agent 2.0 (J-Timmer): kurs(el, kurs, {name})
   Eingabe: GET /api/finanzen/{isin} → .kurs {kurse[], waehrung, spanne_52w}, unverändert.
   Linie wöchentlich, Hoch, Tief und letzter Kurs am Punkt, 52-Wochen-Spanne als blasses Band über dem letzten Jahr. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const tag = s => s ? `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}` : "";
  const zahl = v => B.de(v, v >= 1000 ? 0 : 2);
  window.Bausteine.kurs = function render(el, k, opt = {}) {
    const W = B.breite(el, 300), breit = W > 700, H = breit ? 360 : 300;
    const { svg, id } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    if (!k || !k.kurse || k.kurse.length < 2) { B.text(svg, "bs-unter", 0, 30, "Keine Kursreihe."); return; }
    const p = k.kurse.map(r => ({ t: new Date(r.datum), v: Number(r.kurs), datum: r.datum }));
    const sp = k.spanne_52w, w = k.waehrung || "";
    const g = svg.append("g"), hinten = g.append("g"), daten = g.append("g"), vorn = g.append("g");
    const uE = B.unter(g, W, [`Linie = Schlusskurs je Woche in ${w}${sp ? ". Band = Spanne der letzten 52 Wochen" : ""}.`], 16);
    const fussT = `Quelle: Kurse des Brokers, wöchentlich · ${tag(p[0].datum)} bis ${tag(p[p.length - 1].datum)}${sp ? ` · 52 Wochen Stand ${tag(sp.stand)}` : ""}`;
    const fz = B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const M = { l: breit ? 56 : 46, r: breit ? 86 : 64, t: uE + 30, b: 30 + fz * 15 };
    const x = d3.scaleUtc().domain(d3.extent(p, d => d.t)).range([M.l, W - M.r]);
    const [lo, hi] = d3.extent(p, d => d.v);
    const y = d3.scaleLinear().domain([lo * .94, hi * 1.06]).nice(4).range([H - M.b, M.t]);
    y.ticks(4).forEach(v => { hinten.append("line").attr("x1", M.l).attr("x2", W - M.r).attr("y1", y(v)).attr("y2", y(v)).attr("stroke", B.css("--linie"));
      B.text(hinten, "bs-achse", M.l - 8, y(v) + 4, zahl(v), "end"); });
    x.ticks(d3.utcYear.every(1)).forEach(t => B.text(hinten, "bs-achse", x(t), H - M.b + 20, t.getUTCFullYear(), "middle"));
    if (sp) {
      const ende = p[p.length - 1].t, start = new Date(ende - 364 * 864e5);
      hinten.append("rect").attr("x", x(start)).attr("y", y(Number(sp.hoch))).attr("width", x(ende) - x(start)).attr("height", y(Number(sp.tief)) - y(Number(sp.hoch)))
        .attr("fill", B.css("--akzent")).attr("fill-opacity", .09);
      B.text(hinten, "bs-achse", x(start) + 6, y(Number(sp.tief)) + 16, "52 WOCHEN").style("letter-spacing", ".08em");
    }
    daten.append("path").datum(p).attr("d", d3.area().x(d => x(d.t)).y0(H - M.b).y1(d => y(d.v))).attr("fill", B.css("--akzent")).attr("fill-opacity", .07);
    daten.append("path").datum(p).attr("d", d3.line().x(d => x(d.t)).y(d => y(d.v))).attr("fill", "none").attr("stroke", B.css("--akzent")).attr("stroke-width", 2);
    const hoch = p.reduce((a, b) => b.v > a.v ? b : a), tief = p.reduce((a, b) => b.v < a.v ? b : a), letzt = p[p.length - 1];
    const marke = (d, dy, anker = "middle", dx = 0) => { daten.append("circle").attr("cx", x(d.t)).attr("cy", y(d.v)).attr("r", 3.5).attr("fill", B.css("--akzent"));
      B.text(vorn, "bs-wert bs-halo", x(d.t) + dx, y(d.v) + dy, zahl(d.v), anker); };
    if (hoch !== letzt) marke(hoch, -12);
    if (tief !== letzt) marke(tief, 22);
    marke(letzt, 5, "start", 8);
    const kreuz = vorn.append("g").style("display", "none").style("pointer-events", "none");
    const kl = kreuz.append("line").attr("y1", M.t).attr("y2", H - M.b).attr("stroke", B.css("--ton-2")).attr("stroke-dasharray", "3 3");
    const kp = kreuz.append("circle").attr("r", 4.5).attr("fill", B.css("--akzent")).attr("stroke", B.css("--ton-1"));
    const bis = d3.bisector(d => d.t).center;
    svg.append("rect").attr("x", M.l).attr("y", M.t).attr("width", W - M.l - M.r).attr("height", H - M.t - M.b).attr("fill", "transparent")
      .on("mousemove", ev => { const d = p[bis(p, x.invert(d3.pointer(ev)[0]))]; kreuz.style("display", null);
        kl.attr("x1", x(d.t)).attr("x2", x(d.t)); kp.attr("cx", x(d.t)).attr("cy", y(d.v)); B.tip(ev, `<b>${tag(d.datum)}</b><br>${zahl(d.v)} ${w}`); })
      .on("mouseleave", () => { kreuz.style("display", "none"); B.tipWeg(); });
    B.fuss(g, W, H, fussT);
    const api = { markiere() {} }; el.baustein = api; return api;
  };
})();
