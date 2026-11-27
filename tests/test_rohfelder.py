"""Was in eine RohPosition ausgepackt wird, muss hineinpassen.

Der Abruf baut die Position aus zwei Woerterbuechern: ``_fondsmerkmale`` und
``_klassifikation``, beide mit ``**`` ausgepackt. Ein Schluessel, den die
Datenklasse nicht kennt, faellt damit erst beim echten Abruf auf - und der ist
der einzige Teil des Projekts, der ohne Broker-Sitzung nicht laeuft. Genau so
ist am 11.9.2026 ein 'sitzland' hineingeraten, das dort nichts zu suchen hat:
der Abruf lief durch, holte die Nachrichten, und scheiterte an der Zeile, auf
die alles Weitere wartet.

Diese Pruefung kostet nichts und faengt die ganze Klasse von Fehlern ab.

Ohne Netz, ohne Datenbank: die Woerterbuecher werden mit leeren und mit
gefuellten Rohdaten gebildet.
"""

from __future__ import annotations

from dataclasses import fields

import pytest

from portfolio_agent.abruf.quelle import RohPosition, RohStammdaten
from portfolio_agent.abruf.trade_republic import (
    _fondsmerkmale, _klassifikation, _sitzland)

#: Eine Antwort des Brokers, wie sie mit allem kommt, was er kennt.
VOLL = {
    "shortName": "ViaSat", "name": "ViaSat Inc", "currency": "EUR",
    "typeId": "stock", "wkn": "884890", "intlSymbol": "VSAT",
    "homeSymbol": "VS1", "originCountry": "US",
    "company": {"countryOfOrigin": "US", "description": "Satellitenfunk"},
    "marketCap": {"value": "1000", "currencyId": "EUR"},
    "tags": [{"type": "sector", "name": "Computer & Netzwerk"},
             {"type": "country", "name": "USA"},
             {"type": "index", "id": "sp500", "name": "S&P 500"}],
    "fundInfo": {"method": "physisch", "index": "MSCI World",
                 "issuer": "iShares", "ter": "0.002"},
}


def felder(klasse) -> set[str]:
    return {f.name for f in fields(klasse)}


@pytest.mark.parametrize("roh", [{}, VOLL], ids=["leer", "voll"])
@pytest.mark.parametrize("bauer", [_klassifikation, _fondsmerkmale],
                         ids=["klassifikation", "fondsmerkmale"])
def test_jeder_schluessel_passt_in_die_rohposition(bauer, roh):
    ueberzaehlig = set(bauer(roh)) - felder(RohPosition)
    assert not ueberzaehlig, (
        f"{bauer.__name__} liefert {sorted(ueberzaehlig)} - die RohPosition "
        "kennt das nicht, und der Abruf bricht damit erst am Broker ab.")


def test_die_beiden_woerterbuecher_ueberschneiden_sich_nicht():
    """Sonst gewinnt beim Auspacken das zweite, und niemand sieht es."""
    assert not set(_klassifikation(VOLL)) & set(_fondsmerkmale(VOLL))


def test_die_klassifikation_passt_auch_in_die_stammdaten():
    """Dieselben Schluessel werden dort einzeln uebernommen."""
    assert not set(_klassifikation(VOLL)) - felder(RohStammdaten)


class TestSitzland:
    """Es steht neben dem Land und beantwortet eine andere Frage: nicht wo die
    Firma sitzt, sondern wo das Papier begeben wurde."""

    def test_es_kommt_aus_der_firma(self):
        assert _sitzland({"company": {"countryOfOrigin": " us "}}) == "US"

    def test_ersatzweise_aus_dem_herkunftsland(self):
        assert _sitzland({"originCountry": "ch"}) == "CH"

    def test_ohne_angabe_bleibt_es_leer(self):
        assert _sitzland({}) is None
        assert _sitzland({"company": {}, "originCountry": ""}) is None

    def test_es_steckt_nicht_mehr_in_der_klassifikation(self):
        """Dort ausgepackt wuerde es die RohPosition sprengen."""
        assert "sitzland" not in _klassifikation(VOLL)
