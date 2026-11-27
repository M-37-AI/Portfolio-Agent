"""SEC EDGAR als Quelle fuer Abschlusswerte - ueber die XBRL-Schnittstelle.

Jede Firma, die bei der SEC einreicht, liefert ihre Berichte in XBRL, und die
SEC stellt daraus je Firma eine Datei mit allen jemals berichteten Werten
bereit ("companyfacts"). Kostenlos, ohne Schluessel, maschinenlesbar - fuer
US-Firmen und fuer auslaendische Einreicher (Formular 20-F), nicht fuer
Firmen, die nur in Kanada oder Frankreich berichten.

**Die SEC verlangt eine Kontaktangabe im User-Agent.** Sie steht in der
``.env`` als ``SEC_KONTAKT`` und wird nicht erfunden: ohne Eintrag klopft
dieses Modul nirgends an. Wer den Eintrag setzt, entscheidet selbst, welche
Adresse bei der SEC ankommt.

**Was ein "frame" ist.** Derselbe Quartalsumsatz steht in drei Berichten
(im Quartalsbericht, im naechsten als Vergleich, im Jahresbericht). Die SEC
markiert je Konzept und Zeitraum genau einen Wert als massgeblich - das ist
das ``frame``-Feld, etwa "CY2026Q2" fuer das Quartal oder "CY2025" fuer das
Jahr, "CY2026Q2I" fuer einen Stichtag. Gelesen wird nur, was ein frame traegt;
alles andere sind Wiederholungen.

**Was hier nicht steht:** ein viertes Quartal. Berichtet wird das Jahr, nicht
das letzte Quartal; das rechnet perioden.py aus Jahr minus drei Quartalen,
und es steht als gerechnet dabei.

**Die Ausnahme vom frame:** Cashflows werden seit Jahresbeginn berichtet -
sechs Monate, neun Monate -, und fuer diese Zeitraeume vergibt die SEC kein
frame. Sie werden trotzdem gelesen (als "kumuliert", der spaeter eingereichte
Wert gewinnt), damit perioden.py das zweite und dritte Quartal daraus rechnen
kann. Sonst haette der operative Cashflow je Jahr nur ein Quartal.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

from ..abruf.quelle import RohAbschlusswert
from ..zuordnung import stammform
from ..zuordnung.normalisierung import normalisiere
from ..zuordnung.namenssuche import namen_passen
from .konzepte import KENNZAHLEN

protokoll = logging.getLogger(__name__)

ANTWORTFRIST = 30.0
#: Die SEC erlaubt zehn Anfragen je Sekunde. Ein Abstand darunter ist Hoeflichkeit.
PAUSE_S = 0.15
_FRAME = re.compile(r"^CY(\d{4})(?:Q([1-4]))?(I)?$")
#: Formulare, die Abschluesse tragen. 8-K und 6-K sind Mitteilungen, kein Abschluss.
ABSCHLUSSFORMULARE = frozenset({"10-K", "10-Q", "20-F", "40-F", "10-K/A", "10-Q/A", "20-F/A"})


@dataclass(frozen=True)
class Firmensuche:
    firmen_id: str
    name: str
    #: Der eingetragene Name laut Broker ("International Business Machines
    #: Corp"), wenn bekannt. Die SEC fuehrt den, nicht "IBM".
    rechtsname: str | None = None


@dataclass(frozen=True)
class CikTreffer:
    firmen_id: str
    cik: int | None
    sec_name: str | None
    begruendung: str
    kandidaten: tuple[str, ...] = ()

    @property
    def gefunden(self) -> bool:
        return self.cik is not None


def cik_treffer(verzeichnis: dict, suche: Firmensuche) -> CikTreffer:
    """Die CIK zu einer Firma aus dem Firmenverzeichnis der SEC.

    Erst der eingetragene Name Wort fuer Wort (mit Rechtsform), dann die
    Stammformen genau, dann der Namensanfang - und jede Stufe nur, wenn sie
    genau eine Firma ergibt. Zwei Firmen, die beide passen, sind kein halber
    Treffer, sondern keiner: die Zahlen der falschen Firma unter dem richtigen
    Namen waeren schlimmer als keine Zahlen.

    Die erste Stufe gibt es wegen "BRC Group Holdings Inc": als Stammform ist
    das "BRC", und "BRC Inc." ist es auch. Wort fuer Wort verglichen ist es
    nur eine Firma.
    """
    eintraege = [
        (int(e["cik_str"]), str(e.get("title") or ""), str(e.get("ticker") or ""))
        for e in (verzeichnis.values() if isinstance(verzeichnis, dict) else verzeichnis)
        if isinstance(e, dict) and e.get("cik_str") is not None
    ]
    namen = [(n, art) for n, art in
             ((suche.rechtsname, "eingetragener Name"), (suche.name, "Name")) if n]
    gesuchte = [(stammform(n), art) for n, art in namen]

    for name, art in namen:
        voll = normalisiere(name)
        woertlich = {cik: titel for cik, titel, _ in eintraege if normalisiere(titel) == voll}
        if len(woertlich) == 1:
            cik, titel = next(iter(woertlich.items()))
            return CikTreffer(suche.firmen_id, cik, titel, f"{art} stimmt Wort für Wort überein")

    for stamm, art in gesuchte:
        genau = {cik: titel for cik, titel, _ in eintraege if stammform(titel) == stamm}
        if len(genau) == 1:
            cik, titel = next(iter(genau.items()))
            return CikTreffer(suche.firmen_id, cik, titel, f"{art} stimmt genau überein")
        if len(genau) > 1:
            return CikTreffer(suche.firmen_id, None, None,
                              f"{art} passt auf {len(genau)} Firmen im SEC-Verzeichnis",
                              tuple(sorted(genau.values())))

    for stamm, art in gesuchte:
        anfang = {cik: titel for cik, titel, _ in eintraege
                  if stammform(titel) != stamm and namen_passen(stammform(titel), stamm)}
        if len(anfang) == 1:
            cik, titel = next(iter(anfang.items()))
            return CikTreffer(suche.firmen_id, cik, titel,
                              f"{art} als Namensanfang, einziger Treffer")
        if len(anfang) > 1:
            return CikTreffer(suche.firmen_id, None, None,
                              f"{art} als Namensanfang passt auf {len(anfang)} Firmen",
                              tuple(sorted(anfang.values()))[:8])

    return CikTreffer(suche.firmen_id, None, None,
                      "nicht im SEC-Verzeichnis - reicht dort nicht ein")


def _datum(text) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def _zahl(wert) -> Decimal | None:
    try:
        return Decimal(str(wert)) if wert is not None else None
    except InvalidOperation:
        return None


def lies_abschluss(daten: dict) -> list[RohAbschlusswert]:
    """Aus einer companyfacts-Datei die Werte der vorgesehenen Kennzahlen.

    Je Kennzahl werden alle vorgesehenen Konzepte gelesen und die Werte nach
    Zeitraum zusammengelegt. Tragen zwei Konzepte denselben Zeitraum, gewinnt
    der spaeter eingereichte Wert - und bei Gleichstand das Konzept, das in
    der Liste weiter vorn steht.
    """
    cik = int(daten.get("cik") or 0)
    fakten = daten.get("facts") or {}
    ergebnis: list[RohAbschlusswert] = []

    for kennzahl in KENNZAHLEN:
        kandidaten = [("us-gaap", k) for k in kennzahl.us_gaap] \
            + [("ifrs-full", k) for k in kennzahl.ifrs]
        beste: dict[tuple[str, date], tuple[int, RohAbschlusswert]] = {}
        for rang, (taxonomie, konzept) in enumerate(kandidaten):
            einheiten = ((fakten.get(taxonomie) or {}).get(konzept) or {}).get("units") or {}
            for einheit, werte in einheiten.items():
                for fakt in werte:
                    rahmen = fakt.get("frame")
                    treffer = _FRAME.match(str(rahmen or ""))
                    ende = _datum(fakt.get("end"))
                    start = _datum(fakt.get("start"))
                    wert = _zahl(fakt.get("val"))
                    if ende is None or wert is None:
                        continue
                    if treffer:
                        art = "stichtag" if treffer.group(3) else (
                            "quartal" if treffer.group(2) else "jahr")
                    elif kennzahl.art == "dauer" and start and _kumuliert(start, ende):
                        art = "kumuliert"
                        rahmen = None
                    else:
                        continue
                    if (kennzahl.art == "stichtag") != (art == "stichtag"):
                        # Ein Bestand mit Zeitraum oder ein Fluss am Stichtag
                        # waere ein Lesefehler der Taxonomie, nicht unserer.
                        continue
                    neu = RohAbschlusswert(
                        cik=cik, kennzahl=kennzahl.schluessel, konzept=konzept,
                        taxonomie=taxonomie, einheit=einheit, periode_art=art,
                        periode_ende=ende, wert=wert,
                        periode_start=_datum(fakt.get("start")), rahmen=rahmen,
                        formular=fakt.get("form"), eingereicht_am=_datum(fakt.get("filed")),
                    )
                    schluessel = (art, ende)
                    alt = beste.get(schluessel)
                    if alt is None or _juenger(neu, alt[1]) or (
                            neu.eingereicht_am == alt[1].eingereicht_am and rang < alt[0]):
                        beste[schluessel] = (rang, neu)
        ergebnis.extend(w for _, w in beste.values())

    ergebnis.sort(key=lambda w: (w.kennzahl, w.periode_art, w.periode_ende))
    return ergebnis


def _kumuliert(start: date, ende: date) -> bool:
    """Sechs oder neun Monate - die Zeitraeume seit Jahresbeginn im Zwischenbericht."""
    tage = (ende - start).days
    return 170 <= tage <= 195 or 260 <= tage <= 285


def _juenger(a: RohAbschlusswert, b: RohAbschlusswert) -> bool:
    return (a.eingereicht_am or date.min) > (b.eingereicht_am or date.min)


def letzte_einreichung(submissions: dict) -> tuple[str, date] | None:
    """Formular und Datum des juengsten Abschlusses aus der Einreichungsliste."""
    juengste = (submissions.get("filings") or {}).get("recent") or {}
    formulare = juengste.get("form") or []
    daten = juengste.get("filingDate") or []
    for formular, tag in zip(formulare, daten):
        if formular in ABSCHLUSSFORMULARE:
            datum = _datum(tag)
            if datum:
                return formular, datum
    return None


class EdgarQuelle:
    schluessel = "sec_edgar"

    def __init__(self, kontakt: str, client: httpx.Client | None = None,
                 pause_s: float = PAUSE_S) -> None:
        kontakt = (kontakt or "").strip()
        if "@" not in kontakt:
            raise ValueError(
                "SEC_KONTAKT braucht eine erreichbare Adresse (\"Name email@domain\"); "
                "die SEC verlangt sie, und erfunden wird keine.")
        self._kopf = {"User-Agent": f"portfolio-agent/0.4 {kontakt}",
                      "Accept-Encoding": "gzip, deflate"}
        self._client = client
        self._pause_s = pause_s
        self.probleme: list[str] = []

    def _hole(self, adresse: str) -> dict | None:
        client = self._client or httpx.Client(timeout=ANTWORTFRIST, headers=self._kopf)
        try:
            antwort = client.get(adresse, headers=self._kopf)
            antwort.raise_for_status()
            return antwort.json()
        except (httpx.HTTPError, ValueError) as fehler:
            self.probleme.append(f"{adresse}: {fehler}")
            protokoll.warning("SEC EDGAR: %s: %s", adresse, fehler)
            return None
        finally:
            if self._client is None:
                client.close()
            if self._pause_s:
                time.sleep(self._pause_s)

    def firmenverzeichnis(self) -> dict | None:
        """Alle Firmen mit Ticker, CIK und eingetragenem Namen - eine Datei."""
        return self._hole("https://www.sec.gov/files/company_tickers.json")

    def letzte_einreichung(self, cik: int) -> tuple[str, date] | None:
        daten = self._hole(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
        return letzte_einreichung(daten) if daten else None

    def einreichungsliste(self, cik: int) -> dict | None:
        """Die ganze Einreichungsliste, nicht nur der juengste Abschluss.

        Dieselbe Antwort, aus der ``letzte_einreichung`` liest - hier
        ungefiltert, weil die Pflichtmeldungen (8-K, 6-K) daraus ihre eigene
        Auswahl treffen.
        """
        return self._hole(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")

    def dokument(self, adresse: str) -> str | None:
        """Ein eingereichtes Dokument als Text, so wie es bei EDGAR liegt.

        Anders als ``_hole`` kommt hier kein JSON zurueck, sondern die Seite
        selbst - Pflichtmeldungen sind HTML. Dieselbe Kennung im Kopf,
        dieselbe Pause zwischen zwei Abrufen: die Etikette der SEC gilt fuer
        beide Wege.
        """
        client = self._client or httpx.Client(timeout=ANTWORTFRIST, headers=self._kopf)
        try:
            antwort = client.get(adresse, headers=self._kopf)
            antwort.raise_for_status()
            return antwort.text
        except httpx.HTTPError as fehler:
            self.probleme.append(f"{adresse}: {fehler}")
            protokoll.warning("SEC EDGAR: %s: %s", adresse, fehler)
            return None
        finally:
            if self._client is None:
                client.close()
            if self._pause_s:
                time.sleep(self._pause_s)

    def abschluss(self, cik: int) -> list[RohAbschlusswert]:
        daten = self._hole(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        return lies_abschluss(daten) if daten else []
