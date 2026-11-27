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

/* Portfolio-Agent 2.0 (J-Timmer): abschluss(el, reihen, {kennzahlen: ["umsatz", "nettoergebnis"]})
   Eingabe: GET /api/finanzen/{isin} → .reihen_jahr (oder .reihen_quartal, wenn D-Rams' Umschalter „12 Quartale“ steht), unverändert.
   Je Kennzahl ein Säulenfeld nebeneinander: Verlust rot, abgeleitete Werte blass, Werte an Höchst-, Tiefst- und letzter Säule. */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const einheit = werte => { const m = d3.max(werte, v => Math.abs(v)) || 0; return m >= 1e9 ? [1e9, "Mrd."] : m >= 1e6 ? [1e6, "Mio."] : m >= 1e3 ? [1e3, "Tsd."] : [1, ""]; };
  window.Bausteine.abschluss = function render(el, r, opt = {}) {
    const W = B.breite(el, 300), breit = W > 700;
    const namen = opt.kennzahlen || ["umsatz", "nettoergebnis"];
    const felder = (r && r.zeilen ? namen.map(n => r.zeilen.find(z => z.schluessel === n)).filter(Boolean) : []);
    const H = breit ? 300 : 260 * Math.max(1, felder.length);
    const { svg } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    if (!felder.length) { B.text(svg, "bs-unter", 0, 30, "Keine Abschlüsse vorhanden."); return; }
    const g = svg.append("g");
    const quartal = r && r.spalten && r.spalten.length && /^Q\d \d{4}$/.test(r.spalten[0].beschriftung);
    const je = quartal ? "je Quartal" : "je Geschäftsjahr";
    const formulare = [...new Set(r.spalten.map(s => s.formular).filter(Boolean))].join(", ");
    const fussT = `Quelle: Abschlüsse bei der SEC${formulare ? ` (${formulare})` : ""}, ${je} · blass = abgeleitet, nicht abgelesen`;
    const fz = B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const spalte = breit ? W / felder.length : W, zeileH = breit ? H : (H - fz * 15) / felder.length;
    felder.forEach((z, fi) => {
      const ox = breit ? fi * spalte : 0, oy = breit ? 0 : fi * zeileH, bw = (breit ? spalte - 30 : W);
      const paare = r.spalten.map((s, i) => ({ s, w: z.werte[i] })).filter(p => p.w && p.w.wert != null);
      if (!paare.length) return;
      const [teiler, e] = einheit(paare.map(p => Number(p.w.wert)));
      const werte = paare.map(p => Number(p.w.wert) / teiler);
      const wae = (z.waehrung || "").replace("/shares", "");
      const gg = g.append("g").attr("transform", `translate(${ox},${oy})`);
      B.text(gg, "bs-gruppe", 0, 18, z.name); B.text(gg, "bs-gruppe-z", 0, 36, `${je} in ${e} ${wae}`);
      const M = { t: 66, b: (breit ? 34 + fz * 15 : 30) + (quartal ? 14 : 0) };
      const x = d3.scaleBand().domain(paare.map((p, i) => i)).range([0, bw]).paddingInner(.3);
      const lo = Math.min(0, d3.min(werte)), hi = Math.max(0, d3.max(werte));
      const y = d3.scaleLinear().domain([lo * 1.4, hi * 1.15 || 1]).range([zeileH - M.b, M.t]);
      const iMax = werte.indexOf(d3.max(werte)), iMin = werte.indexOf(d3.min(werte)), iL = werte.length - 1;
      werte.forEach((v, i) => {
        const p = paare[i];
        gg.append("rect").attr("x", x(i)).attr("width", x.bandwidth()).attr("y", Math.min(y(v), y(0))).attr("height", Math.max(1, Math.abs(y(v) - y(0)))).attr("rx", 2)
          .attr("fill", v < 0 ? B.css("--kritisch") : B.css("--akzent")).attr("opacity", p.w.abgeleitet ? .38 : .82)
          .on("mousemove", ev => B.tip(ev, `<b>${z.name} ${p.s.beschriftung}</b><br>${B.de(v, Math.abs(v) >= 100 ? 0 : 1)} ${e} ${wae}${p.s.formular ? " · " + p.s.formular : ""}`)).on("mouseleave", B.tipWeg);
        const xm = x(i) + x.bandwidth() / 2, ya = zeileH - M.b + 18;
        if (quartal) { const [q, jahr] = p.s.beschriftung.split(" ");
          B.text(gg, "bs-achse", xm, ya, q, "middle");
          if (i === 0 || q === "Q1") B.text(gg, "bs-achse", xm, ya + 15, jahr, "middle").style("fill", B.css("--ton-2")); }
        else if (i % (x.bandwidth() < 22 ? 2 : 1) === 0 || i === iL) B.text(gg, "bs-achse", xm, ya, "’" + p.s.beschriftung.slice(-2), "middle");
        if ([iMax, iMin, iL].includes(i)) {
          const unten = v < 0;
          B.text(gg, "bs-wert bs-halo", x(i) + x.bandwidth() / 2, unten ? y(v) + 18 : y(v) - 7, (v < 0 ? "−" : "") + B.de(Math.abs(v), Math.abs(v) >= 100 ? 0 : Math.abs(v) < .1 ? 2 : 1), "middle")
            .style("fill", v < 0 ? B.css("--kritisch-text") : null);
        }
      });
      gg.append("line").attr("x1", 0).attr("x2", bw).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", B.css("--ton-3")).attr("stroke-dasharray", lo < 0 ? "4 4" : null);
    });
    B.fuss(g, W, H, fussT);
    const api = { markiere() {} }; el.baustein = api; return api;
  };
})();
