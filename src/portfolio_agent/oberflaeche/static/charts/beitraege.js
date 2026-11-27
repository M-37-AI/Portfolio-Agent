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

/* Portfolio-Agent 2.0 (J-Timmer): beitraege(el, beitraege, {diskret})
   Eingabe: GET /api/kennzahlen → .beitraege, unverändert. Auswahl wie in Video 01: fünf größte Treiber, drei größte Bremsen, Rest, Summe.
   Balken = Beitrag zur Gesamtrendite in Prozentpunkten (grün +, rot −), rechts die eigene Rendite der Position. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const pp = v => (v > 0 ? "+" : v < 0 ? "−" : "") + B.de(Math.abs(v) * 100, 1);
  const proz = v => (v > 0 ? "+" : v < 0 ? "−" : "") + B.de(Math.abs(v) * 100, Math.abs(v) >= 1 ? 0 : 1) + " %";
  window.Bausteine.beitraege = function render(el, b, opt = {}) {
    const W = B.breite(el, 300), breit = W > 760;
    if (!b || !b.posten || !b.posten.length) { const { svg } = B.buehne(el, W, 60, false); B.text(svg, "bs-unter", 0, 30, "Zu keiner Position ist ein Einstand erfasst."); return; }
    const treiber = b.posten.filter(x => x.beitrag > 0).slice(0, 5);
    const bremsen = b.posten.filter(x => x.beitrag < 0).slice(-3).reverse();
    const rest = b.posten.length - treiber.length - bremsen.length;
    const restWert = b.rendite_gesamt - [...treiber, ...bremsen].reduce((s, x) => s + x.beitrag, 0);
    const zeilen = [];
    if (treiber.length) { zeilen.push({ gruppe: "GETRAGEN VON" }); treiber.forEach(x => zeilen.push(x)); }
    if (bremsen.length) { zeilen.push({ gruppe: "GEBREMST VON" }); bremsen.forEach(x => zeilen.push(x)); }
    if (rest > 0) zeilen.push({ rest: true, name: `${rest} weitere Positionen dazwischen`, beitrag: restWert });
    zeilen.push({ summe: true, name: "Gesamtrendite", beitrag: b.rendite_gesamt });
    const zh = 30, gh = 30, kopf = opt.ohneText ? 26 : 58;
    const fussT = (b.probe_geht_auf ? "Probe: Die Beiträge addieren sich zur Gesamtrendite." : "Achtung: Die Beiträge addieren sich nicht zur Gesamtrendite.")
      + ` Beitrag in Prozentpunkten auf den Einstand von ${B.pr(b.abgedeckt, 0).replace(" ", "\u00a0")} des Depots · eigene Rechnung · keine Anlageberatung`;
    const fz = opt.ohneText ? 0 : B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const H = kopf + zeilen.reduce((s, z) => s + (z.gruppe ? gh : zh), 0) + 14 + fz * 15 + 8;
    const { svg } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    const L = breit ? 230 : W > 560 ? 170 : 130, R = breit ? 190 : 150, mitte = L + (W - L - R) / 2, halb = (W - L - R) / 2 - 8;
    const max = Math.max(d3.max(b.posten, x => Math.abs(x.beitrag)), Math.abs(b.rendite_gesamt)) || 1e-9;
    const g = svg.append("g");
    // Aussage: wer trägt wie viel von der Gesamtrendite
    const gr = b.posten[0];
    if (!opt.ohneText) B.anm(g, 0, 20, [`${gr.name.toUpperCase()} TRÄGT ${pp(gr.beitrag)} VON ${pp(b.rendite_gesamt)} PROZENTPUNKTEN`]);
    B.text(g, "bs-zone", W - R + 10, kopf - 12, "BEITRAG");
    B.text(g, "bs-zone", W, kopf - 12, breit ? "EIGENE RENDITE" : "RENDITE", "end");
    let y = kopf;
    const nullTop = kopf - 4;
    zeilen.forEach(z => {
      if (z.gruppe) { B.text(g, "bs-zone", 0, y + 20, z.gruppe); y += gh; return; }
      const v = z.beitrag, w = Math.abs(v) / max * halb, farbe = z.summe ? B.css("--akzent") : z.rest ? B.css("--ton-3") : v >= 0 ? B.css("--gut") : B.css("--kritisch");
      if (z.summe) g.append("line").attr("x1", 0).attr("x2", W).attr("y1", y + 2).attr("y2", y + 2).attr("stroke", B.css("--linie-stark"));
      const name = B.text(g, z.summe ? "bs-gruppe" : "bs-leg", 0, y + 20, z.name.length > (breit ? 36 : W > 560 ? 22 : 16) ? z.name.slice(0, breit ? 35 : W > 560 ? 21 : 15) + "…" : z.name);
      if (z.rest) name.style("fill", B.css("--ton-3"));
      const r = g.append("rect").attr("x", v >= 0 ? mitte : mitte - w).attr("y", y + 8).attr("width", Math.max(1.5, w)).attr("height", zh - 14).attr("rx", 2)
        .attr("fill", farbe).attr("opacity", z.rest ? .5 : .85);
      if (!z.summe && !z.rest) r.on("mousemove", ev => B.tip(ev, `<b>${z.name}</b><br>Beitrag: ${pp(v)} Prozentpunkte<br>eigene Rendite: ${proz(z.rendite)}${opt.diskret || z.gewinn_eur == null ? "" : `<br>Gewinn: ${B.eur(z.gewinn_eur)}`}`)).on("mouseleave", B.tipWeg);
      B.text(g, "bs-wert", W - R + 10, y + 21, pp(v)).style("fill", z.rest ? B.css("--ton-3") : z.summe ? B.css("--ton-1") : v >= 0 ? B.css("--gut-text") : B.css("--kritisch-text"));
      if (z.rendite != null) B.text(g, "bs-leg", W, y + 21, proz(z.rendite), "end");
      y += zh;
    });
    g.insert("line", ":first-child").attr("x1", mitte).attr("x2", mitte).attr("y1", nullTop).attr("y2", y).attr("stroke", B.css("--ton-3")).attr("stroke-dasharray", "3 3");
    if (!opt.ohneText) B.fuss(g, W, H, fussT);
    const api = { markiere() {} }; el.baustein = api; return api;
  };
})();
