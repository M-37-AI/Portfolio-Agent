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

/* Portfolio-Agent 2.0 (J-Timmer): simulation(el, ergebnis, {diskret})
   Eingabe: Antwort von POST /api/simulation, unverändert (rechnet nichts fest, speichert nichts).
   Hantel-Chart auf der Risikoprofil-Skala 0–100: Ring = heute, Punkt = nach dem Kauf, Pfeil dazwischen.
   Grün = Punkte sinken (ruhiger), Rot = Punkte steigen. Kennzahlen- und Regeltabellen bleiben HTML (D-Rams). */
(() => {
  const B = window.BS;
  window.Bausteine = window.Bausteine || {};
  const ZONEN = [[0, 25, "NIEDRIG", "--gut"], [25, 50, "MITTEL", "--akzent"], [50, 75, "ERHÖHT", "--warn"], [75, 100, "HOCH", "--kritisch"]];
  const LAGE = { uebernommen: "übernommen, nicht neu gerechnet", teilweise: "teils übernommen" };
  window.Bausteine.simulation = function render(el, s, opt = {}) {
    const W = B.breite(el, 300), breit = W > 860, diskret = !!opt.diskret;
    if (!s || s.fehler) { const { svg } = B.buehne(el, W, 60, false); B.text(svg, "bs-unter", 0, 30, (s && s.fehler) || "Noch nichts gerechnet."); return; }
    const vor = s.profil_vorher, nach = s.profil_nachher, pos = s.position || {};
    const zeilen = [{ name: "Note", vorher: vor.punkte, nachher: nach.punkte, note: true },
      ...vor.felder.map((f, i) => ({ name: f.name, vorher: f.punkte, nachher: nach.felder[i] && nach.felder[i].punkte, lage: LAGE[(s.feldlage || {})[f.schluessel]] }))];
    const fussT = "Rechnet nichts fest, gespeichert wird nichts · gerechnet mit frischem Geld auf den heutigen Bestand · Profil ist eine Konvention · keine Anlageberatung";
    const fz = B.umbruch(fussT, Math.floor(W / 6.4)).length;
    const kopf = 84, zh = 46;
    const H = kopf + zeilen.length * zh + 30 + fz * 15 + 6;
    const { svg, id } = B.buehne(el, W, H, false);
    el.style.minHeight = "0";
    const g = svg.append("g"), hinten = g.append("g"), vorn = g.append("g");
    const L = breit ? 270 : 110, R = breit ? 170 : 70;
    const x = d3.scaleLinear().domain([0, 100]).range([L, W - R - 10]);
    const dn = nach.punkte - vor.punkte;
    B.anm(g, 0, 20, [`NACH DEM KAUF: NOTE ${vor.punkte} → ${nach.punkte}${nach.stufe && nach.stufe !== vor.stufe ? ` (${vor.stufe} → ${nach.stufe})` : ` (bleibt ${nach.stufe})`}`]);
    B.unter(g, W, [`${pos.name || "Kauf"}${diskret ? "" : ` für ${B.eur(pos.betrag_eur)}`}${pos.im_depot ? ", liegt schon im Depot (stockt auf)" : ""} · Gewicht danach ${B.pr(s.gewicht_danach)} · Ring = heute, Punkt = nach dem Kauf.`], 44);
    const y0 = kopf, y1 = kopf + zeilen.length * zh;
    ZONEN.forEach(([a, b, wort, tok]) => {
      hinten.append("rect").attr("x", x(a)).attr("y", y0).attr("width", x(b) - x(a) - 1).attr("height", y1 - y0).attr("fill", B.css(tok)).attr("fill-opacity", .06);
      B.text(hinten, "bs-zone", (x(a) + x(b)) / 2, y1 + 22, wort, "middle");
    });
    zeilen.forEach((z, i) => {
      const y = y0 + i * zh + zh / 2;
      if (i) g.append("line").attr("x1", 0).attr("x2", W).attr("y1", y - zh / 2).attr("y2", y - zh / 2).attr("stroke", B.css("--linie"));
      B.text(g, z.note ? "bs-gruppe" : "bs-leg", 0, z.lage && breit ? y - 2 : y + 5, z.name).style("fill", B.css("--ton-1"));
      if (z.lage && breit) B.text(g, "bs-achse", 0, y + 15, z.lage);
      hinten.append("line").attr("x1", x(0)).attr("x2", x(100)).attr("y1", y).attr("y2", y).attr("stroke", B.css("--linie-stark"));
      if (z.vorher == null || z.nachher == null) { B.text(vorn, "bs-achse", x(50), y + 4, "nicht messbar", "middle"); return; }
      const d = z.nachher - z.vorher, gleich = Math.abs(d) < .5;
      const f = gleich ? B.css("--ton-3") : d < 0 ? B.css("--gut") : B.css("--kritisch");
      if (!gleich) vorn.append("line").attr("x1", x(z.vorher) + (d > 0 ? 7 : -7)).attr("x2", x(z.nachher) + (d > 0 ? -8 : 8)).attr("y1", y).attr("y2", y)
        .attr("stroke", f).attr("stroke-width", z.note ? 3 : 2).attr("marker-end", null);
      vorn.append("circle").attr("cx", x(z.vorher)).attr("cy", y).attr("r", z.note ? 7 : 6).attr("fill", B.css("--flaeche")).attr("stroke", B.css("--ton-2")).attr("stroke-width", 1.6);
      vorn.append("circle").attr("cx", x(z.nachher)).attr("cy", y).attr("r", z.note ? 8 : 6.5).attr("fill", f).attr("stroke", B.css("--flaeche")).attr("stroke-width", 1.5)
        .on("mousemove", ev => B.tip(ev, `<b>${z.name}</b><br>heute ${B.de(z.vorher, 0)} → danach ${B.de(z.nachher, 0)} Punkte`)).on("mouseleave", B.tipWeg);
      B.text(g, "bs-wert", W - R + 16, y + 5, `${B.de(z.vorher, 0)} → ${B.de(z.nachher, 0)}`).style("fill", gleich ? B.css("--ton-2") : d < 0 ? B.css("--gut-text") : B.css("--kritisch-text"));
    });
    B.fuss(g, W, H, fussT);
    const api = { markiere() {} }; el.baustein = api; return api;
  };
})();
