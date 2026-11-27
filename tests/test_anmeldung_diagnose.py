"""Die Diagnose des Anmeldewegs darf nichts verraten.

Das Skript ist dafuer gedacht, dass sein Ergebnis weitergegeben wird - an
pytr, in einen Fehlerbericht. Deshalb ist hier nicht die Auskunft das
Schutzgut, sondern ihr Gegenteil: dass kein Keksinhalt, kein Token und keine
Anmeldedaten in der Ausgabe landen.

Ohne Netz, ohne Datenbank: die Antworten werden gestellt.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "skripte" / "tr_anmeldung_pruefen.py"


def lade():
    spec = importlib.util.spec_from_file_location("tr_anmeldung_pruefen", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


diagnose = lade()

GEHEIMNIS = "geheimer-wert-der-nirgends-auftauchen-darf"


class Keks:
    def __init__(self, name, value):
        self.name, self.value = name, value


class Antwort:
    """Eine Antwort, wie requests sie liefert - nur gestellt."""

    def __init__(self, status=200, kekse=(), kopf=None, koerper=None, text=""):
        self.status_code = status
        self.cookies = [Keks(n, GEHEIMNIS) for n in kekse]
        self.headers = kopf or {}
        self._koerper = koerper
        self.text = text

    def json(self):
        if self._koerper is None:
            raise ValueError("kein JSON")
        return self._koerper


def ausgabe(antwort, capsys) -> str:
    diagnose._zeige("Probe", antwort)
    return capsys.readouterr().out


class TestVerschwiegenheit:
    def test_keksinhalte_stehen_nicht_in_der_ausgabe(self, capsys):
        text = ausgabe(Antwort(kekse=("JSESSIONID", "tr_session")), capsys)
        assert "JSESSIONID" in text and "tr_session" in text
        assert GEHEIMNIS not in text

    def test_heikle_felder_werden_nur_beschrieben(self, capsys):
        text = ausgabe(Antwort(koerper={"sessionToken": GEHEIMNIS,
                                        "refreshToken": GEHEIMNIS,
                                        "processId": GEHEIMNIS}), capsys)
        assert GEHEIMNIS not in text
        for feld in ("sessionToken", "refreshToken", "processId"):
            assert feld in text
        assert "Text, " in text   # Art und Laenge genuegen

    def test_der_set_cookie_kopf_wird_nicht_ausgeschrieben(self, capsys):
        text = ausgabe(Antwort(kopf={"set-cookie": f"tr_session={GEHEIMNIS}"}), capsys)
        assert GEHEIMNIS not in text
        assert "Set-Cookie im Kopf: ja" in text

    def test_ein_koerper_ohne_json_wird_nur_gezaehlt(self, capsys):
        text = ausgabe(Antwort(text=GEHEIMNIS), capsys)
        assert GEHEIMNIS not in text
        assert "kein JSON" in text

    def test_harmlose_texte_darf_man_sehen(self, capsys):
        """Sonst ist die Diagnose unbrauchbar: 'status' ist die Auskunft."""
        text = ausgabe(Antwort(koerper={"status": "CONFIRMED"}), capsys)
        assert "CONFIRMED" in text


class TestBeschreibung:
    @pytest.mark.parametrize("wert, erwartet", [
        (None, "leer"),
        (True, "ja/nein = True"),
        (17, "Zahl"),
        ("abc", "Text, 3 Zeichen"),
        ([1, 2], "Liste mit 2 Eintraegen"),
    ])
    def test_die_art_genuegt(self, wert, erwartet):
        assert erwartet in diagnose._art(wert)

    def test_ein_objekt_nennt_seine_felder_aber_keine_werte(self):
        beschreibung = diagnose._art({"a": GEHEIMNIS, "b": 1})
        assert "a, b" in beschreibung
        assert GEHEIMNIS not in beschreibung
