"""Ein Land, eine Schreibweise.

Zwei Quellen nennen dasselbe Land verschieden: der Broker liefert das
zweistellige Kuerzel nach ISO 3166 ("US", "NL"), die Bestandsdateien der
Emittenten schreiben aus ("Vereinigte Staaten", "Niederlande"). Nebeneinander
in einer Achse ergibt das zwei Zeilen fuer ein Land - im echten Depot standen
"US" mit 66,49 % und "Vereinigte Staaten" mit 18,50 % untereinander, und die
Antwort auf "wieviel USA halte ich" war keine von beiden.

**Warum das hier zusammengefuehrt werden darf und Sektoren nicht.** Bei
Sektoren waere es eine Wertung: dass "IT" und "Computer & Netzwerk" dasselbe
meinen, ist eine Behauptung ueber zwei Einteilungen, die niemand aufeinander
geeicht hat. Ein Land dagegen ist keine Einteilung, sondern ein Gegenstand:
"US" und "Vereinigte Staaten" sind nicht zwei Auffassungen, sondern zwei
Schreibweisen fuer denselben Staat. Das laesst sich nachschlagen statt
entscheiden - und deshalb steht hier eine Tabelle und kein Verfahren.

**Was nicht in der Tabelle steht, bleibt stehen.** Ein unbekanntes Kuerzel
wird nicht erraten und nicht verworfen; es erscheint unveraendert. Eine Zeile
"XY" in der Laenderachse ist eine Aufforderung, die Tabelle zu ergaenzen -
ein stillschweigend nach "Sonstige" geraeumtes Land waere keine.

Das Modul kennt keine Datenbank und keinen Zustand.
"""

from __future__ import annotations

import re

#: ISO 3166-1 alpha-2 auf den deutschen Namen. Aufgenommen ist, was in einem
#: Depot aus deutschen Retail-ETFs vorkommt - nicht die ganze Welt: eine
#: Tabelle mit 249 Eintraegen, von denen 30 je benutzt werden, ist Pflege ohne
#: Gegenwert. Was fehlt, faellt beim Lesen auf und wird ergaenzt.
ISO_ZU_NAME: dict[str, str] = {
    "AE": "Vereinigte Arabische Emirate",
    "AR": "Argentinien",
    "AT": "Österreich",
    "AU": "Australien",
    "BE": "Belgien",
    "BM": "Bermuda",
    "BR": "Brasilien",
    "CA": "Kanada",
    "CH": "Schweiz",
    "CL": "Chile",
    "CN": "China",
    "CO": "Kolumbien",
    "CY": "Zypern",
    "CZ": "Tschechien",
    "DE": "Deutschland",
    "DK": "Dänemark",
    "EE": "Estland",
    "EG": "Ägypten",
    "ES": "Spanien",
    "FI": "Finnland",
    "FR": "Frankreich",
    "GB": "Vereinigtes Königreich",
    "GR": "Griechenland",
    "HK": "Hongkong",
    "HU": "Ungarn",
    "ID": "Indonesien",
    "IE": "Irland",
    "IL": "Israel",
    "IN": "Indien",
    "IS": "Island",
    "IT": "Italien",
    "JE": "Jersey",
    "JP": "Japan",
    "KR": "Südkorea",
    "KY": "Kaimaninseln",
    "LU": "Luxemburg",
    "MO": "Macau",
    "MX": "Mexiko",
    "MY": "Malaysia",
    "NL": "Niederlande",
    "NO": "Norwegen",
    "NZ": "Neuseeland",
    "PA": "Panama",
    "PE": "Peru",
    "PH": "Philippinen",
    "PL": "Polen",
    "PT": "Portugal",
    "QA": "Katar",
    "RO": "Rumänien",
    "SA": "Saudi-Arabien",
    "SE": "Schweden",
    "SG": "Singapur",
    "SI": "Slowenien",
    "TH": "Thailand",
    "TR": "Türkei",
    "TW": "Taiwan",
    "US": "Vereinigte Staaten",
    "VG": "Britische Jungferninseln",
    "VN": "Vietnam",
    "ZA": "Südafrika",
}

