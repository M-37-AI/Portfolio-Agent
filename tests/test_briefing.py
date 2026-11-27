"""Das Briefing - Vorsortierung und Pruefstein.

Der Pruefstein ist ein echter Ausschnitt aus dem Feed: drei Tage, sechs
Firmen, 227 Meldungen, wie sie am 10. September 2026 in der Datenbank
standen. Darin steckt alles, was die Vorsortierung koennen muss - dieselbe
Geschichte in zwei Sprachen, Kurszeilen aus Automatenfedern, drei
Pflichtmeldungen mit Volltext, und eine Meldung, die die Firma nur erwaehnt.

Erfundene Meldungen waeren leichter zu bestehen. Der Sinn eines Pruefsteins
ist aber, dass eine Aenderung an den Mustern sich an etwas misst, das
tatsaechlich vorkam.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from portfolio_agent.kommentar.briefing import (
    ARTEN_IM_PROMPT, FENSTER_HOECHSTENS, INHALT_HOECHSTLAENGE, baue_eingaben,
    baue_prompt, briefingfenster, masszahlen, pruefe_text)

DATEN = Path(__file__).parent / "daten"


@pytest.fixture(scope="module")
def pruefstein() -> dict:
    return json.loads((DATEN / "briefing_pruefstein.json").read_text())


@pytest.fixture(scope="module")
def lage(pruefstein):
    return baue_eingaben(
        pruefstein["meldungen"], pruefstein["gewichte"],
        namen=pruefstein["namen"], stufen=pruefstein["anbieterstufen"],
        stichtag=date(2026, 9, 10), zeitraum_tage=pruefstein["zeitraum_tage"])


class TestVorsortierung:
    def test_aus_zweihundert_meldungen_werden_ein_paar_dutzend_geschichten(self, lage, pruefstein):
        """Das ist der ganze Zweck: das Modell soll lesen, nicht aufraeumen."""
        assert len(lage.eingaben["meldungen"]) <= 30
        assert len(lage.eingaben["meldungen"]) < len(pruefstein["meldungen"]) / 3

    def test_kursgeplauder_steht_nicht_einzeln_im_prompt(self, lage):
        assert lage.eingaben["ausgelassen"]["kurskommentar"] > 0
        assert all(m["art"] in ARTEN_IM_PROMPT for m in lage.eingaben["meldungen"])

    def test_der_prompt_nennt_seinen_ausgangspunkt(self, lage, pruefstein):
        """Ohne die Zahl im Fenster kann das Briefing nicht sagen, wieviel es
        weggelassen hat - und dann steht dort eine geratene Zahl."""
        assert lage.eingaben["im_fenster"]["meldungen"] == len(pruefstein["meldungen"])
        assert lage.eingaben["im_fenster"]["firmen"] == len(pruefstein["namen"])

    def test_was_weggeraeumt_wurde_wird_gezaehlt(self, lage):
        """Ein Filter, dessen Wirkung niemand sieht, ist einer, dem niemand
        widersprechen kann."""
        ausgelassen = lage.eingaben["ausgelassen"]
        assert sum(v for v in ausgelassen.values() if isinstance(v, int)) > 0
        assert ausgelassen["hinweis"]

    def test_pflichtmeldungen_kommen_mit_ihrem_volltext_durch(self, lage):
        """Sie sind das Knappste im Feed und der einzige Grund, warum das
        Briefing mehr sagen kann als die Schlagzeile."""
        mit_inhalt = [m for m in lage.eingaben["meldungen"] if m["inhalt"]]
        assert len(mit_inhalt) == 3
        assert all(m["quelle"] == "sec_edgar" for m in mit_inhalt)

    def test_der_volltext_wird_gekuerzt_aber_nicht_geleert(self, lage):
        for meldung in lage.eingaben["meldungen"]:
            if meldung["inhalt"]:
                assert 0 < len(meldung["inhalt"]) <= INHALT_HOECHSTLAENGE + 6

    def test_dieselbe_geschichte_steht_einmal(self, lage):
        """Und sagt dabei, wie viele Fassungen dahinterstehen."""
        gebuendelt = [m for m in lage.eingaben["meldungen"] if m["weitere_fassungen"]]
        assert gebuendelt
        assert max(m["weitere_fassungen"] for m in gebuendelt) >= 3

    def test_die_reihenfolge_ist_die_rangfolge(self, lage):
        """Erst Ereignisse, dann Einschaetzungen - und innerhalb nach Gewicht."""
        arten = [m["art"] for m in lage.eingaben["meldungen"]]
        assert arten == sorted(arten, key=lambda a: 0 if a == "ereignis" else 1)

    def test_jede_meldung_traegt_ihren_verweis(self, lage):
        """Ohne url kann der Text nicht auf seine Quelle zeigen."""
        assert all(m["url"] for m in lage.eingaben["meldungen"])

    def test_kein_eurobetrag_und_keine_fremde_kennzahl(self, lage):
        """Die Berechtigung ist das Gewicht, sonst nichts aus dem Depot."""
        erlaubt = {"firma", "gewicht", "veroeffentlicht_am", "schlagzeile", "inhalt",
                   "art", "anbieter", "quelle", "url", "weitere_fassungen", "neu",
                   "nur_am_rand_genannt"}
        for meldung in lage.eingaben["meldungen"]:
            assert set(meldung) <= erlaubt
            assert meldung["gewicht"].endswith("%")

    def test_die_firmenliste_des_depots_bleibt_draussen(self, lage, pruefstein):
        """Nur Firmen mit Meldung - die Zusammensetzung ist nicht Teil der Eingabe."""
        genannt = {m["firma"] for m in lage.eingaben["meldungen"]}
        assert genannt <= set(pruefstein["namen"].values())
        assert "gewichte" not in lage.eingaben
        assert "depot_firmen" not in lage.eingaben


class TestGedaechtnis:
    def test_was_gestern_dranstand_ist_heute_eine_fortsetzung(self, pruefstein):
        ohne = baue_eingaben(pruefstein["meldungen"], pruefstein["gewichte"],
                             namen=pruefstein["namen"], stufen=pruefstein["anbieterstufen"])
        gemeldet = set(ohne.kennungen)
        mit = baue_eingaben(pruefstein["meldungen"], pruefstein["gewichte"],
                            namen=pruefstein["namen"], stufen=pruefstein["anbieterstufen"],
                            bereits_gemeldet=gemeldet)
        assert all(m["neu"] for m in ohne.eingaben["meldungen"])

        # Nicht alles im zweiten Lauf ist eine Fortsetzung: was beim ersten Mal
        # der Deckel abgeschnitten hat, kommt jetzt nach oben und ist zu Recht
        # neu. Geprueft wird deshalb, was in beiden Laeufen vorkommt.
        schlagzeilen_vorher = {m["schlagzeile"] for m in ohne.eingaben["meldungen"]}
        wieder_da = [m for m in mit.eingaben["meldungen"]
                     if m["schlagzeile"] in schlagzeilen_vorher]
        assert wieder_da
        assert not any(m["neu"] for m in wieder_da)

    def test_eine_fortsetzung_faellt_nicht_weg(self, pruefstein):
        """Eine Kapitalerhoehung, gestern angekuendigt und heute genehmigt, ist
        dieselbe Geschichte mit neuem Stand - sie wird anders erzaehlt, nicht
        verschwiegen."""
        ohne = baue_eingaben(pruefstein["meldungen"], pruefstein["gewichte"],
                             namen=pruefstein["namen"])
        mit = baue_eingaben(pruefstein["meldungen"], pruefstein["gewichte"],
                            namen=pruefstein["namen"],
                            bereits_gemeldet=set(ohne.kennungen))
        assert len(mit.eingaben["meldungen"]) == len(ohne.eingaben["meldungen"])

    def test_die_kennungen_decken_die_ganzen_buendel_ab(self, lage):
        """Sonst gilt beim naechsten Lauf nur die eine Fassung als berichtet
        und die uebrigen vierzehn kommen als Neuigkeit zurueck."""
        fassungen = sum(m["weitere_fassungen"] for m in lage.eingaben["meldungen"])
        assert len(lage.kennungen) == len(lage.eingaben["meldungen"]) + fassungen


class TestPrompt:
    def test_der_prompt_enthaelt_die_eingabe_und_den_auftrag(self, lage):
        prompt = baue_prompt(lage.eingaben)
        assert "Schreibe das Morgen-Briefing." in prompt
        assert lage.eingaben["meldungen"][0]["schlagzeile"][:30] in prompt

    def test_der_prompt_sagt_dass_das_depot_nicht_vollstaendig_ist(self, lage):
        assert "Zusammensetzung des Depots" in baue_prompt(lage.eingaben)


GUTES_BRIEFING = """### Überblick
Drei Geschichten seit gestern.

