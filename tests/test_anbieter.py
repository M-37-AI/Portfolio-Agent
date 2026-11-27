"""Anbieterstufen - die Wertung, die von Hand kommt.

Geprueft wird das Nachschlagen, nicht die Einteilung selbst: welche Stufe
ein Verlag hat, steht in der Tabelle und gehoert dem, der sie pflegt.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

from portfolio_agent.nachrichten.anbieter import (
    STANDARDSTUFE, STUFEN, VORSCHLAG, rang, stufe, unbekannte)

TABELLE = {"GuruFocus": "automat", "Reuters": "verlag", "PR Newswire": "primaer"}


def test_wer_eingetragen_ist_bekommt_seine_stufe():
    assert stufe("GuruFocus", TABELLE) == "automat"
    assert stufe("PR Newswire", TABELLE) == "primaer"


def test_wer_nicht_eingetragen_ist_gilt_als_verlag():
    """Ein unbekannter Absender ist kein schlechter.

    Stillschweigend abzuwerten, was noch niemand angesehen hat, waere ein
    Filter, den niemand beschlossen hat.
    """
    assert stufe("Ein neuer Verlag", TABELLE) == STANDARDSTUFE == "verlag"
    assert stufe(None, TABELLE) == "verlag"
    assert stufe("Irgendwer", None) == "verlag"


def test_schreibweisen_treffen_sich():
    """Google News schreibt Verlagsnamen nicht immer gleich."""
    assert stufe("finanzen.net", {"Finanzen.net": "automat"}) == "automat"
    assert stufe("FINANZEN NET", {"Finanzen.net": "automat"}) == "automat"


def test_die_primaerquelle_vertritt_eine_geschichte_besser_als_der_automat():
    assert rang("PR Newswire", TABELLE) > rang("Reuters", TABELLE) > rang("GuruFocus", TABELLE)


def test_die_arbeitsliste_zeigt_haeufigstes_zuerst():
    offen = unbekannte({"GuruFocus": 40, "Neu A": 3, "Neu B": 9}, TABELLE)
    assert offen == [("Neu B", 9), ("Neu A", 3)]


def test_der_vorschlag_nennt_nur_gueltige_stufen():
    """Sonst scheitert erst das Einfuegen an der Pruefbedingung der Tabelle."""
    assert all(s in STUFEN for s, _ in VORSCHLAG.values())


def test_jeder_vorschlag_bringt_seinen_grund_mit():
    """Eine Wertung ohne Begruendung laesst sich nicht widersprechen."""
    assert all(grund.strip() for _, grund in VORSCHLAG.values())
