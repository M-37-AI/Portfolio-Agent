"""Dummy-Modus: Betraege verfremdet, Anteile echt. Laeuft ohne Datenbank."""

import pytest

from portfolio_agent.dummy import eingabe_zurueck, faktor, text_verfremden, verfremde

F = 2.5


def test_betraege_und_stueck_werden_skaliert():
    d = {"gesamtwert_eur": 100.0, "positionen": [{"stueck": 4, "wert_eur": 40.0, "kurs": 10.0, "gewicht": 0.4}]}
    v = verfremde(d, F)
    assert v["gesamtwert_eur"] == 250.0
    p = v["positionen"][0]
    assert p["stueck"] == 10.0 and p["wert_eur"] == 100.0
    # Kurs und Gewicht bleiben - und Stueck mal Kurs ergibt weiter den Wert
    assert p["kurs"] == 10.0 and p["gewicht"] == 0.4
    assert p["stueck"] * p["kurs"] == p["wert_eur"]


def test_das_original_bleibt_unberuehrt():
    d = {"wert_eur": 1.0}
    verfremde(d, F)
    assert d == {"wert_eur": 1.0}


def test_allgemeine_namen_nur_auf_ihrer_route():
    punkte = {"punkte": [{"wert": 100.0, "fluss": 10.0, "index": 120.0}]}
    assert verfremde(punkte, F, "/api/zeitachse")["punkte"][0] == {"wert": 250.0, "fluss": 25.0, "index": 120.0}
    # Anderswo ist "wert" etwas anderes, etwa ein Umsatz einer Firma
    assert verfremde(punkte, F, "/api/finanzen/X")["punkte"][0]["wert"] == 100.0


def test_der_sparerpauschbetrag_bleibt_gesetzlich():
    d = {"sparerpauschbetrag": {"gesamt_eur": 1000.0, "genutzt_eur": 100.0, "offen_eur": 900.0}}
    s = verfremde(d, F)["sparerpauschbetrag"]
    assert s == {"gesamt_eur": 1000.0, "genutzt_eur": 250.0, "offen_eur": 750.0}


def test_betraege_im_text():
    assert text_verfremden("Effektives Gewicht 12,50 % (1.234,56 EUR).", F) == "Effektives Gewicht 12,50 % (3.086,40 EUR)."
    assert text_verfremden("Der Unterschied entspricht 2.000,00 €", F) == "Der Unterschied entspricht 5.000,00 €"
    # Gesetzliches und Namen bleiben
    assert text_verfremden("1.000,00 EUR Sparerpauschbetrag offen", F) == "1.000,00 EUR Sparerpauschbetrag offen"
    assert verfremde({"a": "NASDAQ100 EUR (Acc)", "aussage": "liegt unter 100,00 EUR"}, F) == \
        {"a": "NASDAQ100 EUR (Acc)", "aussage": "liegt unter 100,00 EUR"}


def test_eingaben_werden_zurueckgerechnet():
    assert eingabe_zurueck({"betrag_eur": 250.0}, F) == {"betrag_eur": 100.0}


def test_der_faktor_ist_fest_und_weit_weg_von_eins(monkeypatch):
    monkeypatch.delenv("PORTFOLIO_AGENT_DUMMY_FAKTOR", raising=False)
    monkeypatch.setenv("PORTFOLIO_AGENT_DATENBANK_URL", "postgresql:///beispiel")
    a, b = faktor(), faktor()
    assert a == b and 1.6 <= a <= 3.4
    monkeypatch.setenv("PORTFOLIO_AGENT_DUMMY_FAKTOR", "2,0")
    assert faktor() == 2.0


@pytest.mark.parametrize("weg", ["/api/uebersicht", "/api/steuerlage"])
def test_die_middleware_verfremdet_json(monkeypatch, weg):
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient

    from portfolio_agent.dummy import DummyMiddleware

    monkeypatch.setenv("PORTFOLIO_AGENT_DUMMY_FAKTOR", "2")
    gesehen = {}

    async def antwort(anfrage):
        gesehen["stueck"] = anfrage.query_params.get("stueck")
        return JSONResponse({"wert_eur": 10.0, "quote": 0.5})

    app = DummyMiddleware(Starlette(routes=[Route(weg, antwort)]))
    r = TestClient(app).get(weg + "?stueck=4")
    assert r.json() == {"wert_eur": 20.0, "quote": 0.5}
    assert float(gesehen["stueck"]) == 2.0


def test_befund_zum_pauschbetrag_bleibt_gesetzlich():
    befund = {"titel": "1.000,00 EUR Sparerpauschbetrag offen", "text": "Von 1.000,00 EUR sind 1.000,00 EUR offen."}
    regel = {"name": "Sparerpauschbetrag nutzen", "ist": "1.000,00 EUR offen"}
    assert verfremde({"befunde": [befund], "regeln": [regel]}, F) == {"befunde": [befund], "regeln": [regel]}
