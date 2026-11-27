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

/* Portfolio-Agent 2.0 (J-Timmer): wertentwicklung(el, zeitachse, {diskret})
   Eingabe: Antwort von GET /api/zeitachse, unverändert. Rechnet nichts nach.
   Oben: zeitgewichteter Index (Start = 100, log) mit Hoch, Tief, aktuellem Wert und größtem Rückgang als Schattierung.
   Unten: Depotwert in € (Fläche) mit Einzahlungen als feinen Säulen (eigene, kleine Skala). Fadenkreuz über beide Panels. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const tag = s => s ? `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}` : "";
  const proz = v => (v > 0 ? "+" : v < 0 ? "−" : "") + B.de(Math.abs(v) * 100, Math.abs(v) >= 1 ? 0 : 1) + " %";
  window.Bausteine.wertentwicklung = function render(el, d, opt = {}) {
    const W = B.breite(el), breit = W > 1000, H = breit ? 540 : 470, diskret = !!opt.diskret;
    const { svg, id } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    if (!d || !d.vorhanden) { B.text(svg, "bs-unter", 0, 40, (d && d.hinweis) || "Kein Verlauf vorhanden."); return; }
    const alle = d.punkte.map(p => ({ ...p, t: new Date(p.datum) }));
    const mess = alle.filter(p => p.vollstaendig);
    const hint = svg.append("g"), hinten = svg.append("g"), daten = svg.append("g"), vorn = svg.append("g");
    const uEnde = opt.ohneText ? 0 : B.unter(hint, W, [
      "Linie = Wertentwicklung zeitgewichtet (Start = 100, logarithmisch): misst die Auswahl, unabhängig von Ein- und Auszahlungen.",
      ((opt.datenfehler || []).length ? "Schraffur = bekannter Datenfehler." : "Schattierung = größter Rückgang.") + (diskret ? "" : " Unteres Feld = Depotwert in €, Säulen = Einzahlungen der Woche.")]);
    const fz = opt.ohneText ? 0 : B.umbruch(fussText(d) + ((opt.datenfehler || []).length ? " · Schraffur = Kursfehler, dort nicht belastbar" : ""), Math.floor(W / 6.4)).length;
    const lineal = document.createElement("canvas").getContext("2d"); lineal.font = "600 15px " + (B.css("--schrift") || "system-ui");
    const endText = diskret ? "+999 %" : B.eur(alle[alle.length - 1].wert);
    const M = { l: breit ? 64 : 52, r: opt.ohneText ? 16 : Math.max(breit ? 92 : 70, Math.ceil(lineal.measureText(endText).width) + 22), t: uEnde + 26, b: 34 + fz * 15 };
    const luecke = diskret ? 0 : 34, hUnten = diskret ? 0 : Math.round((H - M.t - M.b) * 0.3), hOben = H - M.t - M.b - hUnten - luecke;
    const o0 = M.t, o1 = M.t + hOben, u0 = o1 + luecke, u1 = u0 + hUnten;
    const x = d3.scaleUtc().domain(d3.extent(alle, p => p.t)).range([M.l, W - M.r]);
    // Index: log, Beschriftung nur in Verdopplungsschritten
    const [iMin, iMax] = d3.extent(mess, p => p.index);
    const yI = d3.scaleLog().domain([Math.min(100, iMin) * 0.9, iMax * 1.12]).range([o1, o0 + 6]);
    const stufen = [25, 50, 100, 200, 400, 800, 1600, 3200].filter(v => v >= yI.domain()[0] && v <= yI.domain()[1]);
    stufen.forEach(v => {
      hinten.append("line").attr("x1", M.l).attr("x2", W - M.r).attr("y1", yI(v)).attr("y2", yI(v)).attr("stroke", B.css("--linie")).attr("stroke-dasharray", v === 100 ? "4 4" : null);
      B.text(hinten, "bs-achse", M.l - 10, yI(v) + 4, String(v), "end");
    });
    // Jahre an der x-Achse (unter dem unteren Panel)
    x.ticks(d3.utcYear.every(1)).forEach(t => {
      hinten.append("line").attr("x1", x(t)).attr("x2", x(t)).attr("y1", o0).attr("y2", u1).attr("stroke", B.css("--linie"));
      B.text(hinten, "bs-achse", x(t) + 4, u1 + 20, t.getUTCFullYear());
    });
    // Größter Rückgang: blasse Schattierung, ganz hinten
    // Optional: bekannte Datenfehler (opt.datenfehler = [{von, bis, text}]) grau schraffiert markieren.
    // Fällt der größte Rückgang hinein, wird er nicht als Aussage gezeigt.
    const fehler = (opt.datenfehler || []).map(f => ({ ...f, a: new Date(f.von), b: new Date(f.bis) }));
    fehler.forEach(f => {
      const pid = "fm" + id;
      if (!svg.select("#" + pid).size()) svg.select("defs").append("pattern").attr("id", pid).attr("width", 6).attr("height", 6).attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(45)")
        .append("line").attr("x1", 0).attr("y1", 0).attr("x2", 0).attr("y2", 6).attr("stroke", B.css("--ton-3")).attr("stroke-opacity", .35).attr("stroke-width", 2);
      hinten.append("rect").attr("x", x(f.a)).attr("y", o0).attr("width", Math.max(2, x(f.b) - x(f.a))).attr("height", u1 - o0).attr("fill", `url(#${pid})`);
      if (opt.ohneText) return;
      B.anm(vorn, x(f.a) - 14, o0 + 30, ["DATENFEHLER, NICHT LESEN", f.text || `${tag(f.von)} bis ${tag(f.bis)}`], "end");
      B.pfeil(vorn, id, x(f.a) - 8, o0 + 25, x(f.a) - 1, o0 + 25);
    });
    const r0 = d.groesster_rueckgang;
    const r = r0 && fehler.some(f => new Date(r0.von) <= f.b && new Date(r0.bis) >= f.a) ? null : r0;
    let band = null;
    if (r && !opt.ohneText) {   // ohneText: kein Band, die Zahl steht im Kartenkopf
      const a = x(new Date(r.von)), b = x(new Date(r.bis));
      band = { a, b };
      hinten.append("rect").attr("x", a).attr("y", o0).attr("width", Math.max(2, b - a)).attr("height", u1 - o0).attr("fill", B.css("--kritisch")).attr("fill-opacity", .13);
    }
    // Indexlinie
    daten.append("path").datum(mess).attr("d", d3.line().x(p => x(p.t)).y(p => yI(p.index))).attr("fill", "none").attr("stroke", B.css("--akzent")).attr("stroke-width", 2.4).attr("stroke-linejoin", "round");
    // Werte an Hoch, Tief (nach dem Hoch) und aktuellem Rand
    // Werte nur außerhalb bekannter Datenfehler beschriften
    const imFehler = p => (opt.datenfehler || []).some(f => p.t >= new Date(f.von) && p.t <= new Date(f.bis));
    const sauber = mess.filter(p => !imFehler(p));
    const hoch = sauber.reduce((a, b) => b.index > a.index ? b : a);
    const nachHoch = sauber.filter(p => p.t >= hoch.t);
    const tief = nachHoch.reduce((a, b) => b.index < a.index ? b : a);
    const letzt = mess[mess.length - 1];
    const marke = (p, dy, anker, text2) => {
      daten.append("circle").attr("cx", x(p.t)).attr("cy", yI(p.index)).attr("r", 4).attr("fill", B.css("--akzent")).attr("stroke", B.css("--flaeche")).attr("stroke-width", 1.5);
      B.text(vorn, "bs-wert bs-halo", x(p.t) + (anker === "end" ? -8 : anker === "start" ? 8 : 0), yI(p.index) + dy, proz(p.index / 100 - 1), anker);
      if (text2) B.text(vorn, "bs-achse bs-halo", x(p.t) + (anker === "end" ? -8 : anker === "start" ? 8 : 0), yI(p.index) + dy + 17, text2, anker);
    };
    // Hoch-Etikett weicht nach links aus, wenn es unter einer Fehler-Anmerkung (ca. 380 px links der Schraffur, obere 60 px) läge
    const unterAnm = (opt.datenfehler || []).some(f => { const fx = x(new Date(f.von)); return x(hoch.t) > fx - 400 && x(hoch.t) < fx && yI(hoch.index) - 14 < o0 + 62; });
    if (opt.ohneText) { /* keine Wertmarken: die Zahlen stehen im Kartenkopf */ }
    else if (unterAnm) marke(hoch, 5, "end"); else marke(hoch, -14, "middle");
    if (!opt.ohneText && tief !== letzt && tief !== hoch) marke(tief, 24, "middle");
    // Liegt ein Datenfehler vor dem Ende, ist der aufgelaufene Wert verzerrt: dann nur Punkt und „heute“, keine Zahl
    const nachFehler = (opt.datenfehler || []).some(f => letzt.t > new Date(f.bis));
    if (opt.ohneText) daten.append("circle").attr("cx", x(letzt.t)).attr("cy", yI(letzt.index)).attr("r", 3.5).attr("fill", B.css("--akzent"));
    else if (nachFehler) { daten.append("circle").attr("cx", x(letzt.t)).attr("cy", yI(letzt.index)).attr("r", 4).attr("fill", B.css("--akzent")).attr("stroke", B.css("--flaeche")).attr("stroke-width", 1.5);
      B.text(vorn, "bs-achse bs-halo", x(letzt.t) + 8, yI(letzt.index) + 5, "heute"); }
    else marke(letzt, 5, "start", "heute");
    // Anmerkung zum Rückgang im freien Raum oben rechts neben der Schattierung, mit Pfeil
    if (r && band && !opt.ohneText) {
      const ax = band.a - 34, ay = o0 + 30;
      B.anm(vorn, ax, ay, [`GRÖSSTER RÜCKGANG ${proz(r.quote)}`, `${tag(r.von)} bis ${tag(r.bis)}, Spitze bis Tal`], "end");
      B.pfeil(vorn, id, ax + 6, ay - 5, band.a - 3, ay - 5);
    }
    // Unteres Panel: Depotwert (im Diskretmodus ausgeblendet, wie in Video 01)
    let kW_skala = null;
    if (!diskret) {
    const yW2 = d3.scaleLinear().domain([0, d3.max(alle, p => p.wert) * 1.08]).nice(3).range([u1, u0]);
    yW2.ticks(3).forEach(v => { if (!v) return;
      hinten.append("line").attr("x1", M.l).attr("x2", W - M.r).attr("y1", yW2(v)).attr("y2", yW2(v)).attr("stroke", B.css("--linie"));
      if (!diskret) B.text(hinten, "bs-achse", M.l - 10, yW2(v) + 4, B.tsd(v / 1000) + "k", "end"); });
    hinten.append("line").attr("x1", M.l).attr("x2", W - M.r).attr("y1", u1).attr("y2", u1).attr("stroke", B.css("--ton-3")).attr("stroke-opacity", .5);
    daten.append("path").datum(alle).attr("d", d3.area().x(p => x(p.t)).y0(u1).y1(p => yW2(p.wert))).attr("fill", B.css("--akzent-2")).attr("fill-opacity", .12);
    daten.append("path").datum(alle).attr("d", d3.line().x(p => x(p.t)).y(p => yW2(p.wert))).attr("fill", "none").attr("stroke", B.css("--akzent-2")).attr("stroke-width", 1.6);
    // Einzahlungen: feine Säulen von der Grundlinie, eigene Skala (höchstens ein Drittel des Panels)
    const fl = alle.filter(p => p.fluss > 0), fMax = d3.max(fl, p => p.fluss) || 1;
    fl.forEach(p => daten.append("rect").attr("x", x(p.t) - 1).attr("width", 2).attr("y", u1 - p.fluss / fMax * hUnten * .33).attr("height", p.fluss / fMax * hUnten * .33).attr("fill", B.css("--ton-2")).attr("opacity", .55));
    B.text(vorn, "bs-leg", M.l + 6, u0 + 2, diskret ? "Depotwert" : "Depotwert in €");
    if (!opt.ohneText) B.text(vorn, "bs-wert bs-halo", x(alle[alle.length - 1].t) + 8, yW2(alle[alle.length - 1].wert) + 5, B.eur(alle[alle.length - 1].wert));
    kW_skala = yW2;
    }
    B.text(vorn, "bs-leg", M.l + 6, o0 + 2, "Zeitgewichtet, Start = 100");
    if (!opt.ohneText) B.fuss(hint, W, H, fussText(d) + (fehler.length ? " · Schraffur = Kursfehler, dort nicht belastbar" : ""));
    // Fadenkreuz über beide Panels
    const kreuz = vorn.append("g").style("display", "none").style("pointer-events", "none");
    const kl = kreuz.append("line").attr("y1", o0).attr("y2", u1).attr("stroke", B.css("--ton-2")).attr("stroke-width", 1).attr("stroke-dasharray", "3 3");
    const kI = kreuz.append("circle").attr("r", 4.5).attr("fill", B.css("--akzent")).attr("stroke", B.css("--ton-1"));
    const kW = kreuz.append("circle").attr("r", 4).attr("fill", B.css("--akzent-2")).attr("stroke", B.css("--ton-1"));
    const bis = d3.bisector(p => p.t).center;
    svg.append("rect").attr("x", M.l).attr("y", o0).attr("width", W - M.l - M.r).attr("height", u1 - o0).attr("fill", "transparent")
      .on("mousemove", ev => {
        const [mx] = d3.pointer(ev), t = x.invert(mx), p = alle[bis(alle, t)];
        kreuz.style("display", null); kl.attr("x1", x(p.t)).attr("x2", x(p.t));
        if (kW_skala) kW.attr("cx", x(p.t)).attr("cy", kW_skala(p.wert)); else kW.style("display", "none");
        if (p.vollstaendig) kI.style("display", null).attr("cx", x(p.t)).attr("cy", yI(p.index)); else kI.style("display", "none");
        B.tip(ev, `<b>${tag(p.datum)}</b><br>Zeitgewichtet: ${p.vollstaendig ? proz(p.index / 100 - 1) : "nicht gemessen"}${diskret ? "" : `<br>Depotwert: ${B.eur(p.wert)}`}${p.fluss && !diskret ? `<br>Einzahlung: ${B.eur(p.fluss)}` : ""}`);
      })
      .on("mouseleave", () => { kreuz.style("display", "none"); B.tipWeg(); });
    const api = { markiere() {} }; el.baustein = api; return api;
  };
  function fussText(d) {
    return `Quelle: Depot-Schnappschüsse und Kurse (Broker), wöchentlich, eigene Rechnung · gemessen ab ${tag(d.gemessen_ab)} bis ${tag(d.bis)}`
      + (d.warnungen && d.warnungen.length ? " · Lücken in einzelnen Kursreihen, deshalb erst ab diesem Tag gemessen" : "") + " · Analyse, keine Anlageberatung";
  }
})();
