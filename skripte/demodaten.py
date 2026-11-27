"""Demodaten fuer den Seed.

Die Fondsbestaende sind bewusst unvollstaendig: sie enthalten nur die groessten
Positionen. Genau so sieht die Lage aus, wenn ein Parser die Datei nur zum Teil
gelesen hat oder ein Emittent nur die Top-Positionen veroeffentlicht - und genau
dann muss die Durchschau ausweisen, was sie nicht aufloesen konnte, statt die
Quoten auf 100 % hochzurechnen.

Die Schreibweisen sind absichtlich uneinheitlich. Sie sind der Grund, warum die
Zuordnung existiert.
"""

from __future__ import annotations

FIRMEN: list[tuple[str, str, list[str], str | None, str | None, str | None]] = [
    # firmen_id, Name, ISINs, Sektor, Land, Waehrung
    ("nvidia", "NVIDIA Corporation", ["US67066G1040"], "Technologie", "US", "USD"),
    ("microsoft", "Microsoft Corporation", ["US5949181045"], "Technologie", "US", "USD"),
    ("apple", "Apple Inc.", ["US0378331005"], "Technologie", "US", "USD"),
    ("amazon", "Amazon.com Inc.", ["US0231351067"], "Zyklischer Konsum", "US", "USD"),
    ("meta", "Meta Platforms Inc.", ["US30303M1027"], "Kommunikation", "US", "USD"),
    # Zwei ISINs, eine Firma. Der Kernfall des Projekts.
    ("alphabet", "Alphabet Inc.", ["US02079K3059", "US02079K1079"],
     "Kommunikation", "US", "USD"),
    ("broadcom", "Broadcom Inc.", ["US11135F1012"], "Technologie", "US", "USD"),
    ("tesla", "Tesla Inc.", ["US88160R1014"], "Zyklischer Konsum", "US", "USD"),
    ("jpmorgan", "JPMorgan Chase & Co.", ["US46625H1005"], "Finanzen", "US", "USD"),
    ("lilly", "Eli Lilly and Company", ["US5324571083"], "Gesundheit", "US", "USD"),
    ("berkshire", "Berkshire Hathaway Inc.", ["US0846707026", "US0846701086"],
     "Finanzen", "US", "USD"),
    ("visa", "Visa Inc.", ["US92826C8394"], "Finanzen", "US", "USD"),
    ("netflix", "Netflix Inc.", ["US64110L1061"], "Kommunikation", "US", "USD"),
    ("costco", "Costco Wholesale Corporation", ["US22160K1051"], "Basiskonsum", "US", "USD"),
    ("amd", "Advanced Micro Devices Inc.", ["US0079031078"], "Technologie", "US", "USD"),
    ("asml", "ASML Holding NV", ["NL0010273215"], "Technologie", "NL", "EUR"),
    ("nestle", "Nestlé S.A.", ["CH0038863350"], "Basiskonsum", "CH", "CHF"),
    ("roche", "Roche Holding AG", ["CH0012032048"], "Gesundheit", "CH", "CHF"),
    ("novo", "Novo Nordisk A/S", ["DK0062498333"], "Gesundheit", "DK", "DKK"),
    ("lvmh", "LVMH", ["FR0000121014"], "Zyklischer Konsum", "FR", "EUR"),
    ("sap", "SAP SE", ["DE0007164600"], "Technologie", "DE", "EUR"),
    # Bewusst ohne Klassifikation, damit die Verdichtung zeigt, dass sie fehlt.
    ("siemens", "Siemens AG", ["DE0007236101"], None, None, None),
]

ALIASSE = [
    ("LVMH Moet Hennessy Louis Vuitton SE", "lvmh"),
    ("Alphabet Inc Class A", "alphabet"),
    ("Alphabet Inc Class C", "alphabet"),
]

