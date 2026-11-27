"""Bestandsdateien der Haeuser, die im Depot liegen.

Gebaut sind die Parser fuer iShares, Xtrackers, Amundi und SPDR - die Haeuser
des Demo-Depots und der ueblichen deutschen Retail-Depots. Nicht fuer alle:
jeder Parser ist Pflege, und ein Parser fuer ein Haus, das man nicht haelt,
ist Pflege ohne Gegenwert.

Ein weiteres Haus aufzunehmen heisst, hier einen Eintrag zu ergaenzen. Die
Lesearbeit selbst steckt in format.py und ist fuer alle dieselbe.
"""

from __future__ import annotations

from .format import Bestandszeile, Emittentenformat, Leseproblem, lies_bestandsdatei

# iShares (BlackRock) liefert die deutsche Fassung mit Semikolon und
# Dezimalkomma, die internationale mit Komma und Punkt. Beide Ueberschriften
# stehen deshalb nebeneinander; erkannt wird ueber den Inhalt, nicht ueber den
# Dateinamen.
ISHARES = Emittentenformat(
    schluessel="ishares",
    name="iShares (BlackRock)",
    trennzeichen=",",
    dezimaltrennzeichen=".",
    tausendertrennzeichen=",",
    spalten={
        "bezeichnung": ("Name", "Emittententicker", "Issuer Ticker"),
        "isin": ("ISIN",),
        "gewicht": ("Gewichtung (%)", "Weight (%)", "Gewichtung"),
        "sektor": ("Sektor", "Sector"),
        "anlageklasse": ("Anlageklasse", "Asset Class", "Assetklasse"),
        "land": ("Standort", "Location", "Land"),
        "waehrung": ("Marktwaehrung", "Marktwährung", "Waehrung", "Währung",
                     "Market Currency", "Currency"),
        "wert": ("Marktwert", "Market Value", "Nominalwert"),
    },
)

# Die deutschsprachige Fassung von iShares kommt in zwei Auspraegungen: mit
# Semikolon und mit Komma als Trennzeichen, beide mit deutschem Dezimalkomma.
# Welche geliefert wird, haengt an der abgerufenen Adresse und wechselt - also
# wird sie am Inhalt erkannt, nicht am Dateinamen.
ISHARES_DE = Emittentenformat(
    schluessel="ishares_de",
    name="iShares (BlackRock), deutsche Fassung mit Semikolon",
    trennzeichen=";",
    dezimaltrennzeichen=",",
    tausendertrennzeichen=".",
    spalten=ISHARES.spalten,
)

ISHARES_DE_KOMMA = Emittentenformat(
    schluessel="ishares_de_komma",
    name="iShares (BlackRock), deutsche Fassung mit Komma",
    trennzeichen=",",
    dezimaltrennzeichen=",",
    tausendertrennzeichen=".",
    spalten=ISHARES.spalten,
)

# Xtrackers (DWS).
XTRACKERS = Emittentenformat(
    schluessel="xtrackers",
    name="Xtrackers (DWS)",
    trennzeichen=";",
    dezimaltrennzeichen=",",
    tausendertrennzeichen=".",
    spalten={
        "bezeichnung": ("Name", "Bezeichnung", "Security Name", "Instrument"),
        "isin": ("ISIN",),
        "gewicht": ("Gewichtung", "Weighting", "Weight", "Gewicht (%)", "Weight (%)"),
        "sektor": ("Sektor", "Sector", "Branche"),
        "anlageklasse": ("Anlageklasse", "Asset Class", "Assetklasse"),
        "land": ("Land", "Country", "Domicile"),
        "waehrung": ("Waehrung", "Währung", "Currency"),
        "wert": ("Marktwert", "Market Value", "Nominal"),
    },
)

AMUNDI = Emittentenformat(
    schluessel="amundi",
    name="Amundi",
    trennzeichen=";",
    dezimaltrennzeichen=",",
    tausendertrennzeichen=".",
    spalten={
        "bezeichnung": ("Name", "Instrument", "Bezeichnung", "Libelle"),
        "isin": ("ISIN", "Code ISIN"),
        "gewicht": ("Gewicht", "Weight", "Poids", "Gewichtung (%)", "Weight (%)"),
        "sektor": ("Sektor", "Sector", "Secteur"),
        "anlageklasse": ("Anlageklasse", "Asset Class", "Classe d'actifs"),
        "land": ("Land", "Country", "Pays"),
        "waehrung": ("Waehrung", "Währung", "Currency", "Devise"),
        "wert": ("Marktwert", "Market Value", "Valorisation"),
    },
)

SPDR = Emittentenformat(
    schluessel="spdr",
    name="SPDR (State Street)",
    trennzeichen=",",
    dezimaltrennzeichen=".",
    tausendertrennzeichen=",",
    spalten={
        "bezeichnung": ("Name", "Security Name"),
        "isin": ("ISIN", "Identifier"),
        "gewicht": ("Weight", "Weight (%)", "Percent of Fund"),
        "sektor": ("Sector",),
        "anlageklasse": ("Asset Class",),
        "land": ("Country", "Location"),
        "waehrung": ("Local Currency", "Currency"),
        "wert": ("Market Value", "Shares Held"),
    },
)

FORMATE: dict[str, Emittentenformat] = {
    f.schluessel: f
    for f in (ISHARES, ISHARES_DE, ISHARES_DE_KOMMA, XTRACKERS, AMUNDI, SPDR)
}


def format_fuer(emittent: str) -> Emittentenformat:
    schluessel = (emittent or "").strip().lower()
    if schluessel not in FORMATE:
        raise Leseproblem(
            f"Fuer den Emittenten {emittent!r} ist kein Format hinterlegt. "
            f"Bekannt: {', '.join(sorted(FORMATE))}. Ein neues Haus wird in "
            "abruf/emittenten/__init__.py ergaenzt."
        )
    return FORMATE[schluessel]


def lies(inhalt: bytes | str, emittent: str) -> list[Bestandszeile]:
    """Liest eine Bestandsdatei fuer ein bekanntes Haus.

    Bei iShares wird die deutsche und die internationale Fassung probiert:
    welche geliefert wird, haengt an der abgerufenen URL und wechselt.
    """
    if emittent.strip().lower() == "ishares":
        for kandidat in (ISHARES, ISHARES_DE, ISHARES_DE_KOMMA):
            try:
                return lies_bestandsdatei(inhalt, kandidat)
            except Leseproblem:
                continue
        raise Leseproblem(
            "Bestandsdatei von iShares liess sich in keiner der bekannten "
            "Fassungen lesen (international, deutsch mit Semikolon, deutsch "
            "mit Komma). Format vermutlich geaendert."
        )
    return lies_bestandsdatei(inhalt, format_fuer(emittent))


__all__ = [
    "AMUNDI",
    "FORMATE",
    "ISHARES",
    "ISHARES_DE",
    "ISHARES_DE_KOMMA",
    "SPDR",
    "XTRACKERS",
    "Bestandszeile",
    "Emittentenformat",
    "Leseproblem",
    "format_fuer",
    "lies",
    "lies_bestandsdatei",
]