#: Schreibweisen, die auf denselben Namen fuehren. Links steht, was in den
#: Daten vorkommt, rechts der Name aus ``ISO_ZU_NAME``. Der Broker und die
#: Emittenten schreiben Korea, Grossbritannien und die USA jeweils anders.
NAME_ZU_NAME: dict[str, str] = {
    "USA": "Vereinigte Staaten",
    "VEREINIGTE STAATEN VON AMERIKA": "Vereinigte Staaten",
    "UK": "Vereinigtes Königreich",
    "GROSSBRITANNIEN": "Vereinigtes Königreich",
    "GROSSBRITANNIEN UND NORDIRLAND": "Vereinigtes Königreich",
    "KOREA": "Südkorea",
    "KOREA SUED": "Südkorea",
    "REPUBLIK KOREA": "Südkorea",
    "HONG KONG": "Hongkong",
    "TSCHECHISCHE REPUBLIK": "Tschechien",
    "NIEDERLANDE ANTILLEN": "Niederlande",
    "KAIMANINSELN": "Kaimaninseln",
    "CAYMAN ISLANDS": "Kaimaninseln",
    "BRITISCHE JUNGFERNINSELN": "Britische Jungferninseln",
    "VIRGIN ISLANDS BRITISH": "Britische Jungferninseln",
}

#: Angaben, die kein Land bezeichnen. iShares schreibt "-", wo nichts bekannt
#: ist. Beides wird nicht zu einem Land gemacht - es ist keins.
#:
#: Geprueft wird gegen den bereits normalisierten Schluessel, in dem nur noch
#: Grossbuchstaben und Leerzeichen stehen: aus "N/A" ist dort "N A" geworden.
#: Wer hier "N/A" hineinschreibt, traegt einen Eintrag ein, der nie trifft.
OHNE_LAND = frozenset({"", "N A", "NA", "UNBEKANNT", "EUROPAEISCHE UNION"})

_UMLAUTE = str.maketrans({"Ä": "AE", "Ö": "OE", "Ü": "UE", "ß": "SS"})


def _schluessel(text: str) -> str:
    ohne = text.strip().upper().translate(_UMLAUTE)
    return re.sub(r"[^A-Z ]+", " ", ohne).strip()


def deutscher_name(land: str | None) -> str | None:
    """Bringt eine Landesangabe auf eine Schreibweise.

    Zweistellige Kuerzel werden nachgeschlagen, ausgeschriebene Namen ueber
    ihre Varianten vereinheitlicht. Was nicht in der Tabelle steht, kommt
    unveraendert zurueck - erraten wird nichts, und weggeraeumt auch nichts.

    Eine Angabe ohne einen einzigen Buchstaben ist dagegen kein Land, sondern
    eine leere Zelle in Verkleidung: "-", "--", "0". Sie ergibt None.

    >>> deutscher_name("US"), deutscher_name("Vereinigte Staaten")
    ('Vereinigte Staaten', 'Vereinigte Staaten')
    >>> deutscher_name("-") is None
    True
    """
    if land is None:
        return None
    roh = land.strip()
    if _schluessel(roh) in OHNE_LAND:
        return None
    # Die Variantentabelle zuerst: "UK" ist zwei Buchstaben lang und trotzdem
    # kein ISO-Kuerzel (das waere "GB"). Andersherum gefragt bliebe es "UK"
    # stehen und die Laenderachse haette wieder zwei Zeilen fuer ein Land.
    schluessel = _schluessel(roh)
    if schluessel in NAME_ZU_NAME:
        return NAME_ZU_NAME[schluessel]
    if len(roh) == 2 and roh.isalpha():
        return ISO_ZU_NAME.get(roh.upper(), roh.upper())
    return roh