WERTPAPIERE = [
    # isin, Name, Art, Waehrung, Replikation, Index, Teilfreistellung, Emittent, firmen_id
    ("IE00B4L5Y983", "iShares Core MSCI World UCITS ETF", "fonds", "EUR",
     "sampling", "MSCI World", "aktienfonds", "ishares", None),
    ("IE00B5BMR087", "iShares Core S&P 500 UCITS ETF", "fonds", "EUR",
     "physisch", "S&P 500", "aktienfonds", "ishares", None),
    ("LU0274208692", "Xtrackers MSCI World Swap UCITS ETF 1C", "fonds", "EUR",
     "swap", "MSCI World", "aktienfonds", "xtrackers", None),
    ("LU1681038243", "Amundi Nasdaq-100 UCITS ETF", "fonds", "EUR",
     "physisch", "Nasdaq-100", "aktienfonds", "amundi", None),
    ("US67066G1040", "NVIDIA Corporation", "aktie", "USD",
     None, None, "keine", None, "nvidia"),
    ("US02079K3059", "Alphabet Inc. Class A", "aktie", "USD",
     None, None, "keine", None, "alphabet"),
    ("DE0007236101", "Siemens AG", "aktie", "EUR",
     None, None, "keine", None, "siemens"),
]

# isin, Rohtext, Stueck, Kurs, Waehrung, Wert in EUR
BESTAND = [
    ("IE00B4L5Y983", "iShares Core MSCI World UCITS ETF", "112.5", "106.67", "EUR", "12000.00"),
    ("IE00B5BMR087", "iShares Core S&P 500 UCITS ETF", "134.0", "59.70", "EUR", "8000.00"),
    ("LU0274208692", "Xtrackers MSCI World Swap UCITS ETF 1C", "48.0", "104.17", "EUR", "5000.00"),
    ("LU1681038243", "Amundi Nasdaq-100 UCITS ETF", "36.0", "111.11", "EUR", "4000.00"),
    ("US67066G1040", "NVIDIA CORP", "20.0", "150.00", "USD", "3000.00"),
    ("US02079K3059", "ALPHABET INC CLASS A", "10.0", "200.00", "USD", "2000.00"),
    ("DE0007236101", "SIEMENS AG NA O.N.", "6.0", "166.67", "EUR", "1000.00"),
]

