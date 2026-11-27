"""Aus Abschlusswerten Reihen machen: Quartale nebeneinander, Jahre nebeneinander.

Und rechnen, was sich rechnen laesst - mit Kennzeichnung:

* **Das vierte Quartal** berichtet niemand einzeln; berichtet wird das Jahr.
  Q4 = Jahr minus die drei Quartale davor. Das gilt fuer Geldbetraege, die
  sich addieren. Nicht fuer den Gewinn je Aktie und nicht fuer gewichtete
  Aktienzahlen - die addieren sich nicht, und ein abgeleitetes Q4 waere dort
  falsch, nicht bloss ungenau.
* **Das zweite und dritte Quartal** fehlen dort, wo seit Jahresbeginn
  berichtet wird - beim Cashflow ist das die Regel. Q2 = sechs Monate minus
  Q1, Q3 = neun Monate minus sechs Monate. Dieselbe Rechnung, dieselbe
  Kennzeichnung.
* **Quoten** (Nettomarge, Eigenkapitalquote) und **Wachstum** gegenueber dem
  gleichen Zeitraum ein Jahr zuvor sind Division und Differenz. Sie stehen
  als gerechnet dabei.

Kein Netz, keine Datenbank. Rein: Werte, wie sie in der Tabelle liegen.
Raus: die Reihen, wie die Seite sie zeigt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .konzepte import JE_SCHLUESSEL, KENNZAHLEN

#: So viele Spalten zeigt die Seite je Ansicht.
QUARTALE = 12
JAHRE = 10


@dataclass(frozen=True)
class Wert:
    wert: Decimal
    abgeleitet: bool = False
    konzept: str | None = None
    formular: str | None = None


# Beschriftet wird nach dem Kalender, nach dem Monat, in dem ein Zeitraum
# endet - nicht nach dem "frame" der SEC und nicht nach der Zaehlung der
# Firma. Keysights Geschaeftsjahr endet im Oktober; die SEC ordnet sein
# Quartal bis Januar dem Kalenderquartal Q4 zu, und das abgeleitete Quartal
# bis Oktober hiesse nach dem Jahresrahmen ebenfalls Q4: zwei Spalten, ein
# Name. Nach Endmonat benannt ist jede Spalte eindeutig, und die genauen
# Daten stehen an der Spalte.
def _quartalsbeschriftung(ende: date) -> str:
    return f"Q{(ende.month - 1) // 3 + 1} {ende.year}"


def _jahresbeschriftung(ende: date) -> str:
    return str(ende.year)


def _nach_schluessel(werte: list[dict]) -> dict[str, dict[str, dict[date, dict]]]:
    """kennzahl -> periode_art -> periode_ende -> Zeile."""
    baum: dict[str, dict[str, dict[date, dict]]] = {}
    for w in werte:
        baum.setdefault(w["kennzahl"], {}).setdefault(w["periode_art"], {})[w["periode_ende"]] = w
    return baum


def _abgeleitet(vorlage: dict, start: date, ende: date, wert, rahmen: str) -> dict:
    return {
        "kennzahl": vorlage["kennzahl"], "periode_art": "quartal",
        "periode_start": start, "periode_ende": ende, "wert": wert, "rahmen": rahmen,
        "einheit": vorlage.get("einheit"), "konzept": vorlage.get("konzept"),
        "formular": vorlage.get("formular"), "abgeleitet": True,
    }


def _leite_zwischenquartale_ab(baum: dict) -> None:
    """Q2 und Q3 aus den Zeitraeumen seit Jahresbeginn, wo das Quartal fehlt.

    Sechs Monate minus das erste Quartal ist das zweite; neun Monate minus
    sechs ist das dritte. Nur wenn beide Seiten berichtet sind - gerechnet
    wird mit Zahlen, nicht mit Luecken.
    """
    for kennzahl in KENNZAHLEN:
        if kennzahl.art != "dauer" or kennzahl.einheit != "geld":
            continue
        kumuliert = baum.get(kennzahl.schluessel, {}).get("kumuliert", {})
        quartale = baum.setdefault(kennzahl.schluessel, {}).setdefault("quartal", {})
        for ende in sorted(kumuliert):
            if ende in quartale:
                continue
            zeitraum = kumuliert[ende]
            start = zeitraum.get("periode_start")
            if not start:
                continue
            # Was vor diesem Zeitraum liegt und am selben Jahresanfang beginnt:
            # entweder ein kuerzerer kumulierter Zeitraum oder das erste Quartal.
            davor = [z for z in list(kumuliert.values()) + list(quartale.values())
                     if z.get("periode_start") == start and z["periode_ende"] < ende]
            if not davor:
                continue
            letztes = max(davor, key=lambda z: z["periode_ende"])
            quartalsstart = letztes["periode_ende"] + timedelta(days=1)
            tage = (ende - quartalsstart).days
            if not 80 <= tage <= 100:
                continue
            quartale[ende] = _abgeleitet(
                zeitraum, quartalsstart, ende, zeitraum["wert"] - letztes["wert"], None)


def _leite_viertes_quartal_ab(baum: dict) -> None:
    """Ergaenzt fehlende vierte Quartale aus Jahr minus drei Quartalen."""
    for kennzahl in KENNZAHLEN:
        if kennzahl.art != "dauer" or kennzahl.einheit != "geld":
            continue
        jahre = baum.get(kennzahl.schluessel, {}).get("jahr", {})
        quartale = baum.setdefault(kennzahl.schluessel, {}).setdefault("quartal", {})
        for ende, jahr in jahre.items():
            start = jahr.get("periode_start")
            if not start or ende in quartale:
                continue
            drinnen = [q for e, q in quartale.items()
                       if q.get("periode_start") and start <= q["periode_start"] and e < ende]
            # Liegt ein Neunmonatswert vor, ist Jahr minus neun Monate die
            # kuerzere Rechnung - eine Subtraktion statt dreier.
            neun = [z for z in baum[kennzahl.schluessel].get("kumuliert", {}).values()
                    if z.get("periode_start") == start and 260 <= (z["periode_ende"] - start).days <= 285]
            if neun:
                basis, summe = neun[0], neun[0]["wert"]
            elif len(drinnen) == 3:
                basis, summe = max(drinnen, key=lambda q: q["periode_ende"]), \
                    sum(q["wert"] for q in drinnen)
            else:
                continue
            quartale[ende] = _abgeleitet(
                jahr, basis["periode_ende"] + timedelta(days=1), ende, jahr["wert"] - summe,
                None)


def _spalten(baum: dict, art: str, anzahl: int) -> list[dict]:
    """Die juengsten Zeitraeume, in denen irgendeine Flussgroesse berichtet ist."""
    enden: dict[date, dict] = {}
    for kennzahl in KENNZAHLEN:
        if kennzahl.art != "dauer":
            continue
        for ende, zeile in baum.get(kennzahl.schluessel, {}).get(art, {}).items():
            alt = enden.get(ende)
            if alt is None or (alt.get("abgeleitet") and not zeile.get("abgeleitet")):
                enden[ende] = zeile
    juengste = sorted(enden)[-anzahl:]
    return [{
        "ende": e.isoformat(),
        "start": enden[e]["periode_start"].isoformat() if enden[e].get("periode_start") else None,
        "beschriftung": (_quartalsbeschriftung if art == "quartal" else _jahresbeschriftung)(e),
        "formular": enden[e].get("formular"),
        "abgeleitet": bool(enden[e].get("abgeleitet")),
    } for e in juengste]


def _wert_fuer(baum: dict, schluessel: str, art: str, ende: date) -> Wert | None:
    kennzahl = JE_SCHLUESSEL[schluessel]
    # Bestandsgroessen haben keinen Zeitraum, nur einen Stichtag - der ist das
    # Ende des Quartals oder Jahres, nach dem gefragt wird.
    quelle = "stichtag" if kennzahl.art == "stichtag" else art
    zeile = baum.get(schluessel, {}).get(quelle, {}).get(ende)
    if zeile is None:
        return None
    return Wert(Decimal(str(zeile["wert"])), bool(zeile.get("abgeleitet")),
                zeile.get("konzept"), zeile.get("formular"))


def _vorjahr(baum: dict, schluessel: str, art: str, ende: date) -> Wert | None:
    """Der Wert desselben Zeitraums ein Jahr frueher, so er berichtet ist."""
    for kandidat in baum.get(schluessel, {}).get(art, {}):
        if 350 <= (ende - kandidat).days <= 380:
            return _wert_fuer(baum, schluessel, art, kandidat)
    return None


#: Ein Nenner, der kleiner ist als ein Hundertstel des Zaehlers, traegt keine
#: Quote: Arqit hat 0,3 Mio Umsatz und 54,6 Mio Verlust, und "-18.628 %" sagt
#: nichts ueber die Firma, nur ueber den Nenner. Ab 100:1 wird nicht gerechnet.
NENNERGRENZE = Decimal(100)


def _tragfaehig(zaehler: Decimal, nenner: Decimal) -> bool:
    return nenner != 0 and abs(nenner) * NENNERGRENZE >= abs(zaehler)


def _quote(zaehler: Wert | None, nenner: Wert | None) -> Wert | None:
    if zaehler is None or nenner is None or not _tragfaehig(zaehler.wert, nenner.wert):
        return None
    return Wert(zaehler.wert / nenner.wert, zaehler.abgeleitet or nenner.abgeleitet)


def _wachstum(jetzt: Wert | None, vorher: Wert | None) -> Wert | None:
    if jetzt is None or vorher is None or vorher.wert <= 0 \
            or not _tragfaehig(jetzt.wert, vorher.wert):
        # Wachstum von einer negativen, leeren oder winzigen Basis aus ist
        # keine Zahl, die etwas sagt - "von -3 auf +2" sind keine -167 %, und
        # "von 0,05 auf 7,2" keine 14.925 %.
        return None
    return Wert(jetzt.wert / vorher.wert - 1, jetzt.abgeleitet or vorher.abgeleitet)


def reihen(werte: list[dict], art: str, anzahl: int | None = None) -> dict[str, Any]:
    """Die Tabelle einer Ansicht: Spalten sind Zeitraeume, Zeilen Kennzahlen.

    ``art`` ist "quartal" oder "jahr". Jede Zelle traegt, ob sie abgelesen,
    abgeleitet (Q4) oder gerechnet (Quote, Wachstum) ist.
    """
    if art not in ("quartal", "jahr"):
        raise ValueError(f"Ansicht {art!r} unbekannt")
    anzahl = anzahl or (QUARTALE if art == "quartal" else JAHRE)
    baum = _nach_schluessel(werte)
    _leite_zwischenquartale_ab(baum)
    _leite_viertes_quartal_ab(baum)
    spalten = _spalten(baum, art, anzahl)
    enden = [date.fromisoformat(s["ende"]) for s in spalten]

    def zelle(w: Wert | None) -> dict | None:
        return None if w is None else {"wert": str(w.wert), "abgeleitet": w.abgeleitet}

    zeilen: list[dict] = []
    einheiten: dict[str, str] = {}
    for kennzahl in KENNZAHLEN:
        zellen = [_wert_fuer(baum, kennzahl.schluessel, art, e) for e in enden]
        if not any(zellen):
            continue
        quelle = "stichtag" if kennzahl.art == "stichtag" else art
        for zeile in baum.get(kennzahl.schluessel, {}).get(quelle, {}).values():
            if zeile.get("einheit"):
                einheiten[kennzahl.schluessel] = zeile["einheit"]
        zeilen.append({
            "schluessel": kennzahl.schluessel, "name": kennzahl.name,
            "einheit": kennzahl.einheit, "waehrung": einheiten.get(kennzahl.schluessel),
            "art": "abgelesen", "werte": [zelle(z) for z in zellen],
        })

    def gerechnet(schluessel: str, name: str, einheit: str, rechnung) -> None:
        zellen = [rechnung(e) for e in enden]
        if any(zellen):
            zeilen.append({"schluessel": schluessel, "name": name, "einheit": einheit,
                           "waehrung": None, "art": "gerechnet",
                           "werte": [zelle(z) for z in zellen]})

    gerechnet("umsatzwachstum", "Umsatzwachstum zum Vorjahr", "quote",
              lambda e: _wachstum(_wert_fuer(baum, "umsatz", art, e),
                                  _vorjahr(baum, "umsatz", art, e)))
    gerechnet("bruttomarge", "Bruttomarge", "quote",
              lambda e: _quote(_wert_fuer(baum, "bruttogewinn", art, e),
                               _wert_fuer(baum, "umsatz", art, e)))
    gerechnet("nettomarge", "Nettomarge", "quote",
              lambda e: _quote(_wert_fuer(baum, "nettoergebnis", art, e),
                               _wert_fuer(baum, "umsatz", art, e)))
    gerechnet("eigenkapitalquote", "Eigenkapitalquote", "quote",
              lambda e: _quote(_wert_fuer(baum, "eigenkapital", art, e),
                               _wert_fuer(baum, "bilanzsumme", art, e)))

    # Die Reihenfolge der Seite: Umsatz, Wachstum, Margen bei den Ergebnissen.
    ordnung = ["umsatz", "umsatzwachstum", "bruttogewinn", "bruttomarge",
               "operatives_ergebnis", "nettoergebnis", "nettomarge", "gewinn_je_aktie",
               "operativer_cashflow", "forschung_entwicklung", "kasse", "bilanzsumme",
               "verbindlichkeiten", "eigenkapital", "eigenkapitalquote", "aktien_verwaessert"]
    zeilen.sort(key=lambda z: ordnung.index(z["schluessel"]) if z["schluessel"] in ordnung else 99)
    return {"art": art, "spalten": spalten, "zeilen": zeilen}
