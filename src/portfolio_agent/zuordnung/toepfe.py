"""Abgrenzung: was in einer Bestandsdatei keine Firma ist.

Kasse, Derivate und Sicherheiten stehen in denselben Zeilen wie Aktien, sind
aber keine Unternehmen. Wer sie als Firma zuordnet, erzeugt Klumpen, die es
nicht gibt.

Die Abgrenzung laeuft ueber die *Stellung* des Wortes, nicht ueber sein blosses
Vorkommen. "USD CASH" ist Kasse, "Cash America International" ist eine Firma.
Ein Filter, der nur nach dem Wort CASH sucht, wirft die Firma weg.
"""

from __future__ import annotations

import re
from enum import StrEnum

from .normalisierung import tokenisiere


class Topf(StrEnum):
    """Sammelbecken fuer Bestandszeilen, die keine Firma bezeichnen."""

    KASSE = "kasse"
    DERIVAT = "derivat"
    SICHERHEIT = "sicherheit"
    SONSTIGES = "sonstiges"


_KASSE_MARKER = frozenset(
    {"CASH", "LIQUIDITY", "GELD", "KONTO", "DEPOSIT", "DEPOSITS", "BARMITTEL"}
)

_SICHERHEIT_MARKER = frozenset(
    {"COLLATERAL", "MARGIN", "PLEDGED", "REPO", "REVREPO", "SICHERHEIT"}
)

_DERIVAT_MARKER = frozenset(
    {
        "FUT", "FUTURE", "FUTURES", "SWAP", "SWAPS", "TRS", "FORWARD", "FWD",
        "OPTION", "OPTIONS", "WARRANT", "WARRANTS", "CFD", "NDF",
    }
)

# Begleitwoerter, die neben einem Kasse-Marker stehen duerfen, ohne dass daraus
# ein Firmenname wird. Alles, was hier nicht steht, spricht fuer eine Firma.
_FUELLWOERTER = frozenset(
    {
        "AND", "OR", "OF", "THE", "AT", "IN", "ON", "FOR", "TO", "NET",
        "OTHER", "TOTAL", "SUM", "ACCOUNT", "ACCOUNTS", "ACCRUED", "INTEREST",
        "BALANCE", "BALANCES", "EQUIVALENT", "EQUIVALENTS", "PENDING",
        "SETTLEMENT", "SETTLEMENTS", "UNSETTLED", "TRADE", "TRADES", "RECEIVABLE",
        "RECEIVABLES", "PAYABLE", "PAYABLES", "SUBSCRIPTION", "SUBSCRIPTIONS",
        "REDEMPTION", "REDEMPTIONS", "BROKER", "CUSTODIAN", "BANK", "SHORT",
        "TERM", "OVERNIGHT", "VARIATION", "INITIAL", "POSTED", "HELD",
        "FUND", "PORTFOLIO", "MISC", "MISCELLANEOUS", "PAYABLES", "SONSTIGE",
        "FORDERUNGEN", "VERBINDLICHKEITEN", "ZINSEN", "SALDO", "GUTHABEN",
        "AUSSTEHEND", "MARKET", "MONEY", "LIQUIDE", "MITTEL",
        "ASSET", "ASSETS", "LIABILITY", "LIABILITIES", "VERMOEGEN",
        "POSITION", "POSITIONS", "EXPOSURE", "ADJUSTMENT",
    }
    | _KASSE_MARKER
    | _SICHERHEIT_MARKER
)

_WAEHRUNGEN = frozenset(
    {
        "EUR", "USD", "GBP", "GBX", "CHF", "JPY", "CNY", "CNH", "HKD", "SGD",
        "AUD", "NZD", "CAD", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON",
        "TRY", "ZAR", "BRL", "MXN", "CLP", "COP", "PEN", "ARS", "INR", "IDR",
        "KRW", "TWD", "THB", "MYR", "PHP", "VND", "ILS", "AED", "SAR", "QAR",
        "KWD", "EGP", "NGN", "RUB", "UAH", "ISK",
    }
)

# Terminmarkt-Kuerzel und Verfallsangaben: "SEP25", "ESU5", "DEC 2025".
_MONATE = frozenset(
    {"JAN", "FEB", "MAR", "MAER", "APR", "MAY", "MAI", "JUN", "JUL", "AUG",
     "SEP", "SEPT", "OCT", "OKT", "NOV", "DEC", "DEZ"}
)
_VERFALL = re.compile(r"^[A-Z]{0,4}\d{1,6}$")
# Verfallangabe in einem Wort: "SEP26", "DEC25", "MAR2027".
_VERFALL_MONAT = re.compile(
    r"^(JAN|FEB|MAR|MAER|APR|MAY|MAI|JUN|JUL|AUG|SEP|SEPT|OCT|OKT|NOV|DEC|DEZ)\d{1,4}$"
)

_LEERE_BEZEICHNUNG = frozenset({"", "-", "--", "NA", "NV", "NULL", "KEINE"})

# Anlageklassen, wie Emittenten sie in ihren Bestandsdateien benennen. Diese
# Angabe ist eine Auskunft und keine Vermutung - sie schlaegt deshalb die
# Namensheuristik.
_KLASSE_KASSE = ("barmittel", "cash", "liquid", "geldmarkt", "money market")
_KLASSE_DERIVAT = ("derivat", "derivative", "future", "termin", "option",
                   "swap", "forward", "fx", "devisen")
_KLASSE_SICHERHEIT = ("collateral", "sicherheit", "margin")


