"""Prueflauf der Ereignisarten. Laeuft ohne Datenbank und ohne Netz.

Eine Ereignisart, die niemand abbildet, wird stillschweigend zu 'sonstiges'
und faellt aus jeder Stueckzahl heraus. Beim Umschreiben der Tabelle auf
Grossschreibung ist genau das passiert: SAVINGS_PLAN_INVOICE_CREATED fiel weg,
und mit ihm 32 Kaeufe und der Einstand eines ganzen Fonds.
"""

from __future__ import annotations

import pytest

from portfolio_agent.abruf.trade_republic import _ARTEN, _MIT_DETAIL, _OHNE_BUCHUNG

# Ereignisarten, die im echten Depot vorkommen. Jede muss abgebildet sein.
BELEGTE_ARTEN = [
    "TRADING_TRADE_EXECUTED",
    "TRADING_SAVINGSPLAN_EXECUTED",
    "SAVINGS_PLAN_EXECUTED",
    "SAVINGS_PLAN_INVOICE_CREATED",
    "ORDER_EXECUTED",
    "TRADE_INVOICE",
    "SSP_CORPORATE_ACTION_CASH",
    "SSP_TAX_CORRECTION",
    "INTEREST_PAYOUT",
    "BANK_TRANSACTION_INCOMING",
    "PAYMENT_INBOUND",
]


@pytest.mark.parametrize("art", BELEGTE_ARTEN)
def test_belegte_ereignisarten_sind_abgebildet(art: str) -> None:
    assert art in _ARTEN, f"{art} fällt auf 'sonstiges' und verliert seine Stückzahl"


@pytest.mark.parametrize("art", BELEGTE_ARTEN)
def test_ereignisarten_stehen_in_grossschreibung(art: str) -> None:
    """Die Schnittstelle liefert sie gross; klein geschrieben greift nichts."""
    assert art == art.upper()


def test_alle_schluessel_sind_grossgeschrieben() -> None:
    klein = [a for a in _ARTEN if a != a.upper()]
    assert not klein, f"greifen nie, weil der Abruf gross vergleicht: {klein}"


def test_kaufarten_laden_ihr_detail_nach() -> None:
    """Ohne Detail gibt es keine Stueckzahl und damit keine FIFO-Lage."""
    for art in BELEGTE_ARTEN:
        if _ARTEN.get(art) == "kauf":
            assert "kauf" in _MIT_DETAIL


def test_fehlgeschlagene_ausfuehrung_ist_keine_buchung() -> None:
    assert "TRADING_SAVINGSPLAN_EXECUTION_FAILED" in _OHNE_BUCHUNG
    assert "TRADING_SAVINGSPLAN_EXECUTION_FAILED" not in _ARTEN
