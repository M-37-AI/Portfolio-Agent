"""Welche XBRL-Konzepte welche Kennzahl tragen.

US-Firmen berichten nach US-GAAP, auslaendische Einreicher (Formular 20-F)
meist nach IFRS. Beide Taxonomien nennen dieselbe Sache verschieden, und
innerhalb von US-GAAP gibt es fuer den Umsatz allein drei gebraeuchliche
Konzepte. Je Kennzahl steht hier die Reihenfolge, in der gesucht wird; das
erste Konzept mit Werten gewinnt, und welches es war, wird mitgeschrieben.

Nur was hier steht, wird gelesen. Eine Bilanz hat Hunderte Positionen; eine
Tabelle mit Hunderten Zeilen liest niemand.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Kennzahl:
    schluessel: str
    name: str
    #: "dauer" fuer Fluss- (Umsatz je Quartal), "stichtag" fuer Bestandsgroessen
    #: (Kasse am Bilanzstichtag). Die Unterscheidung entscheidet, ob ein
    #: viertes Quartal aus dem Jahr abgeleitet werden darf - bei einem
    #: Bestand gibt es nichts abzuleiten, er ist, was er am Stichtag ist.
    art: str
    us_gaap: tuple[str, ...]
    ifrs: tuple[str, ...]
    #: "geld", "je_aktie" oder "stueck" - bestimmt die Darstellung.
    einheit: str = "geld"


KENNZAHLEN: tuple[Kennzahl, ...] = (
    Kennzahl("umsatz", "Umsatz", "dauer",
             ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
              "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"),
             ("Revenue", "RevenueFromContractsWithCustomers")),
    Kennzahl("bruttogewinn", "Bruttogewinn", "dauer",
             ("GrossProfit",), ("GrossProfit",)),
    Kennzahl("operatives_ergebnis", "Operatives Ergebnis", "dauer",
             ("OperatingIncomeLoss",), ("ProfitLossFromOperatingActivities",)),
    Kennzahl("nettoergebnis", "Nettoergebnis", "dauer",
             ("NetIncomeLoss", "ProfitLoss"),
             ("ProfitLossAttributableToOwnersOfParent", "ProfitLoss")),
    Kennzahl("gewinn_je_aktie", "Gewinn je Aktie (verwässert)", "dauer",
             ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"),
             ("DilutedEarningsLossPerShare", "BasicAndDilutedEarningsLossPerShare"),
             einheit="je_aktie"),
    Kennzahl("operativer_cashflow", "Operativer Cashflow", "dauer",
             ("NetCashProvidedByUsedInOperatingActivities",
              "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
             ("CashFlowsFromUsedInOperatingActivities",)),
    Kennzahl("forschung_entwicklung", "Forschung & Entwicklung", "dauer",
             ("ResearchAndDevelopmentExpense",
              "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
             ("ResearchAndDevelopmentExpense",)),
    Kennzahl("kasse", "Kasse", "stichtag",
             ("CashAndCashEquivalentsAtCarryingValue",
              "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
             ("CashAndCashEquivalents",)),
    Kennzahl("bilanzsumme", "Bilanzsumme", "stichtag", ("Assets",), ("Assets",)),
    Kennzahl("verbindlichkeiten", "Verbindlichkeiten", "stichtag",
             ("Liabilities",), ("Liabilities",)),
    Kennzahl("eigenkapital", "Eigenkapital", "stichtag",
             ("StockholdersEquity",
              "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
             ("EquityAttributableToOwnersOfParent", "Equity")),
    Kennzahl("aktien_verwaessert", "Aktien (verwässert, gewichtet)", "dauer",
             ("WeightedAverageNumberOfDilutedSharesOutstanding",),
             ("WeightedAverageNumberOfDilutedSharesOutstanding",
              "AdjustedWeightedAverageShares"),
             einheit="stueck"),
)

JE_SCHLUESSEL: dict[str, Kennzahl] = {k.schluessel: k for k in KENNZAHLEN}