### Im Fokus
[IonQ hat die Prognose angehoben]({url}).

### Weitere Meldungen
Sonst nichts von Gewicht.

### Am Rand
Ausgelassen wurden Kurszeilen ohne Nachrichtenwert.
"""


class TestPruefregeln:
    def test_ein_sauberer_text_gibt_keinen_hinweis(self, lage):
        text = GUTES_BRIEFING.format(url=lage.eingaben["meldungen"][0]["url"])
        assert pruefe_text(text, lage.eingaben) == []

    def test_eine_anweisung_faellt_auf(self, lage):
        text = GUTES_BRIEFING.format(url=lage.eingaben["meldungen"][0]["url"])
        hinweise = pruefe_text(text + "\nVerkaufen Sie die Position.", lage.eingaben)
        assert any("Anweisung" in h for h in hinweise)

    def test_ein_fehlender_abschnitt_faellt_auf(self, lage):
        text = "### Überblick\nNur das."
        assert any("Abschnitte fehlen" in h for h in pruefe_text(text, lage.eingaben))

    def test_ein_erfundener_verweis_faellt_auf(self, lage):
        """Der haeufigste Weg, eine Quelle zu erfinden, ist ein plausibler Link."""
        text = GUTES_BRIEFING.format(url="https://example.com/gibt-es-nicht")
        assert any("Verweis" in h for h in pruefe_text(text, lage.eingaben))

    def test_ein_erfundenes_kuerzel_faellt_auf(self, lage):
        text = GUTES_BRIEFING.format(url=lage.eingaben["meldungen"][0]["url"])
        hinweise = pruefe_text(text + "\nAuch NVDA legte zu.", lage.eingaben)
        assert any("Kuerzel steht in keiner Meldung" in h for h in hinweise)

    def test_ein_kuerzel_aus_der_eingabe_ist_kein_hinweis(self, lage):
        """SEC, USD, NASA stehen in den Meldungen und duerfen im Text stehen."""
        text = GUTES_BRIEFING.format(url=lage.eingaben["meldungen"][0]["url"])
        assert pruefe_text(text + "\nDie Meldung ging an die SEC.", lage.eingaben) == []


class TestMasszahlen:
    """Die Zeile ueber dem Text: woraus er entstanden ist.

    Sie ist die einzige Stelle, an der das Weggelassene sichtbar wird. Aus
    dreihundert Meldungen werden zwanzig Geschichten - wer nur die zwanzig
    sieht, haelt das Briefing fuer den Feed.
    """

    def test_sie_rechnet_aus_der_eingabe_des_textes(self, lage):
        m = masszahlen(lage.eingaben)
        assert m["geschichten"] == len(lage.eingaben["meldungen"])
        assert m["im_fenster"] == lage.eingaben["im_fenster"]["meldungen"]
        assert m["stichtag"] == "2026-09-10"

    def test_das_weggelassene_wird_zusammengezaehlt(self, lage):
        m = masszahlen(lage.eingaben)
        assert m["ausgelassen"] == sum(m["ausgelassen_je_grund"].values())
        assert m["ausgelassen"] > 0

    def test_der_hinweissatz_geht_nicht_in_die_summe(self):
        """In derselben Ablage steht ein Satz. Eine Summe darueber waere ein Absturz."""
        m = masszahlen({"ausgelassen": {"kurskommentar": 3, "hinweis": "Kursmeldungen …"}})
        assert m["ausgelassen"] == 3
        assert "hinweis" not in m["ausgelassen_je_grund"]

    def test_der_volltext_wird_gezaehlt(self, lage):
        """Drei von hundert - die Zahl sagt, wieviel mehr als die Schlagzeile vorlag."""
        m = masszahlen(lage.eingaben)
        assert m["mit_volltext"] == sum(1 for e in lage.eingaben["meldungen"] if e["inhalt"])

    def test_eine_leere_eingabe_stuerzt_nicht_ab(self):
        """Ein von Hand abgelegter Text kann ohne Eingabe kommen."""
        m = masszahlen({})
        assert m["geschichten"] == 0 and m["ausgelassen"] == 0


@pytest.fixture(scope="module")
def blatt() -> str:
    """Einstieg, Gestalt und Skript - seit 2.0 liegen sie in getrennten Dateien."""
    from portfolio_agent.oberflaeche.app import SEITE, STATISCH
    app = STATISCH / "app"
    dateien = [SEITE, *sorted(app.glob("*.css")), *sorted(app.glob("*.js"))]
    return "\n".join(d.read_text(encoding="utf-8") for d in dateien)


class TestAufDerSeite:
    """Das Briefing im Dashboard - Markup und Skript muessen sich treffen.

    Gelesen wird die Datei. Ein umbenanntes Feld faellt sonst erst im Browser
    auf, und dann steht dort ein leerer Kasten ohne Fehlermeldung.
    """

    def test_es_steht_im_nachrichtenblatt(self, blatt):
        """Ueber dem Feed, den es zusammenfasst - nicht auf einer eigenen Seite.
        Seit 2.0 heisst die Seite "Lage"."""
        blatt_anfang = blatt.index('<section id="lage"')
        blatt_ende = blatt.index('<section id="steuer"')
        bereich = blatt[blatt_anfang:blatt_ende]
        assert 'id="briefing"' in bereich
        assert bereich.index('id="briefing"') < bereich.index('id="nachrichten-liste"')

    @pytest.mark.parametrize("feld", [
        "stichtag", "zeitraum_tage", "im_fenster", "firmen_im_fenster", "geschichten",
        "firmen", "mit_volltext", "fortsetzungen", "ausgelassen", "ausgelassen_je_grund"])
    def test_jede_masszahl_wird_auch_gezeigt(self, blatt, feld):
        """Was gerechnet wird, steht auf der Seite - sonst rechnet es niemand."""
        assert f"m.{feld}" in blatt or f'"{feld}"' in blatt

    def test_jeder_ausgelassene_grund_hat_einen_namen(self, blatt):
        """"nicht_mehr_untergebracht" ist ein Feldname, keine Auskunft."""
        for grund in ("kurskommentar", "nur_erwaehnt", "automatentext",
                      "nicht_mehr_untergebracht"):
            assert f"{grund}:" in blatt

    def test_der_text_steht_in_einem_satzspiegel(self, blatt):
        """Ueber die volle Breite waren es 185 Zeichen je Zeile. Am Ende einer
        solchen Zeile findet das Auge den Anfang der naechsten nicht wieder."""
        assert ".kommentartext p, .kommentartext li { max-width: 80ch; }" in blatt

    def test_briefing_und_kommentar_stehen_auf_einem_blatt(self, blatt):
        """Die Seite ist eine Leseseite: Briefing, Kommentar und Meldungen
        stehen in einem Blatt, Verzeichnis und Grundlage am Rand daneben."""
        anfang = blatt.index('class="lesebereich"')
        ende = blatt.index("</aside>", anfang)
        block = blatt[anfang:ende]
        for teil in ('class="blatt"', 'id="briefing"', 'id="kommentar"',
                     'id="nachrichtenblock"', 'id="briefing-inhalt"', 'id="briefing-masse"'):
            assert teil in block

    def test_nur_http_und_https_werden_zum_verweis(self, blatt):
        """Der Text kommt aus einem Modell. Ein javascript: darin waere ein Loch."""
        assert r"\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)" in blatt


class TestFenster:
    """Wie weit das naechste Briefing zurueckgreift.

    Dieselbe Ueberlegung wie beim Buchungsfenster: der Lauf schliesst die
    Luecke, die der ausgefallene vorige gelassen hat.
    """

    def test_taeglich_ist_ein_tag(self):
        assert briefingfenster(date(2026, 9, 11), date(2026, 9, 10)) == 1

    def test_nach_dem_wochenende_sind_es_drei(self):
        """Faellt der Dienst Samstag und Sonntag aus, greift der Montag zurueck."""
        assert briefingfenster(date(2026, 9, 14), date(2026, 9, 11)) == 3

    def test_eine_lange_luecke_wird_gedeckelt(self):
        """Was drei Wochen her ist, ist keine Nachricht mehr."""
        assert briefingfenster(date(2026, 10, 1), date(2026, 9, 1)) == FENSTER_HOECHSTENS

    def test_das_erste_briefing_nimmt_einen_tag(self):
        """Der Feed reicht Wochen zurueck - ein erstes Briefing ueber alles
        darin waere kein Briefing, sondern ein Archiv."""
        assert briefingfenster(date(2026, 9, 11), None) == 1

    def test_zweimal_am_selben_tag_bleibt_ein_tag(self):
        assert briefingfenster(date(2026, 9, 11), date(2026, 9, 11)) == 1
