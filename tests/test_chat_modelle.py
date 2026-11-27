"""Modellauswahl im Chat: Codex bietet an, was Codex selbst anbietet."""

import json

from portfolio_agent.chat.route import codex_modelle


def test_codex_modelle_aus_der_eigenen_liste(tmp_path):
    cache = tmp_path / "models_cache.json"
    cache.write_text(json.dumps({"models": [
        {"slug": "b", "display_name": "B", "visibility": "list", "priority": 2},
        {"slug": "versteckt", "display_name": "X", "visibility": "hide", "priority": 0},
        {"slug": "a", "display_name": "A", "visibility": "list", "priority": 1},
    ]}))
    assert codex_modelle(cache) == [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]


def test_ohne_liste_bleibt_die_vorgabe(tmp_path):
    assert codex_modelle(tmp_path / "fehlt.json") == []
