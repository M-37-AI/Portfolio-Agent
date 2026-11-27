"""Nachrichten aus Google News - lesen, zuordnen, verwerfen.

Alles hier laeuft gegen gespeicherte Antworten. Kein Test klopft irgendwo an.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from portfolio_agent.abruf.quelle import Nachrichtenauftrag, Nachrichtenquelle
from portfolio_agent.nachrichten.google_news import (
    GoogleNewsQuelle, als_nachrichten, suchadresse,
)
from portfolio_agent.nachrichten.lesen import lies_rss, ohne_html
from portfolio_agent.nachrichten.relevanz import kennwort, nennt_firma, suchname

KANAL = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>"Rocket Lab" - Google News</title>
<item>
  <title>Rocket Lab-Aktie mit -58% &#8211; steht die Aktie vor der Wende? - sharedeals.de</title>
  <link>https://news.google.com/rss/articles/AAA</link>
  <guid isPermaLink="false">AAA</guid>
  <pubDate>Sun, 30 Aug 2026 07:00:00 GMT</pubDate>
  <description>&lt;a href="https://news.google.com/rss/articles/AAA"&gt;Rocket Lab-Aktie&lt;/a&gt;&amp;nbsp;&amp;nbsp;&lt;font color="#6f6f6f"&gt;sharedeals.de&lt;/font&gt;</description>
  <source url="https://www.sharedeals.de">sharedeals.de</source>
</item>
<item>
  <title>SpaceX beantragt FCC-Pruefung zu Iridium - Finanztrends</title>
  <link>https://news.google.com/rss/articles/BBB</link>
  <guid isPermaLink="false">BBB</guid>
  <pubDate>Sat, 29 Aug 2026 07:00:00 GMT</pubDate>
  <source url="https://www.finanztrends.de">Finanztrends</source>
</item>
<item>
  <title></title>
  <link>https://news.google.com/rss/articles/CCC</link>
</item>
</channel></rss>"""


# --- lesen -----------------------------------------------------------------

def test_rss_wird_zu_eintraegen_mit_bewusster_zeit():
    eintraege = lies_rss(KANAL)
    assert [e.kennung for e in eintraege] == ["AAA", "BBB"]
    erster = eintraege[0]
    assert erster.veroeffentlicht_am == datetime(2026, 8, 30, 7, tzinfo=timezone.utc)
    assert erster.quelle_name == "sharedeals.de"
    assert erster.quelle_url == "https://www.sharedeals.de"
    assert "–" in erster.titel  # Entitaet aufgeloest


def test_ein_eintrag_ohne_titel_ist_keine_meldung():
    assert all(e.titel for e in lies_rss(KANAL))


def test_kaputtes_xml_ergibt_nichts_statt_eines_absturzes():
    assert lies_rss("<rss><channel><item>") == []


def test_html_wird_zu_text():
    assert ohne_html('<a href="x">Rocket&nbsp;Lab</a> &amp; <b>Co</b>') == "Rocket Lab & Co"
    assert ohne_html("") is None
    assert ohne_html("<p></p>") is None


# --- Suchname und Kennwort ----------------------------------------------------

@pytest.mark.parametrize("name, erwartet", [
    ("Coinbase Global (A)", "Coinbase Global"),
    ("Drone Volt Saca", "Drone Volt"),
    ("Rocket Lab", "Rocket Lab"),
    ("Keysight Technologies Inc", "Keysight Technologies"),
    ("B. Riley Financial", "B. Riley Financial"),
    ("IBM", "IBM"),
])
def test_suchname_laesst_gattung_und_rechtsform_weg(name, erwartet):
    assert suchname(name) == erwartet


@pytest.mark.parametrize("name, erwartet", [
    ("Keysight Technologies", "KEYSIGHT"),
    ("Coinbase Global (A)", "COINBASE"),
    ("Arqit Quantum", "ARQIT"),
    ("IonQ", "IONQ"),
    ("IBM", "IBM"),
    # Ein Wort, das nichts eingrenzt, zieht das naechste nach.
    ("Rocket Lab", "ROCKET LAB"),
    ("Drone Volt Saca", "DRONE VOLT"),
    # Ein Initial haengt an seinem Nachbarn.
    ("B. Riley Financial", "B RILEY"),
])
def test_kennwort_ist_das_stueck_das_eine_schlagzeile_nennen_muss(name, erwartet):
    assert kennwort(name) == erwartet


