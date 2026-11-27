"""Die Rechnungen des Portfoliomanagements - rein, auf uebergebenen Zahlen.

Statistik in Gleitkomma, nicht in Decimal: eine Volatilitaet ist eine
Schaetzung aus einer Stichprobe, keine Buchung. Zwei Nachkommastellen sind
mehr, als sie verdient.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable

#: Weniger als ein halbes Jahr Wochenkurse ergibt keine Volatilitaet, die
#: etwas sagt. Die Zahl steht dann als "nicht berechnet", nicht als 0.
MINDESTWOCHEN = 26
WOCHEN_JE_JAHR = 52


def wochenrenditen(kurse: Iterable[tuple[date, Decimal | float]]) -> dict[date, float]:
    """Stetige Wochenrenditen (log) zwischen aufeinanderfolgenden Kursen."""
    punkte = sorted((d, float(k)) for d, k in kurse if k and float(k) > 0)
    renditen: dict[date, float] = {}
    for (_, vorher), (tag, jetzt) in zip(punkte, punkte[1:]):
        renditen[tag] = math.log(jetzt / vorher)
    return renditen


def _std(werte: list[float]) -> float | None:
    if len(werte) < 2:
        return None
    mittel = sum(werte) / len(werte)
    return math.sqrt(sum((w - mittel) ** 2 for w in werte) / (len(werte) - 1))


def volatilitaet(renditen: dict[date, float], mindestens: int = MINDESTWOCHEN) -> float | None:
    """Jahresvolatilitaet aus Wochenrenditen: Stichprobenstreuung mal Wurzel 52."""
    werte = list(renditen.values())
    if len(werte) < mindestens:
        return None
    streuung = _std(werte)
    return streuung * math.sqrt(WOCHEN_JE_JAHR) if streuung is not None else None


def groesster_rueckgang(kurse: Iterable[tuple[date, Decimal | float]]) -> float | None:
    """Der tiefste Stand unter einem vorherigen Hoechststand, als Anteil."""
    hoch = None
    tiefster = 0.0
    for _, kurs in sorted((d, float(k)) for d, k in kurse):
        if hoch is None or kurs > hoch:
            hoch = kurs
        elif hoch:
            tiefster = min(tiefster, kurs / hoch - 1)
    return tiefster if hoch is not None else None


def korrelation(a: dict[date, float], b: dict[date, float],
                mindestens: int = MINDESTWOCHEN) -> float | None:
    """Pearson ueber die gemeinsamen Wochen - und nur, wenn es genug davon gibt."""
    gemeinsam = sorted(set(a) & set(b))
    if len(gemeinsam) < mindestens:
        return None
    x = [a[t] for t in gemeinsam]
    y = [b[t] for t in gemeinsam]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    sxx = sum((xi - mx) ** 2 for xi in x)
    syy = sum((yi - my) ** 2 for yi in y)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


@dataclass
class Depotvolatilitaet:
    volatilitaet: float | None
    #: Gewichteter Schnitt der Einzelvolatilitaeten. Liegt er ueber der
    #: Depotvolatilitaet, arbeitet die Streuung - das Verhaeltnis der beiden
    #: ist die Diversifikationsquote.
    gewichteter_schnitt: float | None
    diversifikationsquote: float | None
    #: Anteil des Depots, dessen Kursreihe lang genug war. Der Rest fehlt in
    #: der Rechnung, und das steht dabei.
    abdeckung: float
    wochen: int
    fehlend: list[str] = field(default_factory=list)


def depotvolatilitaet(gewichte: dict[str, float], renditen: dict[str, dict[date, float]],
                      fenster: int = WOCHEN_JE_JAHR, mindestens: int = MINDESTWOCHEN) -> Depotvolatilitaet:
    """Volatilitaet des Depots aus den gemeinsamen Wochen der letzten ``fenster``.

    Gerechnet wird ueber die Positionen, die im Fenster genug Wochen haben;
    ihre Gewichte werden auf eins hochgerechnet. Was fehlt, wird benannt.
    """
    alle_wochen = sorted({t for r in renditen.values() for t in r})[-fenster:]
    dabei = {isin: g for isin, g in gewichte.items()
             if isin in renditen and sum(1 for t in alle_wochen if t in renditen[isin]) >= mindestens}
    fehlend = [isin for isin in gewichte if isin not in dabei]
    summe = sum(dabei.values())
    if not dabei or summe <= 0:
        return Depotvolatilitaet(None, None, None, 0.0, len(alle_wochen), fehlend)
    # Gemeinsame Wochen aller beteiligten Positionen im Fenster.
    wochen = [t for t in alle_wochen if all(t in renditen[i] for i in dabei)]
    if len(wochen) < mindestens:
        return Depotvolatilitaet(None, None, None, summe, len(wochen), fehlend)
    norm = {i: g / summe for i, g in dabei.items()}
    depot = [sum(norm[i] * renditen[i][t] for i in dabei) for t in wochen]
    vola = _std(depot)
    vola = vola * math.sqrt(WOCHEN_JE_JAHR) if vola is not None else None
    einzeln = {i: _std([renditen[i][t] for t in wochen]) for i in dabei}
    schnitt = sum(norm[i] * (einzeln[i] or 0) for i in dabei) * math.sqrt(WOCHEN_JE_JAHR)
    quote = schnitt / vola if vola else None
    return Depotvolatilitaet(vola, schnitt, quote, summe, len(wochen), fehlend)


def gewichteter_schnitt(gewichte: dict[str, float], werte: dict[str, float | None]) -> tuple[float | None, float]:
    """Gewichteter Mittelwert ueber die Positionen mit Wert, und deren Gewichtsanteil."""
    dabei = {i: g for i, g in gewichte.items() if werte.get(i) is not None}
    summe = sum(dabei.values())
    if summe <= 0:
        return None, 0.0
    return sum(g * werte[i] for i, g in dabei.items()) / summe, summe


def kassenreichweite(kasse: Decimal | float | None, operativer_cashflow_jahr: Decimal | float | None) -> float | None:
    """Monate, die die Kasse bei gleichbleibendem Mittelabfluss reicht.

    Nur bei negativem operativem Cashflow eine Zahl. Eine Firma, die Mittel
    erwirtschaftet, hat keine Reichweite, sondern keinen Abfluss - das ist
    None, nicht unendlich, und die Anzeige sagt "deckt sich selbst".
    """
    if kasse is None or operativer_cashflow_jahr is None:
        return None
    abfluss = -float(operativer_cashflow_jahr)
    if abfluss <= 0:
        return None
    return float(kasse) / (abfluss / 12)


@dataclass
class Thema:
    name: str
    gewicht: float
    firmen: list[str]


def themenverteilung(gewichte_je_firma: dict[str, float], themen: dict[str, str],
                     namen: dict[str, str] | None = None,
                     ohne: str = "ohne Thema") -> list[Thema]:
    """Gewicht je Thema, absteigend; Firmen ohne Thema in einer eigenen Gruppe."""
    gruppen: dict[str, Thema] = {}
    for firmen_id, gewicht in gewichte_je_firma.items():
        name = themen.get(firmen_id, ohne)
        gruppe = gruppen.setdefault(name, Thema(name, 0.0, []))
        gruppe.gewicht += gewicht
        gruppe.firmen.append((namen or {}).get(firmen_id, firmen_id))
    for g in gruppen.values():
        g.firmen.sort()
    return sorted(gruppen.values(), key=lambda t: (t.name == ohne, -t.gewicht))


def szenario(gewicht: float, schock: float) -> float:
    """Was ein Kursrueckgang einer Position dem Depot kostet, als Anteil."""
    return gewicht * schock
