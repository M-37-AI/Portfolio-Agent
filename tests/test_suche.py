"""Von einem getippten Namen zu dem, was schon bekannt ist.

Geprueft wird vor allem, was eine Namenssuche unbrauchbar machen wuerde: ein
Treffer, der geraten ist, und eine Auswahl aus zwei gleich guten Namen, die
niemand getroffen hat.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import pytest

from portfolio_agent.zuordnung.suche import Fund, eindeutig, finde

KANDIDATEN = [
    {"name": "Rocket Lab", "herkunft": "wertpapier", "isin": "US7731211089",
     "art": "aktie", "firmen_id": "rocket_lab"},
    {"name": "ROCKET LAB CORP", "herkunft": "firma", "firmen_id": "rocket_lab"},
    {"name": "Global Water USD (Dist)", "herkunft": "wertpapier",
     "isin": "IE00B1TXK627", "art": "fonds"},
    {"name": "American Water Works", "herkunft": "firma", "firmen_id": "american_water"},
    {"name": "Essential Utilities Inc", "herkunft": "firma", "firmen_id": "essential"},
    {"name": "IBM", "herkunft": "wertpapier", "isin": "US4592001014",
     "art": "aktie", "firmen_id": "ibm"},
]


class TestFinden:
    def test_die_stammform_traegt_ueber_schreibweisen(self):
        """"Rocket Lab Corp", "ROCKET LAB CORPORATION" und "rocket lab" sind einer."""
        for begriff in ("Rocket Lab", "rocket lab corp", "ROCKET LAB CORPORATION"):
            treffer = finde(begriff, KANDIDATEN)
            assert treffer and treffer[0].firmen_id == "rocket_lab", begriff

    def test_ein_tippanfang_findet_etwas_ohne_treffer_zu_behaupten(self):
        """"wat" soll Vorschlaege bringen, aber keinen Treffer."""
        treffer = finde("wat", KANDIDATEN)
        assert len(treffer) >= 2
        assert all(t.guete == 2 for t in treffer)
        assert eindeutig(treffer) is None

    def test_was_nicht_bekannt_ist_ergibt_nichts(self):
        """Eine aehnlich klingende Firma zu nehmen waere schlimmer als ein
        leeres Feld - die Rechnung saehe danach genauso aus und waere falsch."""
        assert finde("Nestlé", KANDIDATEN) == []

    def test_das_papier_gewinnt_gegen_die_blosse_firma(self):
        """An der ISIN haengen Beta und, bei einem Fonds, der Bestand."""
        treffer = finde("Rocket Lab", KANDIDATEN)
        assert len(treffer) == 1
        assert treffer[0].isin == "US7731211089"

    def test_ein_fonds_bringt_seine_art_mit(self):
        treffer = finde("Global Water", KANDIDATEN)
        assert treffer[0].art == "fonds"

    def test_genaue_treffer_stehen_vorn(self):
        treffer = finde("IBM", KANDIDATEN)
        assert treffer[0].name == "IBM"
        assert treffer[0].genau

    def test_zu_kurze_eingaben_ergeben_nichts(self):
        """Zwei Buchstaben treffen alles und sagen nichts."""
        assert finde("i", KANDIDATEN) == []
        assert finde("", KANDIDATEN) == []

    def test_die_zahl_der_treffer_ist_gedeckelt(self):
        viele = [{"name": f"Wasser {i} AG", "herkunft": "firma"} for i in range(40)]
        assert len(finde("wasser", viele, hoechstzahl=5)) == 5


class TestEindeutig:
    def test_ein_treffer_ist_eindeutig(self):
        assert eindeutig([Fund("IBM", "firma", guete=0)]).name == "IBM"

    def test_ein_genauer_unter_mehreren_ist_eindeutig(self):
        treffer = [Fund("Rocket Lab", "firma", guete=0),
                   Fund("Rocket Lab USA", "firma", guete=1)]
        assert eindeutig(treffer).name == "Rocket Lab"

    def test_zwei_gleich_gute_sind_es_nicht(self):
        """Eine davon zu nehmen waere geraten. Dann lieber eine Rueckfrage."""
        treffer = [Fund("Wasser Nord", "firma", guete=1),
                   Fund("Wasser Süd", "firma", guete=1)]
        assert eindeutig(treffer) is None

    def test_zwei_genaue_sind_es_auch_nicht(self):
        treffer = [Fund("Alpha", "firma", guete=0), Fund("Alpha", "wertpapier", guete=0)]
        assert eindeutig(treffer) is None

    def test_ohne_treffer_gibt_es_keinen(self):
        assert eindeutig([]) is None


@pytest.mark.parametrize("begriff, erwartet", [
    ("global water", "Global Water USD (Dist)"),
    ("american water works", "American Water Works"),
    ("ibm", "IBM"),
])
def test_echte_namen_aus_dem_depot(begriff, erwartet):
    """Die Beispiele stammen aus dem Bestand, nicht aus der Vorstellung davon."""
    assert eindeutig(finde(begriff, KANDIDATEN)).name == erwartet
