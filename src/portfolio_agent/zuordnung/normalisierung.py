"""Normalisierung von Wertpapierbezeichnungen zur Stammform.

Emittenten schreiben dasselbe Unternehmen unterschiedlich. Solange
"NVIDIA CORP", "Nvidia Corporation" und "NVIDIA" drei Zeichenketten sind, ist
die Durchschau unmoeglich. Dieses Modul erzeugt aus jeder Schreibweise eine
Stammform, auf die sich die Zuordnung stuetzen kann.

Das Modul kennt keine Datenbank und keinen Zustand: gleiche Eingabe, gleiche
Ausgabe. Nur so laesst es sich gegen echte Schreibweisen pruefen.
"""

from __future__ import annotations

import re
import unicodedata

# Schraegstrich-Rechtsformen werden vor dem allgemeinen Zeichenabbau ersetzt,
# weil "A/S" sonst zu den zwei bedeutungslosen Tokens "A" und "S" zerfaellt.
_SCHRAEGSTRICH_FORMEN = {
    "A/S": "AS",
    "K/S": "KS",
    "S/A": "SA",
    "P/F": "PF",
}

_SATZZEICHEN = re.compile(r"[,;:'\"`/\\()\[\]{}<>*+_|~^!?#@$%‐-―‘-‟-]")
_MEHRFACH_LEER = re.compile(r"\s+")

# Rechtsformen. Werden nur am Ende der Bezeichnung entfernt, weil sie dort
# stehen; "Inc" mitten im Namen ist Teil des Namens.
RECHTSFORMEN: frozenset[str] = frozenset(
    {
        # deutschsprachig
        "AG", "SE", "KGAA", "GMBH", "MBH", "KG", "OHG", "GBR", "EG", "EV",
        "AKTIENGESELLSCHAFT", "KOMMANDITGESELLSCHAFT",
        # angelsaechsisch
        "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY",
        "LLC", "LLP", "LP", "PLC", "LTD", "LIMITED", "TRUST", "CIA",
        # romanisch / Benelux / nordisch
        # SACA: franzoesische SA mit Verwaltungsrat ("Drone Volt SACA").
        "NV", "BV", "CV", "SA", "SAS", "SARL", "SCA", "SACA", "SPA", "SRL", "SAB",
        "AB", "ASA", "AS", "OY", "OYJ", "APS", "KS", "PF", "PUBL",
        # asiatisch / uebrige
        "PT", "TBK", "PJSC", "OJSC", "PCL", "BHD", "BERHAD", "SDN", "KK",
        "PLCS", "JSC", "PSC", "QSC", "SAOG", "SAE",
        # Konzernanhaengsel, die keinen Namensbestandteil tragen
        "HLDG", "HLDGS", "HOLDING", "HOLDINGS", "GROUP", "GRP", "GRUPPE",
        "PARTNERS", "GROUP PLC",
    }
)

# Gattungszusaetze: Aktiengattung, Hinterlegungsscheine, Stueckelung.
# Alphabet A und Alphabet C sind zwei ISINs und ein Klumpenrisiko - also muss
# der Gattungszusatz weg, bevor verglichen wird.
_GATTUNG_EINZEL: frozenset[str] = frozenset(
    {
        "ADR", "ADS", "GDR", "GDS", "EDR", "SPON", "SPONS", "SPONSORED",
        "UNSPON", "UNSPONSORED", "REPRESENTING", "REPSTG", "DEPOSITARY",
        "RECEIPT", "RECEIPTS",
        "SHS", "SHARES", "SHARE", "STK", "AKT", "AKTIE", "AKTIEN", "ORD",
        "ORDINARY", "REG", "REGISTERED", "NPV", "PAR", "VALUE",
        "PREF", "PREFERRED", "PFD", "VORZUG", "VORZUGSAKTIEN", "VORZUEGE",
        "STAMM", "STAMMAKTIEN", "INHABER", "NAMENS", "NAMEN", "VINK",
        "VINKULIERT", "VTG", "VOTING", "UNITS", "UNIT", "CLASS", "CL",
        "SER", "SERIES", "NEW", "WI", "RESTRICTED", "FREE", "FLOAT",
        "CDI", "CDIS", "NON", "SUB", "SUBORDINATE", "BEARER", "COMMON",
        "CMN", "STOCK", "GENUSSSCHEIN", "GENUSSSCHEINE", "GENUSSCHEIN",
        "PARTIZIPATIONSSCHEIN", "PARTICIPATION", "CERT", "CERTIFICATE",
        "CERTIFICATES", "SPONSD", "DEFERRED", "NVDR", "SDR",
        # Deutsche Kuerzel aus Broker- und Emittentendateien:
        # ST = Stammaktien, VZ = Vorzuege, INH = Inhaber, NA = Namensaktien,
        # ON = ohne Nennwert.
        "ST", "VZ", "INH", "NA", "NAM", "ON", "STA", "VORZ",
    }
)