# Fondsbestaende: (Rohtext, ISIN oder None, Gewicht als Anteil).
# Die Schreibweisen entsprechen dem, was Emittenten tatsaechlich liefern.
FONDSBESTAENDE: dict[str, list[tuple[str, str | None, str]]] = {
    "IE00B4L5Y983": [
        ("NVIDIA CORP", "US67066G1040", "0.0520"),
        ("MICROSOFT CORP", "US5949181045", "0.0450"),
        ("APPLE INC", "US0378331005", "0.0430"),
        ("AMAZON COM INC", "US0231351067", "0.0260"),
        ("META PLATFORMS INC CLASS A", "US30303M1027", "0.0180"),
        ("BROADCOM INC", "US11135F1012", "0.0150"),
        ("ALPHABET INC CLASS A", "US02079K3059", "0.0150"),
        ("ALPHABET INC CLASS C", "US02079K1079", "0.0130"),
        ("TESLA INC", "US88160R1014", "0.0120"),
        ("JPMORGAN CHASE & CO", "US46625H1005", "0.0110"),
        ("ELI LILLY", "US5324571083", "0.0090"),
        ("BERKSHIRE HATHAWAY INC CLASS B", "US0846701086", "0.0080"),
        ("VISA INC CLASS A", "US92826C8394", "0.0070"),
        ("NETFLIX INC", "US64110L1061", "0.0070"),
        ("ASML HOLDING NV", "NL0010273215", "0.0050"),
        ("NESTLE SA REG SHS", "CH0038863350", "0.0040"),
        ("SAP", "DE0007164600", "0.0030"),
        ("ROCHE HOLDING PAR AG GENUSSSCHEIN", "CH0012032048", "0.0030"),
        ("NOVO NORDISK CLASS B", "DK0062498333", "0.0030"),
        ("LVMH MOET HENNESSY LOUIS VUITTON SE", "FR0000121014", "0.0025"),
        # Keine Firmen - und genau deshalb im eigenen Topf.
        ("USD CASH", None, "0.0005"),
        ("MSCI WORLD INDEX FUTURE SEP 25", None, "0.0003"),
    ],
    "IE00B5BMR087": [
        ("NVIDIA CORPORATION", "US67066G1040", "0.0650"),
        ("MICROSOFT CORPORATION", "US5949181045", "0.0560"),
        ("APPLE INC.", "US0378331005", "0.0540"),
        ("AMAZON.COM, INC.", "US0231351067", "0.0320"),
        ("META PLATFORMS, INC. CLASS A", "US30303M1027", "0.0230"),
        ("BROADCOM INC.", "US11135F1012", "0.0190"),
        ("ALPHABET INC. CLASS A", "US02079K3059", "0.0190"),
        ("ALPHABET INC. CLASS C", "US02079K1079", "0.0160"),
        ("TESLA, INC.", "US88160R1014", "0.0150"),
        ("JPMORGAN CHASE & CO.", "US46625H1005", "0.0140"),
        ("ELI LILLY AND COMPANY", "US5324571083", "0.0110"),
        ("BERKSHIRE HATHAWAY INC. CLASS B", "US0846701086", "0.0100"),
        ("VISA INC. CLASS A", "US92826C8394", "0.0090"),
        ("NET OTHER ASSETS/(LIABILITIES)", None, "0.0002"),
    ],
    "LU1681038243": [
        # Amundi liefert bei einigen Titeln keine ISIN mit - dann muss der Name
        # tragen.
        ("NVIDIA CORP", None, "0.0880"),
        ("MICROSOFT CORP", None, "0.0780"),
        ("APPLE INC", None, "0.0750"),
        ("AMAZON.COM INC", None, "0.0550"),
        ("BROADCOM INC", None, "0.0500"),
        ("META PLATFORMS INC-CLASS A", None, "0.0350"),
        ("TESLA INC", None, "0.0290"),
        ("NETFLIX INC", None, "0.0290"),
        ("ALPHABET INC-CL A", None, "0.0260"),
        ("ALPHABET INC-CL C", None, "0.0250"),
        ("COSTCO WHOLESALE CORP", None, "0.0240"),
        # Tippfehler des Emittenten: wird unscharf getroffen und als unsicher
        # markiert, nicht stillschweigend uebernommen.
        ("ADVANCE MICRO DEVICES INC", None, "0.0150"),
        # Firma nicht im Index hinterlegt: erscheint als nicht aufgeloest.
        ("ARM HOLDINGS PLC ADR", None, "0.0120"),
        ("EUR CASH", None, "0.0010"),
    ],
    # Fuer LU0274208692 (swapbasiert) liegt bewusst nichts vor: der
    # Traegerkorb waere die falsche Quelle, und die Indexzusammensetzung
    # ist nicht beschafft.
}

ZIELALLOKATION = [
    ("sektor", "Technologie", "0.35"),
    ("sektor", "Gesundheit", "0.12"),
    ("sektor", "Finanzen", "0.12"),
    ("sektor", "Kommunikation", "0.10"),
    ("sektor", "Zyklischer Konsum", "0.10"),
    ("sektor", "Basiskonsum", "0.08"),
    ("sektor", "Industrie", "0.08"),
    ("sektor", "Energie", "0.05"),
]


# --- Historie fuer Stufe 3 --------------------------------------------------
# Ohne Kaufhistorie gibt es keine FIFO-Lage, und ohne Kurse zum Jahreswechsel
# keine Vorabpauschale. Der Seed liefert beides, damit die Steuerlage nicht nur
# laeuft, sondern etwas zu rechnen hat.

