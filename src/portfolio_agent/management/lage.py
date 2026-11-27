"""Die Managementlage zusammenstellen - Zahlen holen, Rechnungen aufrufen.

Eine Fassung fuer Dashboard, Werkzeug und Kommentar. Was hier steht, ist
gerechnet und benennt seine Abdeckung: welche Positionen eine Kursreihe
haben, welche ein Beta, welche einen Abschluss.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from itertools import combinations
from typing import Any

from ..darstellung import eur, quote
from ..datenbank import abfrage
from ..speicher import depotpositionen, firmennamen
from .rechnung import (
    depotvolatilitaet, gewichteter_schnitt, groesster_rueckgang, kassenreichweite,
    korrelation, szenario, themenverteilung, volatilitaet, wochenrenditen,
)

SCHOCKS = (-0.3, -0.5)
UEBER_FONDS = "über Fonds (ohne Thema)"
OHNE_THEMA = "ohne Thema"


def _kursreihen(isins: list[str]) -> dict[str, list[tuple[date, Decimal]]]:
    reihen: dict[str, list] = {}
    for z in abfrage(
        "select isin, datum, coalesce(bereinigt, schluss) as kurs from kurshistorie "
        "where isin = any(%(isins)s) order by isin, datum", {"isins": isins}):
        reihen.setdefault(z["isin"], []).append((z["datum"], Decimal(z["kurs"])))
    return reihen


def _betas(isins: list[str]) -> dict[str, float | None]:
    zeilen = abfrage(
        "select distinct on (isin) isin, beta from kennzahl where isin = any(%(isins)s) "
        "order by isin, stand desc", {"isins": isins})
    return {z["isin"]: (float(z["beta"]) if z["beta"] is not None else None) for z in zeilen}


def _abschluss_je_firma(firmen_ids: list[str]) -> dict[str, dict]:
    """Letztes Geschaeftsjahr: Nettoergebnis, operativer Cashflow; juengste Kasse."""
    zeilen = abfrage(
        """
        select c.firmen_id, a.kennzahl, a.periode_art, a.periode_ende, a.wert, a.einheit
        from firma_cik c
        join abschlusswert a on a.cik = c.cik
        where c.firmen_id = any(%(ids)s)
          and ((a.kennzahl in ('nettoergebnis', 'operativer_cashflow') and a.periode_art = 'jahr')
               or (a.kennzahl = 'kasse' and a.periode_art = 'stichtag'))
        order by c.firmen_id, a.kennzahl, a.periode_ende
        """, {"ids": firmen_ids})
    lage: dict[str, dict] = {}
    for z in zeilen:  # aufsteigend nach Datum: der letzte Wert je Kennzahl bleibt stehen
        eintrag = lage.setdefault(z["firmen_id"], {})
        eintrag[z["kennzahl"]] = {"wert": Decimal(z["wert"]), "ende": z["periode_ende"],
                                  "einheit": z["einheit"]}
    return lage


def _themen() -> dict[str, str]:
    return {z["firmen_id"]: z["thema"] for z in abfrage("select firmen_id, thema from thema")}


def managementlage(schnappschuss_id: int, ergebnis) -> dict[str, Any]:
    """Alles, was der Block Portfoliomanagement zeigt, und die Zahlen fuer das Regelwerk."""
    positionen = depotpositionen(schnappschuss_id)
    gesamt = sum((p.wert_eur for p in positionen), Decimal(0))
    if not gesamt:
        return {"vorhanden": False}
    gewichte = {p.isin: float(p.wert_eur / gesamt) for p in positionen}
    namen = firmennamen()
    name_je_isin = {p.isin: namen.get(p.firmen_id or "", p.rohtext_name) for p in positionen}
    direkt = [p for p in positionen if p.art != "fonds"]

    # Kurse: Volatilitaet, Rueckgang, Korrelation.
    reihen = _kursreihen(list(gewichte))
    renditen = {isin: wochenrenditen(r) for isin, r in reihen.items()}
    depot = depotvolatilitaet(gewichte, renditen)
    paare = []
    for a, b in combinations([i for i in gewichte if i in renditen], 2):
        r = korrelation(renditen[a], renditen[b])
        if r is not None:
            paare.append({"a": name_je_isin[a], "b": name_je_isin[b], "r": round(r, 2),
                          "wochen": len(set(renditen[a]) & set(renditen[b]))})
    paare.sort(key=lambda p: -p["r"])
    mittel = sum(p["r"] for p in paare) / len(paare) if paare else None

    # Beta, Abschluesse.
    betas = _betas([p.isin for p in direkt])
    beta, beta_abdeckung = gewichteter_schnitt({p.isin: gewichte[p.isin] for p in direkt}, betas)
    abschluss = _abschluss_je_firma([p.firmen_id for p in direkt if p.firmen_id])
    verlust = 0.0
    mit_abschluss = 0.0
    firmen = []
    for p in sorted(direkt, key=lambda p: -p.wert_eur):
        a = abschluss.get(p.firmen_id or "", {})
        netto = a.get("nettoergebnis")
        ocf = a.get("operativer_cashflow")
        kasse = a.get("kasse")
        reichweite = kassenreichweite(kasse["wert"] if kasse else None, ocf["wert"] if ocf else None)
        if netto is not None:
            mit_abschluss += gewichte[p.isin]
            if netto["wert"] < 0:
                verlust += gewichte[p.isin]
        vola = volatilitaet(renditen.get(p.isin, {}))
        firmen.append({
            "isin": p.isin, "firmen_id": p.firmen_id, "name": name_je_isin[p.isin],
            "gewicht": gewichte[p.isin], "wert_eur": eur(p.wert_eur),
            "beta": betas.get(p.isin),
            "volatilitaet": vola, "wochen": len(renditen.get(p.isin, {})),
            "rueckgang": groesster_rueckgang(reihen[p.isin]) if p.isin in reihen else None,
            "nettoergebnis": {"wert": str(netto["wert"]), "einheit": netto["einheit"],
                              "jahr": netto["ende"].year} if netto else None,
            "operativer_cashflow": {"wert": str(ocf["wert"]), "einheit": ocf["einheit"],
                                    "jahr": ocf["ende"].year} if ocf else None,
            "kasse": {"wert": str(kasse["wert"]), "einheit": kasse["einheit"],
                      "stichtag": kasse["ende"].isoformat()} if kasse else None,
            "kassenreichweite_monate": reichweite,
            "szenarien": {str(s): szenario(gewichte[p.isin], s) for s in SCHOCKS},
        })

    # Themen ueber die Durchschau: effektive Gewichte je Firma.
    themen = _themen()
    direkt_ids = {p.firmen_id for p in direkt if p.firmen_id}
    zuordnung = {}
    firmengewichte = {}
    for k in ergebnis.klumpen:
        firmengewichte[k.schluessel] = float(k.wert_eur / gesamt)
        zuordnung[k.schluessel] = themen.get(k.schluessel) or (
            OHNE_THEMA if k.schluessel in direkt_ids else UEBER_FONDS)
    verteilung = themenverteilung(firmengewichte, zuordnung, namen, ohne=OHNE_THEMA)
    echte = [t for t in verteilung if t.name not in (OHNE_THEMA, UEBER_FONDS)]
    reichweiten_knapp = [(f["name"], f["kassenreichweite_monate"]) for f in firmen
                         if f["kassenreichweite_monate"] is not None]

    return {
        "vorhanden": True,
        "volatilitaet": {
            "depot": depot.volatilitaet, "gewichteter_schnitt": depot.gewichteter_schnitt,
            "diversifikationsquote": depot.diversifikationsquote,
            "abdeckung": depot.abdeckung, "wochen": depot.wochen,
            "fehlend": [name_je_isin[i] for i in depot.fehlend],
        },
        "beta": {"wert": beta, "abdeckung": beta_abdeckung,
                 "anteil_direkt": float(sum(gewichte[p.isin] for p in direkt))},
        "verlustschreiber": {"gewicht": verlust, "abdeckung": mit_abschluss},
        "themen": [{"name": t.name, "gewicht": t.gewicht, "firmen": t.firmen,
                    "anzahl": len(t.firmen)} for t in verteilung],
        "groesstes_thema": {"name": echte[0].name, "gewicht": echte[0].gewicht} if echte else None,
        "themen_gepflegt": bool(themen),
        "firmen": firmen,
        "korrelationen": {"mittel": mittel, "hoechste": paare[:6], "niedrigste": paare[-3:][::-1],
                          "paare": len(paare)},
        "szenarien": [{"name": f["name"], "gewicht": f["gewicht"],
                       "wirkung": {s: {"anteil": w, "eur": eur(Decimal(str(w)) * gesamt)}
                                   for s, w in f["szenarien"].items()}}
                      for f in firmen[:3]],
        "gesamt_eur": eur(gesamt),
        "reichweiten": reichweiten_knapp,
    }
