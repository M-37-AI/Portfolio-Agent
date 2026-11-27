"""Echte Schreibweisen, wie Emittenten sie in Bestandsdateien liefern.

Die Sammlung ist der Grund, warum die Zuordnung existiert. Sie wird hier
zusammengehalten, damit Zuordnungs- und Durchschautests dieselben Faelle sehen.
"""

from __future__ import annotations

from portfolio_agent.zuordnung import Firma, FirmenIndex

FIRMEN = [
    Firma("alphabet", "Alphabet Inc.", frozenset({"US02079K3059", "US02079K1079"})),
    Firma("nvidia", "NVIDIA Corporation", frozenset({"US67066G1040"})),
    Firma("microsoft", "Microsoft Corporation", frozenset({"US5949181045"})),
    Firma("apple", "Apple Inc.", frozenset({"US0378331005"})),
    Firma("berkshire", "Berkshire Hathaway Inc.",
          frozenset({"US0846707026", "US0846701086"})),
    Firma("tsmc", "Taiwan Semiconductor Manufacturing Co Ltd",
          frozenset({"TW0002330008", "US8740391003"})),
    Firma("nestle", "Nestlé S.A.", frozenset({"CH0038863350"})),
    Firma("novo", "Novo Nordisk A/S", frozenset({"DK0062498333"})),
    Firma("lvmh", "LVMH", frozenset({"FR0000121014"}),
          aliasse=frozenset({"LVMH Moet Hennessy Louis Vuitton SE"})),
    Firma("roche", "Roche Holding AG", frozenset({"CH0012032048"})),
    Firma("sap", "SAP SE", frozenset({"DE0007164600"})),
    Firma("asml", "ASML Holding NV", frozenset({"NL0010273215"})),
    Firma("samsung", "Samsung Electronics Co Ltd", frozenset({"KR7005930003"})),
    Firma("volkswagen", "Volkswagen AG", frozenset({"DE0007664039", "DE0007664005"})),
    Firma("procter", "Procter & Gamble Co", frozenset({"US7427181091"})),
    Firma("att", "AT&T Inc.", frozenset({"US00206R1023"})),
    Firma("cashamerica", "Cash America International Inc"),
    Firma("optioncare", "Option Care Health Inc", frozenset({"US68404L2016"})),
    Firma("firstcash", "FirstCash Holdings Inc", frozenset({"US33768G1076"})),
]

KLASSIFIKATION = {
    "alphabet": {"sektor": "Technologie", "land": "US", "waehrung": "USD"},
    "nvidia": {"sektor": "Technologie", "land": "US", "waehrung": "USD"},
    "microsoft": {"sektor": "Technologie", "land": "US", "waehrung": "USD"},
    "apple": {"sektor": "Technologie", "land": "US", "waehrung": "USD"},
    "tsmc": {"sektor": "Technologie", "land": "TW", "waehrung": "TWD"},
    "asml": {"sektor": "Technologie", "land": "NL", "waehrung": "EUR"},
    "nestle": {"sektor": "Basiskonsum", "land": "CH", "waehrung": "CHF"},
    "novo": {"sektor": "Gesundheit", "land": "DK", "waehrung": "DKK"},
    "roche": {"sektor": "Gesundheit", "land": "CH", "waehrung": "CHF"},
    "sap": {"sektor": "Technologie", "land": "DE", "waehrung": "EUR"},
    # lvmh, berkshire, samsung bewusst ohne Klassifikation: die Verdichtung
    # muss das ausweisen, statt sie als Null zu buchen.
}


def index() -> FirmenIndex:
    return FirmenIndex(FIRMEN)