# transaktion_id, isin, datum, art, stueck, kurs, betrag, gebuehren, steuern
TRANSAKTIONEN = [
    ("demo-k1", "US67066G1040", "2023-03-15", "kauf",      "10",    "80.00",   "-800.00",  "1.00", "0"),
    ("demo-k2", "US67066G1040", "2024-11-20", "kauf",       "6",   "120.00",   "-720.00",  "1.00", "0"),
    ("demo-k3", "US67066G1040", "2025-05-02", "kauf",       "4",   "180.00",   "-720.00",  "1.00", "0"),
    ("demo-k4", "IE00B4L5Y983", "2024-01-10", "kauf",   "112.5",    "88.00",  "-9900.00",  "1.00", "0"),
    ("demo-k5", "IE00B5BMR087", "2024-02-15", "kauf",   "134.0",    "48.50",  "-6499.00",  "1.00", "0"),
    ("demo-k6", "LU1681038243", "2025-03-03", "kauf",    "36.0",    "95.00",  "-3420.00",  "1.00", "0"),
    ("demo-k7", "LU0274208692", "2024-06-11", "kauf",    "48.0",    "88.00",  "-4224.00",  "1.00", "0"),
    ("demo-k8", "US02079K3059", "2025-09-08", "kauf",    "10.0",   "165.00",  "-1650.00",  "1.00", "0"),
    ("demo-k9", "DE0007236101", "2026-02-20", "kauf",     "6.0",   "150.00",   "-900.00",  "1.00", "0"),
    ("demo-d1", "US67066G1040", "2026-06-05", "dividende", None,       None,     "12.40",     "0", "3.27"),
    ("demo-d2", "US02079K3059", "2026-06-18", "dividende", None,       None,      "8.10",     "0", "2.14"),
]

# Kurse zum Jahreswechsel - Grundlage der Vorabpauschale.
JAHRESKURSE = [
    ("IE00B4L5Y983", "2025-01-02", "94.20"), ("IE00B4L5Y983", "2025-12-30", "104.80"),
    ("IE00B5BMR087", "2025-01-02", "52.10"), ("IE00B5BMR087", "2025-12-30", "58.40"),
    ("LU1681038243", "2025-03-03", "95.00"), ("LU1681038243", "2025-12-30", "108.20"),
    ("LU0274208692", "2025-01-02", "92.40"), ("LU0274208692", "2025-12-30", "101.60"),
]

# Bestand zum Jahresende 2025 - fuer die Stueckzahl der Vorabpauschale.
BESTAND_JAHRESENDE = [
    ("IE00B4L5Y983", "112.5", "104.80", "11790.00"),
    ("IE00B5BMR087", "134.0",  "58.40",  "7825.60"),
    ("LU1681038243",  "36.0", "108.20",  "3895.20"),
    ("LU0274208692",  "48.0", "101.60",  "4876.80"),
    ("US67066G1040",  "20.0", "138.00",  "2760.00"),
    ("US02079K3059",  "10.0", "172.00",  "1720.00"),
]

# Stand aus der Jahressteuerbescheinigung. Wird nicht geschaetzt, sondern
# gemeldet - deshalb steht er in einer eigenen Tabelle.
STEUERABZUEGE = [("freistellung_genutzt", "312.40", "2026-09-01")]
VERLUSTTOEPFE = [("aktien", "450.00", "2026-09-01"), ("sonstige", "120.00", "2026-09-01")]

# TER aus dem Basisinformationsblatt. Der Xtrackers-Fonds bleibt bewusst ohne
# Angabe, damit sichtbar wird, dass fehlende Kosten ausgewiesen und nicht
# angenommen werden.
FONDSKOSTEN = [
    ("IE00B4L5Y983", "0.0020", "0.0001"),
    ("IE00B5BMR087", "0.0007", "0.0001"),
    ("LU1681038243", "0.0022", "0.0002"),
]
