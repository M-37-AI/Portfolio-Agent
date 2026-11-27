"""Die Hülle der Oberfläche: Seitenleiste, Kopfleiste, Darstellungswahl.

Sie ist nur Markup und ein paar Zeilen Skript - aber wenn sie bricht, ist das
Blatt leer, und zwar lautlos. Ein Bereich ohne Knopf ist unerreichbar, ein
Knopf ohne Bereich tut nichts, und beides sieht man erst im Browser.

Seit Fassung 2.0 steht die Seite nicht mehr in einer Datei: ``seite.html`` ist
der Einstieg, Farben, Gestalt und Skript liegen unter ``static/app/``. Geprüft
wird deshalb das "Blatt" - alles, was der Browser zusammen zu sehen bekommt.

Ohne Netz, ohne Datenbank: gelesen werden die Dateien.
"""

from __future__ import annotations

import re

import pytest

from portfolio_agent.oberflaeche.app import SEITE, STATISCH

BEREICHE = ["depot", "durchschau", "risiko", "lage", "steuer",
            "einschaetzungen", "betrieb"]

APP = STATISCH / "app"
TOKENS = APP / "tokens.css"


def _dateien() -> list:
    """Einstieg zuerst, dann Gestalt, dann Skript - die Reihenfolge des Browsers."""
    return [SEITE, *sorted(APP.glob("*.css")), *sorted(APP.glob("*.js"))]


@pytest.fixture(scope="module")
def blatt() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in _dateien())


@pytest.fixture(scope="module")
def tokens() -> str:
    return TOKENS.read_text(encoding="utf-8")


def _block(text: str, anfang: str) -> str:
    """Inhalt des Blocks hinter ``anfang`` bis zur passenden Klammer.

    Zaehlt Klammern statt Einrueckung - die Formatierung der CSS-Datei ist
    nicht Sache dieses Tests.
    """
    start = text.index("{", text.index(anfang)) + 1
    tiefe = 1
    for i in range(start, len(text)):
        if text[i] == "{":
            tiefe += 1
        elif text[i] == "}":
            tiefe -= 1
            if tiefe == 0:
                return text[start:i]
    raise AssertionError(f"Block hinter {anfang!r} schliesst nicht")


def _marken(block: str) -> set[str]:
    return set(re.findall(r"(--[a-z0-9-]+)\s*:", block))


class TestDateien:
    def test_einstieg_gestalt_und_skript_sind_da(self):
        """Fehlt eine, liefert der Server eine Seite ohne Farbe oder ohne
        Leben - und meldet trotzdem 200."""
        assert SEITE.is_file()
        assert TOKENS.is_file()
        assert (APP / "app.css").is_file()
        assert (APP / "app.js").is_file()

    def test_der_einstieg_bindet_sie_ein(self):
        seite = SEITE.read_text(encoding="utf-8")
        for name in ("tokens.css", "app.css", "app.js"):
            assert f"/static/app/{name}" in seite, name

    def test_d3_kommt_vom_eigenen_server(self):
        """Kein CDN: das Dashboard laeuft lokal und soll ohne Netz zeichnen."""
        seite = SEITE.read_text(encoding="utf-8")
        assert "/static/vendor/d3.v7.9.0.min.js" in seite
        assert (STATISCH / "vendor" / "LICENSE-d3.txt").is_file()


