"""Pruefung, ob eine Aussage ueberhaupt falsch werden kann.

Angenommen werden nur falsifizierbare Aussagen: eine Richtung, ein Bezug, ein
Datum. "Tech ist ambitioniert bewertet" wird abgelehnt - nicht weil es falsch
waere, sondern weil es weder falsch noch richtig werden kann. "Position X liegt
am 31.12. unter Y EUR" wird angenommen.

Die Pruefung arbeitet auf Text und uebergebenen Angaben und kennt keine
Datenbank. Der Ablehnungsfall ist damit ohne Postgres pruefbar - und er ist der
Fall, auf den es ankommt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class Richtung(StrEnum):
    UNTER = "unter"
    UEBER = "ueber"
    STEIGT = "steigt"
    FAELLT = "faellt"


class Bezugsart(StrEnum):
    ISIN = "isin"
    FIRMA = "firma"
    KENNZAHL = "kennzahl"


# Wertende Woerter ohne Messgroesse. Sie machen eine Aussage nicht falsch,
# sondern unpruefbar - und werden deshalb in der Ablehnung benannt, damit das
# Modell sieht, woran es lag.
_WERTUNGEN = frozenset(
    {
        "ambitioniert", "teuer", "guenstig", "günstig", "billig", "attraktiv",
        "interessant", "ueberbewertet", "überbewertet", "unterbewertet",
        "solide", "schwach", "stark", "riskant", "sicher", "vielversprechend",
        "problematisch", "gesund", "angespannt", "sportlich", "ambitioniert",
        "fair", "heiss", "heiß", "ueberhitzt", "überhitzt", "aussichtsreich",
    }
)

_ISIN = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b")

_EINSCHLIESSEND = re.compile(
    r"\b(mindestens|hoechstens|höchstens|nicht mehr als|nicht weniger als)\b", re.I
)

_RICHTUNGSWOERTER: tuple[tuple[re.Pattern[str], Richtung], ...] = (
    (re.compile(r"\b(unter|hoechstens|höchstens|weniger als|unterschreitet)\b", re.I), Richtung.UNTER),
    (re.compile(r"\b(ueber|über|mindestens|mehr als|ueberschreitet|überschreitet)\b", re.I), Richtung.UEBER),
    # Auch die Grundform: "wird fallen" ist so pruefbar wie "faellt".
    (re.compile(r"\b(steigt|steigen|gewinnt|gewinnen|zulegt|zulegen|legt zu|"
                r"waechst|wächst|wachsen|erhoeht|erhöht)\b", re.I), Richtung.STEIGT),
    (re.compile(r"\b(faellt|fällt|fallen|sinkt|sinken|verliert|verlieren|"
                r"gibt nach|nachgeben|verringert)\b", re.I), Richtung.FAELLT),
)

_MONATSNAMEN = {
    "januar": 1, "februar": 2, "maerz": 3, "märz": 3, "april": 4, "mai": 5,
    "juni": 6, "juli": 7, "august": 8, "september": 9, "oktober": 10,
    "november": 11, "dezember": 12,
}

_DATUM_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
# Die Jahresangabe ist optional und steht am Ende. Die Wortgrenze gehoert
# deshalb in die optionale Gruppe: nach "31.12." folgt keine, und ohne diese
# Klammerung faende der Ausdruck das Datum nicht.
_DATUM_PUNKT = re.compile(r"\b(\d{1,2})\.\s*(\d{1,2})\.(?:\s*(\d{4})\b)?")
_DATUM_MONATSNAME = re.compile(
    r"\b(\d{1,2})\.?\s*(" + "|".join(_MONATSNAMEN) + r")(?:\s*(\d{4})\b)?", re.I
)
_JAHRESENDE = re.compile(r"\b(jahresende|jahresschluss|zum jahreswechsel)\b", re.I)
_QUARTAL = re.compile(r"\bQ([1-4])[\s/]*(\d{4})\b", re.I)

_ZAHL_MIT_EINHEIT = re.compile(
    r"(-?\d{1,3}(?:[.\s]\d{3})*(?:,\d+)?|-?\d+(?:\.\d+)?)\s*"
    r"(EUR|€|USD|\$|CHF|GBP|%|Prozent)",
    re.I,
)

_EINHEITEN = {"€": "EUR", "$": "USD", "prozent": "%"}


@dataclass
class Pruefergebnis:
    """Ergebnis der Falsifizierbarkeitspruefung."""

    angenommen: bool
    aussage: str
    bezug: str | None = None
    bezug_art: Bezugsart | None = None
    richtung: Richtung | None = None
    schwelle: Decimal | None = None
    schwelle_prozent: Decimal | None = None
    einheit: str | None = None
    pruefdatum: date | None = None
    #: "mindestens" und "hoechstens" schliessen den Grenzwert ein, "ueber" und
    #: "unter" nicht.
    inklusive: bool = False
    fehlend: list[str] = field(default_factory=list)
    begruendung: str = ""


def _zahl(text: str) -> Decimal | None:
    roh = text.strip().replace(" ", "")
    if "," in roh:
        roh = roh.replace(".", "").replace(",", ".")
    try:
        return Decimal(roh)
    except InvalidOperation:
        return None


def _finde_datum(text: str, heute: date) -> date | None:
    """Sucht ein Pruefdatum im Text.

    Ohne Jahresangabe wird das naechste Vorkommen genommen: wer im September
    "31.12." schreibt, meint den kommenden, nicht den vergangenen.
    """
    treffer = _DATUM_ISO.search(text)
    if treffer:
        try:
            return date(*(int(g) for g in treffer.groups()))
        except ValueError:
            return None

    treffer = _DATUM_PUNKT.search(text)
    if treffer:
        tag, monat, jahr = treffer.groups()
        return _mit_jahr(int(tag), int(monat), jahr, heute)

    treffer = _DATUM_MONATSNAME.search(text)
    if treffer:
        tag, monat, jahr = treffer.groups()
        return _mit_jahr(int(tag), _MONATSNAMEN[monat.lower()], jahr, heute)

    treffer = _QUARTAL.search(text)
    if treffer:
        quartal, jahr = int(treffer.group(1)), int(treffer.group(2))
        letzter = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}[quartal]
        return date(jahr, *letzter)

    if _JAHRESENDE.search(text):
        return date(heute.year, 12, 31)

    return None


def _mit_jahr(tag: int, monat: int, jahr: str | None, heute: date) -> date | None:
    try:
        if jahr:
            return date(int(jahr), monat, tag)
        kandidat = date(heute.year, monat, tag)
        return kandidat if kandidat > heute else date(heute.year + 1, monat, tag)
    except ValueError:
        return None


def _erkenne_richtung(text: str) -> Richtung | None:
    """Bestimmt die Richtung aus dem Text.

    Vergleich und Veraenderung teilen sich Woerter: "steigt um mindestens 10 %"
    traegt sowohl "steigt" als auch "mindestens". Entschieden wird ueber die
    Einheit der Schwelle - eine Prozentangabe misst eine Veraenderung, ein
    Betrag einen Stand.
    """
    vergleich = next(
        (r for m, r in _RICHTUNGSWOERTER if r in (Richtung.UNTER, Richtung.UEBER)
         and m.search(text)),
        None,
    )
    veraenderung = next(
        (r for m, r in _RICHTUNGSWOERTER if r in (Richtung.STEIGT, Richtung.FAELLT)
         and m.search(text)),
        None,
    )
    if vergleich and veraenderung:
        _, prozent, _ = _finde_schwelle(text)
        return veraenderung if prozent is not None else vergleich
    return vergleich or veraenderung


def _finde_schwelle(text: str) -> tuple[Decimal | None, Decimal | None, str | None]:
    treffer = _ZAHL_MIT_EINHEIT.search(text)
    if not treffer:
        return None, None, None
    wert = _zahl(treffer.group(1))
    einheit = treffer.group(2).upper()
    einheit = _EINHEITEN.get(einheit.lower(), einheit)
    if wert is None:
        return None, None, None
    if einheit == "%":
        return None, wert, "%"
    return wert, None, einheit


def pruefe_falsifizierbarkeit(
    aussage: str,
    *,
    bezug: str | None = None,
    richtung: str | None = None,
    schwelle: Decimal | float | str | None = None,
    pruefdatum: date | None = None,
    einheit: str | None = None,
    heute: date | None = None,
) -> Pruefergebnis:
    """Prueft, ob eine Aussage die drei Bestandteile traegt.

    Ausdrueckliche Angaben gehen dem Text vor: wer die Bestandteile einzeln
    uebergibt, muss sie nicht zusaetzlich in Prosa formulieren.
    """
    heute = heute or date.today()
    text = (aussage or "").strip()
    fehlend: list[str] = []

    # --- Bezug ---
    gefundener_bezug, art = None, None
    if bezug:
        gefundener_bezug = bezug.strip()
        art = Bezugsart.ISIN if _ISIN.fullmatch(gefundener_bezug.upper()) else Bezugsart.FIRMA
    else:
        treffer = _ISIN.search(text.upper())
        if treffer:
            gefundener_bezug, art = treffer.group(1), Bezugsart.ISIN
    if not gefundener_bezug:
        fehlend.append("bezug")

    # --- Richtung ---
    gefundene_richtung = None
    if richtung:
        try:
            gefundene_richtung = Richtung(richtung.strip().lower())
        except ValueError:
            fehlend.append("richtung")
    else:
        gefundene_richtung = _erkenne_richtung(text)
    if gefundene_richtung is None and "richtung" not in fehlend:
        fehlend.append("richtung")

    # --- Datum ---
    gefundenes_datum = pruefdatum or _finde_datum(text, heute)
    if gefundenes_datum is None:
        fehlend.append("pruefdatum")
    elif gefundenes_datum <= heute:
        return Pruefergebnis(
            angenommen=False,
            aussage=text,
            fehlend=["pruefdatum"],
            begruendung=(
                f"Das Prüfdatum {gefundenes_datum} liegt nicht in der Zukunft. "
                "Eine Aussage über die Vergangenheit ist keine Prognose - "
                "sie lässt sich nachschlagen."
            ),
        )

    # --- Schwelle ---
    gefundene_schwelle = Decimal(str(schwelle)) if schwelle is not None else None
    prozent = None
    gefundene_einheit = einheit
    if gefundene_schwelle is None:
        gefundene_schwelle, prozent, erkannte_einheit = _finde_schwelle(text)
        gefundene_einheit = gefundene_einheit or erkannte_einheit

    if gefundene_richtung in (Richtung.UNTER, Richtung.UEBER) and (
        gefundene_schwelle is None and prozent is None
    ):
        # "unter" und "ueber" verlangen einen Wert; "steigt" und "faellt"
        # beziehen sich auf den Kursstand bei Erstellung und kommen ohne aus.
        fehlend.append("schwelle")

    if fehlend:
        return Pruefergebnis(
            angenommen=False,
            aussage=text,
            bezug=gefundener_bezug,
            bezug_art=art,
            richtung=gefundene_richtung,
            schwelle=gefundene_schwelle,
            schwelle_prozent=prozent,
            einheit=gefundene_einheit,
            pruefdatum=gefundenes_datum,
            fehlend=fehlend,
            begruendung=_ablehnung(text, fehlend),
        )

    return Pruefergebnis(
        angenommen=True,
        aussage=text,
        inklusive=bool(_EINSCHLIESSEND.search(text)),
        bezug=gefundener_bezug,
        bezug_art=art,
        richtung=gefundene_richtung,
        schwelle=gefundene_schwelle,
        schwelle_prozent=prozent,
        einheit=gefundene_einheit or "EUR",
        pruefdatum=gefundenes_datum,
        begruendung=_annahme(
            gefundener_bezug, gefundenes_datum, gefundene_richtung,
            gefundene_schwelle, prozent, gefundene_einheit,
        ),
    )


def _annahme(
    bezug: str, pruefdatum: date, richtung: Richtung,
    schwelle: Decimal | None, prozent: Decimal | None, einheit: str | None,
) -> str:
    """Formuliert, was genau am Pruefdatum nachgesehen wird."""
    if richtung in (Richtung.UNTER, Richtung.UEBER):
        wort = "unter" if richtung is Richtung.UNTER else "über"
        wieviel = (
            f"{schwelle} {einheit or 'EUR'}" if schwelle is not None
            else f"{prozent} % des heutigen Kurses"
        )
        satz = f"{bezug} notiert am {pruefdatum} {wort} {wieviel}"
    else:
        wort = "hoeher" if richtung is Richtung.STEIGT else "niedriger"
        um = f" um mindestens {prozent} %" if prozent is not None else ""
        satz = (
            f"{bezug} notiert am {pruefdatum}{um} {wort} als am Tag der "
            "Eintragung"
        )
    return f"Falsifizierbar: {satz}."


_ERKLAERUNG = {
    "bezug": (
        "ein Bezug - eine ISIN im Text oder ein Firmenname im Feld 'bezug'. "
        "Worauf sich die Aussage bezieht, muss eindeutig sein"
    ),
    "richtung": (
        "eine Richtung - unter, über, steigt oder fällt. Eine Aussage ohne "
        "Richtung kann nicht falsch werden"
    ),
    "schwelle": (
        "ein Wert, gegen den geprüft wird. 'unter' und 'über' brauchen eine "
        "Zahl; 'steigt' und 'fällt' beziehen sich auf den heutigen Kurs und "
        "kommen ohne aus"
    ),
    "pruefdatum": (
        "ein Datum in der Zukunft, an dem sich die Aussage prüfen lässt"
    ),
}


def _ablehnung(text: str, fehlend: list[str]) -> str:
    teile = [
        "Die Aussage ist nicht falsifizierbar und wird nicht eingetragen.",
        "Es fehlt: " + "; ".join(_ERKLAERUNG[f] for f in fehlend) + ".",
    ]

    gefunden = sorted(
        {w for w in _WERTUNGEN if re.search(rf"\b{re.escape(w)}\b", text, re.I)}
    )
    if gefunden:
        teile.append(
            f"Wörter wie {', '.join(repr(w) for w in gefunden)} bewerten, ohne "
            "zu messen. Sie machen die Aussage nicht falsch, sondern unprüfbar."
        )

    teile.append(
        "Angenommen wird zum Beispiel: 'US67066G1040 liegt am 31.12.2026 unter "
        "120 EUR'."
    )
    return " ".join(teile)