def _aus_anlageklasse(angabe: str | None) -> Topf | None:
    """Deutet die Anlageklassenangabe des Emittenten, wenn sie eindeutig ist."""
    if not angabe:
        return None
    text = angabe.strip().lower()
    if any(wort in text for wort in _KLASSE_SICHERHEIT):
        return Topf.SICHERHEIT
    # Reihenfolge: "Cash und/oder Derivate" nennt beides; Barmittel ist die
    # haeufigere und harmlosere Deutung, Derivate erkennt der Name meist selbst.
    if any(wort in text for wort in _KLASSE_DERIVAT) and not any(
        wort in text for wort in _KLASSE_KASSE
    ):
        return Topf.DERIVAT
    if any(wort in text for wort in _KLASSE_KASSE):
        return Topf.KASSE
    return None


def _ist_begleitwort(token: str) -> bool:
    return (
        token in _FUELLWOERTER
        or token in _WAEHRUNGEN
        or token in _MONATE
        or bool(_VERFALL.match(token))
    )


def erkenne_topf(
    bezeichnung: str,
    isin: str | None = None,
    anlageklasse: str | None = None,
) -> Topf | None:
    """Gibt den Topf zurueck, wenn die Zeile keine Firma bezeichnet, sonst None.

    ``anlageklasse`` ist die Angabe des Emittenten aus der Bestandsdatei. Wo
    sie vorliegt, geht sie vor: sie ist eine Auskunft, die Namensheuristik ist
    ein Schluss.

    Regel Kasse/Sicherheit: der Marker steht am Anfang oder am Ende, und alle
    uebrigen Tokens sind Begleitwoerter. "USD CASH" erfuellt das, "Cash America
    International" nicht - dort bleiben AMERICA und INTERNATIONAL uebrig, und
    das sind Namensbestandteile.

    Regel Derivat: der Marker steht im Schwanz der Bezeichnung, weil
    Terminkontrakte ihre Gattung anhaengen ("MSCI WORLD INDEX FUTURE SEP 25").
    "Option Care Health Inc" traegt den Marker vorne und bleibt eine Firma.
    """
    tokens = tokenisiere(bezeichnung)

    if not tokens or (len(tokens) == 1 and tokens[0] in _LEERE_BEZEICHNUNG):
        return Topf.SONSTIGES

    aus_angabe = _aus_anlageklasse(anlageklasse)
    if aus_angabe is not None:
        return aus_angabe

    # Eine ISIN ist der staerkste Beleg fuer ein echtes Wertpapier. Kassezeilen
    # tragen keine, Terminkontrakte in Bestandsdateien in aller Regel auch nicht.
    hat_isin = bool(isin and re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", isin.strip().upper()))

    menge = set(tokens)
    rand = {tokens[0], tokens[-1]}

    if not hat_isin:
        # Der Marker muss am Rand stehen; alles andere in der Zeile muss
        # Begleitwort sein. Sonst ist es ein Name, der zufaellig CASH enthaelt.
        marker_am_rand = rand & (_KASSE_MARKER | _SICHERHEIT_MARKER)
        if marker_am_rand and all(
            _ist_begleitwort(t) for t in tokens if t not in marker_am_rand
        ):
            # Eine gestellte Sicherheit bleibt eine Sicherheit, auch wenn das
            # Wort CASH davorsteht ("CASH COLLATERAL USD").
            return (
                Topf.SICHERHEIT
                if menge & _SICHERHEIT_MARKER
                else Topf.KASSE
            )

        # Ein Waehrungspaar ist ein Devisengeschaeft, keine Firma: "SGD/USD".
        if len(tokens) >= 2 and all(t in _WAEHRUNGEN for t in tokens):
            return Topf.DERIVAT

        # Reine Buchhaltungszeilen ohne Firmenbestandteil: "NET OTHER ASSETS",
        # "PENDING SETTLEMENTS". Sie tragen keinen Namen, den man zuordnen
        # koennte, und gehoeren trotzdem nicht auf eine Firma verteilt.
        #
        # Mindestens zwei Tokens: sonst faellt "F5" darunter, weil es wie eine
        # Verfallangabe aussieht - und F5 ist eine Firma.
        if len(tokens) >= 2 and all(_ist_begleitwort(t) for t in tokens):
            if menge & _SICHERHEIT_MARKER:
                return Topf.SICHERHEIT
            if menge & _KASSE_MARKER:
                return Topf.KASSE
            return Topf.SONSTIGES

    # Derivate haengen ihre Gattung an: "MSCI WORLD INDEX FUTURE SEP 25".
    # Das erste Token zaehlt nie zum Schwanz, sonst wuerde bei kurzen Namen der
    # Kopf mitgelesen und "Option Care Health" zum Derivat.
    schwanz = set(tokens[1:][-3:]) if len(tokens) > 1 else menge
    if schwanz & _DERIVAT_MARKER:
        return Topf.DERIVAT

    # Terminkontrakte tragen das Wort "Future" nicht immer: iShares schreibt
    # "S&P500 EMINI SEP 26" und "TOPIX INDEX DEC 26". Was auf einen
    # Verfallmonat endet, ist ein Termingeschaeft - Firmennamen enden nicht so.
    if len(tokens) >= 2:
        if _VERFALL_MONAT.match(tokens[-1]):
            return Topf.DERIVAT
        if tokens[-2] in _MONATE and re.fullmatch(r"\d{1,4}", tokens[-1]):
            return Topf.DERIVAT

    return None