class TestSeitenleiste:
    @pytest.mark.parametrize("bereich", BEREICHE)
    def test_zu_jedem_bereich_gibt_es_einen_knopf(self, blatt, bereich):
        assert f'<section id="{bereich}"' in blatt
        assert f'data-ziel="{bereich}"' in blatt

    def test_es_gibt_keinen_knopf_ins_leere(self, blatt):
        """Ein Knopf ohne Abschnitt blendet alles aus und zeigt nichts an."""
        ziele = set(re.findall(r'data-ziel="([a-z]+)"', blatt))
        abschnitte = set(re.findall(r'<section id="([a-z]+)"', blatt))
        assert ziele == abschnitte == set(BEREICHE)

    def test_genau_ein_bereich_ist_vorgewaehlt(self, blatt):
        """In der Leiste selbst - anderswo auf der Seite steht dasselbe
        Merkmal an anderen Schaltern."""
        leiste = blatt[blatt.index('<nav id="reiter"'):blatt.index("</nav>")]
        assert leiste.count('aria-selected="true"') == 1

    def test_jeder_knopf_traegt_sein_zeichen(self, blatt):
        """Gleich aussehende Zeilen sind eine Liste; mit Zeichen sind sie ein
        Inhaltsverzeichnis, in dem man den Ort wiederfindet."""
        leiste = blatt[blatt.index('<nav id="reiter"'):blatt.index("</nav>")]
        # Bereiche plus Links auf eigene Seiten (Einrichtung), jeder mit Zeichen
        assert leiste.count("<svg") == len(BEREICHE) + leiste.count("class=\"navlink\"")

    def test_die_leiste_heisst_noch_reiter(self, blatt):
        """Das Skript findet sie über diese Kennung. Wer sie umbenennt, macht
        die Bereiche unerreichbar."""
        assert 'id="reiter"' in blatt
        assert 'getElementById("reiter")' in blatt


class TestDarstellung:
    """Dunkel ist seit 2.0 die Vorgabe, Hell die Ausnahme - umgekehrt zu vorher."""

    @pytest.mark.parametrize("wahl", ["system", "hell", "dunkel"])
    def test_alle_drei_zustaende_haben_einen_knopf(self, blatt, wahl):
        assert f'data-thema="{wahl}"' in blatt

    def test_dunkel_ist_die_vorgabe(self, tokens):
        assert _marken(_block(tokens, ":root {"))

    def test_hell_folgt_dem_system_ausser_dunkel_ist_erzwungen(self, tokens):
        assert "@media (prefers-color-scheme: light)" in tokens
        assert ':root:not([data-thema="dunkel"])' in tokens

    def test_hell_laesst_sich_erzwingen(self, tokens):
        assert ':root[data-thema="hell"]' in tokens

    def test_der_erzwungene_modus_setzt_dieselben_marken(self, tokens):
        """Sonst faellt beim Umschalten irgendwo eine Farbe heraus, und zwar
        die, an die niemand gedacht hat."""
        aus_system = _marken(_block(tokens, ':root:not([data-thema="dunkel"])'))
        erzwungen = _marken(_block(tokens, ':root[data-thema="hell"]'))
        assert aus_system and aus_system == erzwungen

    def test_hell_ueberschreibt_nur_was_dunkel_kennt(self, tokens):
        """Eine Marke, die nur im hellen Block steht, fehlt im dunklen - dort
        faellt sie dann auf den Vorgabewert des Browsers."""
        dunkel = _marken(_block(tokens, ":root {"))
        hell = _marken(_block(tokens, ':root[data-thema="hell"]'))
        assert hell - dunkel == set()


class TestKopfleiste:
    def test_der_bereichsname_steht_nur_noch_einmal(self, blatt):
        """Er stand dreimal in derselben Ecke: Marke, Menue, Ueberschrift.
        Geblieben ist der Eintrag im Menue."""
        assert 'id="bereichstitel"' not in blatt

    @pytest.mark.parametrize("bereich", BEREICHE)
    def test_der_reiter_des_browsers_nennt_den_bereich(self, blatt, bereich):
        """Wer zwei Fenster offen hat, soll sie auseinanderhalten koennen."""
        namen = blatt[blatt.index("const BEREICHSNAME = {"):]
        assert f"{bereich}:" in namen[:namen.index("}")]
        assert "document.title = " in blatt

    def test_die_bedienteile_sind_geblieben(self, blatt):
        """Abruf und Diskretionsschalter standen vorher im Kopf und stehen
        weiter dort - die Huelle hat nichts davon verschluckt."""
        for kennung in ("abruf-knopf", "diskret", "stand"):
            assert f'id="{kennung}"' in blatt