# --- nennt_firma ---------------------------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("Rocket Lab-Aktie mit -58%", "Rocket Lab"),
    ("Arqit, Es'hailSat and AIEE demonstrate quantum-safe security", "Arqit Quantum"),
    ("Coinbase stock jumps after earnings", "Coinbase Global (A)"),
    ("B. Riley Financial reports", "B. Riley Financial"),
    ("IonQ-Aktie: Kursziel angehoben", "IonQ"),
    ("Globalstar expands", "GlobalStar"),
])
def test_eine_meldung_die_die_firma_nennt_gehoert_zu_ihr(text, name):
    assert nennt_firma(text, name)


@pytest.mark.parametrize("text, name", [
    # Googles unscharfe Suche: "Quantum" trifft, "Arqit" fehlt.
    ("Quantum eMotion Aktie Prognose 2026", "Arqit Quantum"),
    # Ein Wortteil ist kein Wort.
    ("Inspired by the sea: new ferry", "Spire Global"),
    # "Rocket" allein reicht nicht.
    ("SpaceX rocket launches from Florida", "Rocket Lab"),
    ("", "IBM"),
    (None, "IBM"),
])
def test_eine_meldung_ohne_die_firma_wird_verworfen(text, name):
    assert not nennt_firma(text, name)


# --- Umwandlung -----------------------------------------------------------------

AUFTRAG = Nachrichtenauftrag(isin="US7731211089", name="Rocket Lab", firmen_id="rocket_lab")


def test_nur_meldungen_zur_firma_werden_zu_nachrichten():
    nachrichten = als_nachrichten(AUFTRAG, "de", lies_rss(KANAL))
    assert [n.schlagzeile for n in nachrichten] == [
        "Rocket Lab-Aktie mit -58% – steht die Aktie vor der Wende?"]
    n = nachrichten[0]
    assert n.anbieter == "sharedeals.de"
    assert n.quelle == "google_news" and n.sprache == "de"
    assert n.zusammenfassung is None  # Googles "description" ist kein Abriss
    assert n.url == "https://news.google.com/rss/articles/AAA"


def test_die_kennung_ist_beim_naechsten_abruf_dieselbe():
    a = als_nachrichten(AUFTRAG, "de", lies_rss(KANAL))[0]
    b = als_nachrichten(AUFTRAG, "de", lies_rss(KANAL))[0]
    assert a.nachricht_id == b.nachricht_id
    assert a.nachricht_id.startswith("US7731211089-gn-")


def test_die_suchadresse_verlangt_die_wortfolge_und_ein_zeitfenster():
    adresse = suchadresse("Coinbase Global (A)", "en", 7)
    assert "q=%22Coinbase+Global%22+when%3A7d" in adresse
    assert "ceid=US:en" in adresse


# --- Quelle mit gespieltem Netz ----------------------------------------------------

def _gespielt(antwort):
    return httpx.Client(transport=httpx.MockTransport(antwort))


def test_die_quelle_erfuellt_die_schnittstelle():
    assert isinstance(GoogleNewsQuelle(client=_gespielt(lambda r: httpx.Response(200, text=KANAL))),
                      Nachrichtenquelle)


def test_die_quelle_fragt_je_firma_und_sprache_einmal():
    adressen = []

    def antwort(anfrage):
        adressen.append(str(anfrage.url))
        return httpx.Response(200, text=KANAL)

    quelle = GoogleNewsQuelle(client=_gespielt(antwort), pause_s=0)
    nachrichten = quelle.nachrichten_zu([AUFTRAG])
    assert len(adressen) == 2
    assert {n.sprache for n in nachrichten} == {"de", "en"}
    assert quelle.probleme == []


def test_ein_fehlschlag_bricht_die_uebrigen_anfragen_nicht_ab():
    def antwort(anfrage):
        if "ceid=DE" in str(anfrage.url):
            return httpx.Response(429, text="zu viele Anfragen")
        return httpx.Response(200, text=KANAL)

    quelle = GoogleNewsQuelle(client=_gespielt(antwort), pause_s=0)
    nachrichten = quelle.nachrichten_zu([AUFTRAG])
    assert [n.sprache for n in nachrichten] == ["en"]
    assert len(quelle.probleme) == 1 and "429" in quelle.probleme[0]


def test_eine_unbekannte_sprache_wird_nicht_still_uebergangen():
    with pytest.raises(ValueError):
        GoogleNewsQuelle(sprachen=("fr",))
