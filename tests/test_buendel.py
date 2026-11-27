"""Dieselbe Geschichte einmal zaehlen - an echten Schlagzeilen eines Tages.

Die Beispiele stammen aus dem 10. September 2026, an dem die IBM-NASA-
Mondmeldung fuenfzehnmal im Feed stand. Geprueft wird beides: dass die
fuenfzehn zusammenfinden, und dass sie nicht die Quantenrechner-Meldung
desselben Tages mitnehmen, nur weil in beiden "IBM" steht.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from portfolio_agent.nachrichten.buendel import (
    anker, buendel, buendel_je_firma, eigene_kuerzel)

STUNDE = timedelta(hours=1)
START = datetime(2026, 9, 10, 9, 0, tzinfo=timezone.utc)


def meldung(kennung: str, schlagzeile: str, stunden: float = 0.0,
            firmen_id: str = "ibm") -> dict:
    return {"nachricht_id": kennung, "schlagzeile": schlagzeile,
            "veroeffentlicht_am": START + stunden * STUNDE, "firmen_id": firmen_id}


MOND = [
    meldung("m1", "IBM, NASA launch AI model to help map ice, craters on Moon", 0),
    meldung("m2", "NASA and IBM Launch Open-Source AI Model for Future Moon Explorations", 0.5),
    meldung("m3", "IBM and NASA release an open-source lunar foundation model", 1),
    meldung("m4", "NASA, IBM Launch AI Foundation Model for Lunar Science", 1.5),
    meldung("m5", "NASA And IBM Made An AI Model For Exploring The Moon", 2),
]
HUB = [
    meldung("h1", "IBM, Lockheed Martin establish Swiss quantum innovation hub", 0.2),
    meldung("h2", "IBM and Lockheed Martin Establish Quantum Innovation Hub at ETH Zurich", 0.7),
    meldung("h3", "IBM (IBM), Lockheed Martin (LMT) announce Swiss Quantum Innovation Hub", 1.2),
]


def kennungen(buendel_liste, kennung):
    """Die Kennungen des Buendels, in dem eine bestimmte Meldung liegt."""
    for b in buendel_liste:
        if kennung in b.kennungen:
            return set(b.kennungen)
    raise AssertionError(f"{kennung} liegt in keinem Buendel")


def test_funfzehn_fassungen_einer_meldung_werden_eine():
    ergebnis = buendel(MOND, "IBM")
    assert len(ergebnis) == 1
    assert ergebnis[0].anzahl == 5


def test_zwei_geschichten_desselben_tages_bleiben_zwei():
    """Beide nennen IBM. Der gemeinsame Firmenname darf nichts verbinden.

    Sonst haette die Firma jeden Tag genau eine Nachricht, und die waere
    die Summe aller.
    """
    ergebnis = buendel(MOND + HUB, "IBM")
    assert kennungen(ergebnis, "m1") == {"m1", "m2", "m3", "m4", "m5"}
    assert kennungen(ergebnis, "h1") == {"h1", "h2", "h3"}


def test_die_kette_reisst_nicht_alles_zusammen():
    """Ein Artikel, der beide Geschichten erwaehnt, darf sie nicht verschmelzen.

    "IBM, NASA Use AI To Hunt For Lunar Ice, While Lockheed Martin Expands
    Quantum Push" stand so im Feed. Wuerde jedes Mitglied mit jedem
    verglichen, zoege dieser eine Satz die Mondmeldung und den Quantenhub in
    einen Topf. Verglichen wird deshalb nur gegen den Vertreter.
    """
    beide = meldung("x1", "IBM, NASA Use AI To Hunt For Lunar Ice, "
                          "While Lockheed Martin Expands Quantum Push", 2.5)
    ergebnis = buendel(MOND + HUB + [beide], "IBM")
    assert kennungen(ergebnis, "h1") == {"h1", "h2", "h3"}


def test_wer_zuerst_berichtet_hat_vertritt():
    ergebnis = buendel(MOND, "IBM")
    assert ergebnis[0].vertreter == "m1"


def test_die_wichtigkeit_darf_den_vertreter_bestimmen():
    """Eine Meldung mit Volltext vertritt besser als eine ohne."""
    mit_text = dict(MOND[2], volltext="Der ganze Text der Pressemitteilung.")
    liste = [MOND[0], MOND[1], mit_text]
    ergebnis = buendel(liste, "IBM", wichtigkeit=lambda m: bool(m.get("volltext")))
    assert ergebnis[0].vertreter == "m3"


def test_drei_tage_spaeter_ist_eine_neue_meldung():
    """Gleiche Worte, anderes Ereignis - das Zeitfenster trennt beides."""
    spaet = meldung("s1", "IBM, NASA launch AI model to help map ice, craters on Moon", 24 * 3)
    ergebnis = buendel([MOND[0], spaet], "IBM")
    assert len(ergebnis) == 2


def test_jede_zusammenlegung_nennt_ihren_grund():
    """Eine falsche Buendelung waere sonst nur als fehlende Meldung sichtbar."""
    ergebnis = buendel(MOND, "IBM")
    assert len(ergebnis[0].begruendungen) == 4
    assert all(g for g in ergebnis[0].begruendungen)


def test_der_vertreter_steht_in_den_kennungen():
    for b in buendel(MOND + HUB, "IBM"):
        assert b.vertreter in b.kennungen


def test_keine_meldung_geht_verloren():
    ergebnis = buendel(MOND + HUB, "IBM")
    alle = {k for b in ergebnis for k in b.kennungen}
    assert alle == {m["nachricht_id"] for m in MOND + HUB}


class TestAnker:
    def test_kuerzel_und_zahlen_ueberstehen_die_uebersetzung(self):
        assert anker("IBM and NASA meet at ETH Zurich", "IBM") == {"NASA", "ETH", "Zurich"}

    def test_ein_eigenname_zaehlt_auch_ausgeschrieben(self):
        """"Lockheed" steht in der deutschen wie in der englischen Meldung so
        da - anders als "Quantencomputer" und "quantum computer"."""
        deutsch = anker("IBM und Lockheed Martin gruenden Hub in der Schweiz", "IBM")
        englisch = anker("IBM, Lockheed Martin establish Swiss quantum hub", "IBM")
        assert {"Lockheed", "Martin"} <= deutsch & englisch

    def test_zahlen_verlieren_ihre_trennzeichen(self):
        """"2,36 Mrd." und "$2.36 billion" sind dieselbe Zahl."""
        assert "236" in anker("Auftragsbestand von 2,36 Mrd. USD", None)
        assert "236" in anker("A $2.36 Billion Backlog", None)

    def test_der_eigene_name_ist_kein_anker(self):
        """Er steht in jeder Meldung zu dieser Firma und verbaende deshalb alles."""
        assert "IBM" not in anker("IBM and NASA release model", "IBM")

    def test_das_eigene_kuerzel_ist_kein_anker(self):
        """Das Kuerzel RKLB stand ueber der Solarzellen-Meldung und ueber der
        Betrachtung zum Auftragsbestand und verband beide zu einer Geschichte,
        die es nicht gab. Es ist der Name in kurz, nicht ein Merkmal.
        """
        zeilen = [{"schlagzeile": "Backlog Strength Lift Rocket Lab (RKLB)"},
                  {"schlagzeile": "RKLB Stock Jumps as Rocket Lab Debuts Solar Cell"}]
        assert eigene_kuerzel(zeilen) == {"RKLB"}

    def test_der_boersenplatz_vor_dem_kuerzel_stoert_nicht(self):
        zeilen = [{"schlagzeile": "Rigetti Computing (NASDAQ: RGTI) officer plans sale"}]
        assert eigene_kuerzel(zeilen) == {"RGTI"}

    def test_zwei_geschichten_trennt_das_eigene_kuerzel_nicht_mehr(self):
        """Zusammen mit dem Zeitfenster ist das der Fall aus den echten Daten."""
        zeilen = [meldung("r1", "Backlog Strength and Space Demand Lift Rocket Lab (RKLB)", 0, "rl"),
                  meldung("r2", "RKLB Stock Jumps as Rocket Lab Debuts New Solar Cell", 1, "rl")]
        assert len(buendel(zeilen, "Rocket Lab")) == 2


class TestUeberMehrereFirmen:
    def test_gebuendelt_wird_nur_innerhalb_einer_firma(self):
        """Zwei Depotwerte mit derselben Nachricht bleiben zwei Meldungen.

        Ob eine Meldung zu einer Firma gehoert, entscheidet die Zuordnung.
        Diese Funktion darf das nicht nachtraeglich zusammenfassen.
        """
        gleich_lautend = [
            meldung("a", "Quantum Innovation Hub at ETH Zurich announced", 0, "ibm"),
            meldung("b", "Quantum Innovation Hub at ETH Zurich announced", 0, "sealsq"),
        ]
        ergebnis = buendel_je_firma(gleich_lautend, {"ibm": "IBM", "sealsq": "SEALSQ"})
        assert len(ergebnis) == 2

    def test_ohne_firmenkennung_wird_nichts_erfunden(self):
        ohne = [meldung("a", "Irgendeine Meldung", 0, None)]
        ohne[0]["firmen_id"] = None
        assert len(buendel_je_firma(ohne, {})) == 1
