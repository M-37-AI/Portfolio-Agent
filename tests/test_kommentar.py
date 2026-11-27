"""Kommentare: Eingaben, Prompt, Pruefung des Textes, Modelle - ohne Netz."""

from __future__ import annotations

import json

import httpx
import pytest

from portfolio_agent.kommentar.manager import (
    SYSTEM, baue_eingaben, baue_prompt, pruefe_text,
)
from portfolio_agent.kommentar.modell import (
    AnthropicModell, OllamaModell, Sprachmodell, modell_aus_konfiguration,
)

ANALYSE = {
    "vorhanden": True, "stichtag": "2026-09-10",
    "kennzahlen": {"firmen": 181, "positionen": 17,
                   "groesste_firma": {"name": "ViaSat", "gewicht": 0.2288},
                   "top_fuenf": 0.4957, "top_zehn": 0.7225, "effektive_anzahl": 12.0,
                   "effektive_anzahl_positionen": 9.0, "aufloesung": 0.9989, "direkt": 0.79,
                   "spitzen": {"sektor": {"name": "Telekommunikation", "gewicht": 0.287, "firmen": 5},
                               "land": {"name": "Vereinigte Staaten", "gewicht": 0.8456, "firmen": 124}}},
    "management": {
        "vorhanden": True,
        "volatilitaet": {"depot": 0.3728, "gewichteter_schnitt": 0.5766, "diversifikationsquote": 1.5468,
                         "abdeckung": 1.0, "wochen": 40, "fehlend": []},
        "beta": {"wert": 1.738, "abdeckung": 0.79},
        "verlustschreiber": {"gewicht": 0.5096, "abdeckung": 0.734},
        "korrelationen": {"mittel": 0.22, "hoechste": [{"a": "IonQ", "b": "Rigetti Computing", "r": 0.85, "wochen": 41}]},
        "themen": [{"name": "Satelliten", "gewicht": 0.413, "anzahl": 6}],
        "szenarien": [{"name": "ViaSat", "gewicht": 0.2288,
                       "wirkung": {"-0.3": {"anteil": -0.0686, "eur": -370.37},
                                   "-0.5": {"anteil": -0.1144, "eur": -617.28}}}],
        "firmen": [{"name": "ViaSat", "gewicht": 0.2288, "beta": 1.7574, "volatilitaet": 0.73,
                    "rueckgang": -0.88, "nettoergebnis": {"wert": "-34086000", "einheit": "USD", "jahr": 2026},
                    "kassenreichweite_monate": None}],
    },
    "regeln": [{"name": "Kein Einzelgewicht ab 10 %", "ist": "22,88 % (ViaSat)", "schwelle": "unter 10 %", "bestanden": False}],
    "befunde": [{"dringlichkeit": "beachten", "titel": "ViaSat: 22,88 % des Depots",
                 "text": "Effektives Gewicht 22,88 % (1.234,56 EUR)."}],
}


def test_eingaben_tragen_keine_betraege_ohne_erlaubnis():
    e = baue_eingaben(ANALYSE)
    text = json.dumps(e, ensure_ascii=False)
    assert "1.234" not in text and "370.37" not in text and "617.28" not in text
    assert e["struktur"]["groesste_firma"] == {"name": "ViaSat", "gewicht": "22.9 %"}
    assert e["szenarien"][0]["minus_50"] == "-11.4 %"
    assert e["befunde"][0]["text"] == "Effektives Gewicht 22,88 % ."


def test_mit_erlaubnis_stehen_betraege_drin():
    e = baue_eingaben(ANALYSE, mit_betraegen=True)
    assert e["szenarien"][0]["minus_50_eur"] == -617.28
    assert "1.234,56 EUR" in e["befunde"][0]["text"]


def test_der_prompt_verbietet_anweisungen_und_verlangt_belege():
    assert "keine Kauf-" in SYSTEM and "Prüfbare Aussagen" in SYSTEM
    prompt = baue_prompt(baue_eingaben(ANALYSE))
    assert "2026-09-10" in prompt and "ViaSat" in prompt and "Kein Einzelgewicht" in prompt


def test_die_pruefung_merkt_anweisungen_und_fehlende_abschnitte():
    text = "### Lage\nAlles gut.\n### Risiken\nViaSat.\n### Implikationen\nVerkaufen Sie ViaSat.\n### Prüfbare Aussagen\n- x"
    hinweise = pruefe_text(text)
    assert any("Verkaufen Sie" in h for h in hinweise)
    assert not any("fehlen" in h for h in hinweise)
    assert any("fehlen" in h for h in pruefe_text("### Lage\nnur das"))


def test_ohne_konfiguration_gibt_es_kein_modell_und_einen_grund():
    modell, grund = modell_aus_konfiguration(None, None)
    assert modell is None and "KOMMENTAR_MODELL" in grund
    modell, grund = modell_aus_konfiguration("anthropic:claude-sonnet-5", None)
    assert modell is None and "ANTHROPIC_API_KEY" in grund
    modell, grund = modell_aus_konfiguration("ollama:llama3.1", None)
    assert isinstance(modell, Sprachmodell) and modell.name == "ollama:llama3.1"


def test_anthropic_antwort_wird_gelesen_und_der_schluessel_geht_in_den_kopf():
    gesehen = {}

    def antwort(anfrage):
        gesehen["kopf"] = anfrage.headers.get("x-api-key")
        gesehen["body"] = json.loads(anfrage.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "### Lage\nText."}]})

    m = AnthropicModell("sk-test", "claude-sonnet-5", client=httpx.Client(transport=httpx.MockTransport(antwort)))
    assert m.antworte("System", "Nutzer") == "### Lage\nText."
    assert gesehen["kopf"] == "sk-test" and gesehen["body"]["system"] == "System"
    assert gesehen["body"]["messages"][0]["content"] == "Nutzer"


def test_ollama_antwort_wird_gelesen():
    def antwort(anfrage):
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "Text"}})
    m = OllamaModell("llama3.1", client=httpx.Client(transport=httpx.MockTransport(antwort)))
    assert m.antworte("S", "N") == "Text"


def test_eine_leere_antwort_ist_ein_fehler_kein_kommentar():
    m = OllamaModell("x", client=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"message": {"content": ""}}))))
    with pytest.raises(RuntimeError):
        m.antworte("S", "N")