class TestVerdrahtung:
    """Skript und Markup muessen dieselben Namen tragen.

    ``getElementById`` auf einen Namen, den es nicht gibt, wirft keinen
    Fehler - es gibt ``null`` zurueck, und die naechste Zeile bricht ab. Auf
    dem Blatt bleibt dann ein Kasten leer, und in der Konsole steht etwas
    ueber ``null``, nicht ueber den Namen.
    """

    def test_jeder_angesprochene_knoten_ist_da(self, blatt):
        gesucht = set(re.findall(r'getElementById\("([^"]+)"\)', blatt))
        vorhanden = set(re.findall(r'\bid="([^"]+)"', blatt))
        assert gesucht - vorhanden == set()
        assert len(gesucht) > 50, "Der Abgleich greift nicht mehr - Schreibweise geaendert?"


class TestSchnittstellen:
    """Was die Seite ruft, muss der Server bedienen."""

    def test_jede_gerufene_adresse_ist_eine_route(self, blatt):
        from portfolio_agent.oberflaeche.app import erzeuge_app

        wege = {route.path for route in erzeuge_app().routes}
        gerufen = set(re.findall(r'["`](/api/[a-z_/]+)[?"`]', blatt))
        # Adressen mit Platzhalter ruft die Seite zusammengesetzt - /api/position/
        # steht dort als Anfang, in der Route als /api/position/{isin}.
        offen = {weg for weg in gerufen
                 if weg not in wege and not any(w.startswith(weg) for w in wege)}
        assert offen == set()

    def test_die_seite_ruft_was_sie_vorher_rief(self, blatt):
        """Funktionsgleichheit mit main: jede Adresse, die die erste Fassung
        rief, ruft auch diese. Fehlt eine, fehlt ein Bereich."""
        gerufen = set(re.findall(r'["`](/api/[a-z_/]+)[?"`$]', blatt))
        erwartet = {
            "/api/uebersicht", "/api/positionen", "/api/durchschau",
            "/api/kennzahlen", "/api/zeitachse", "/api/abweichung", "/api/ziel",
            "/api/steuerlage", "/api/teilverkauf", "/api/dokumente",
            "/api/prognosen", "/api/prognose/pruefen", "/api/analyse",
            "/api/simulation", "/api/wertpapiersuche", "/api/kommentar",
            "/api/kommentar/erstellen", "/api/briefing", "/api/briefing/erstellen",
            "/api/einstellungen", "/api/protokoll", "/api/stammdatenlage",
            "/api/nachrichten", "/api/nachrichten/abruf", "/api/abruf",
            "/api/finanzen",
        }
        # Zusammengesetzte Adressen (/api/durchschau/ + firma, /api/finanzen/ + isin)
        # stehen mit Schraegstrich am Ende im Skript.
        gefunden = {g.rstrip("/") for g in gerufen}
        assert erwartet - gefunden == set()


class TestPositionen:
    """Die Positionstabelle - sie macht den Rangbalken vollstaendig.

    Ein Bild, das sechs Positionen zeigt und elf als "Rest" zusammenfasst,
    beantwortet die Frage nach der Verteilung gerade nicht. Geprüft wird
    deshalb, dass nichts im Code eine Zahl setzt, ab der abgeschnitten wird.
    """

    def test_die_tabelle_ist_da(self, blatt):
        assert 'id="positionstabelle"' in blatt

    def test_jedes_papier_bekommt_eine_zeile(self, blatt):
        skript = "\n".join(p.read_text(encoding="utf-8")
                           for p in sorted(APP.glob("*.js")))
        stelle = skript.index('getElementById("positionstabelle")')
        # Die Funktion, die die Tabelle fuellt: von ihrem Anfang bis zur naechsten.
        anfang = max(skript.rfind("\nfunction ", 0, stelle),
                     skript.rfind("\nasync function ", 0, stelle))
        ende = min(i for i in (skript.find("\nfunction ", stelle),
                               skript.find("\nasync function ", stelle),
                               len(skript)) if i != -1)
        assert "slice(" not in skript[anfang:ende]