# Mehrwortige Gattungszusaetze, laengste zuerst geprueft.
_GATTUNG_PHRASEN: tuple[tuple[str, ...], ...] = tuple(
    sorted(
        (
            ("SPONSORED", "ADR"), ("SPONS", "ADR"), ("SPON", "ADR"),
            ("NON", "VTG"), ("NON", "VOTING"), ("SUB", "VTG"),
            ("SUBORDINATE", "VOTING"), ("REG", "SHS"), ("REGISTERED", "SHARES"),
            ("ORD", "SHS"), ("COMMON", "STOCK"), ("PAR", "VALUE"),
            ("DEPOSITARY", "RECEIPT"), ("WHEN", "ISSUED"),
            ("INHABER", "AKTIEN"), ("NAMENS", "AKTIEN"),
        ),
        key=len,
        reverse=True,
    )
)

# Einzelne nachgestellte Buchstaben sind Gattungsangaben ("Berkshire Hathaway B",
# "Alphabet A"), keine Namensbestandteile.
_GATTUNGSBUCHSTABEN = frozenset({"A", "B", "C", "D", "K", "I"})


def normalisiere(text: str) -> str:
    """Vereinheitlicht Schreibweise, Diakritika und Zeichensetzung."""
    if not text:
        return ""
    # Diakritika fallen weg, damit "Nestle" und "Nestlé" dieselbe Kette sind.
    zerlegt = unicodedata.normalize("NFKD", text)
    ohne_akzente = "".join(z for z in zerlegt if not unicodedata.combining(z))
    gross = ohne_akzente.upper()
    for form, ersatz in _SCHRAEGSTRICH_FORMEN.items():
        gross = gross.replace(form, ersatz)
    # Das kaufmaennische Und wird ausgeschrieben, damit "AT&T" und "AT AND T"
    # zusammenfallen.
    gross = gross.replace("&", " AND ")
    # Punkte verschwinden ersatzlos: "U.S. Bancorp" wird zu "US BANCORP",
    # nicht zu "U S BANCORP".
    gross = gross.replace(".", "")
    gross = _SATZZEICHEN.sub(" ", gross)
    return _MEHRFACH_LEER.sub(" ", gross).strip()


def tokenisiere(text: str) -> list[str]:
    """Zerlegt eine bereits normalisierte Bezeichnung in Tokens."""
    return [t for t in normalisiere(text).split(" ") if t]


def _entferne_phrasen_am_ende(tokens: list[str]) -> tuple[list[str], bool]:
    for phrase in _GATTUNG_PHRASEN:
        laenge = len(phrase)
        if len(tokens) > laenge and tuple(tokens[-laenge:]) == phrase:
            return tokens[:-laenge], True
    return tokens, False


def stammform(text: str) -> str:
    """Reduziert eine Bezeichnung auf ihren Firmenkern.

    Rechtsformen und Gattungszusaetze werden von hinten abgetragen, solange sich
    etwas aendert. Es bleibt mindestens ein Token stehen: eine Firma, die nur aus
    einer Rechtsform besteht, ist als Namenskern immer noch besser als nichts.
    """
    tokens = tokenisiere(text)
    if not tokens:
        return ""

    geaendert = True
    while geaendert and len(tokens) > 1:
        geaendert = False

        tokens, traf = _entferne_phrasen_am_ende(tokens)
        if traf:
            geaendert = True
            continue

        letztes = tokens[-1]
        if letztes in RECHTSFORMEN or letztes in _GATTUNG_EINZEL:
            tokens = tokens[:-1]
            geaendert = True
            continue

        # Nachgestellter Einzelbuchstabe: Gattung. Nur wenn davor noch ein
        # echtes Token steht, sonst waere der Name danach leer.
        if len(letztes) == 1 and letztes in _GATTUNGSBUCHSTABEN and len(tokens) > 1:
            tokens = tokens[:-1]
            geaendert = True
            continue

        # "CLASS A" / "SERIES B" stehen nach der Buchstabentilgung als nacktes
        # "CLASS" da und werden im naechsten Durchlauf abgeraeumt.

    return " ".join(tokens)


def praefixe(stamm: str) -> list[str]:
    """Alle Praefixe einer Stammform, vom laengsten zum kuerzesten.

    Firmennamen wachsen nach rechts - anders als deutsche Substantive, die nach
    links wachsen. Deshalb wird von hinten gekuerzt: aus "LVMH MOET HENNESSY
    LOUIS VUITTON" wird ueber mehrere Stufen "LVMH".
    """
    tokens = stamm.split(" ") if stamm else []
    return [" ".join(tokens[:i]) for i in range(len(tokens), 0, -1)]
