"""Prueflauf der Oberflaechen-Zuordnungen. Laeuft ohne Datenbank.

Geprueft wird nicht das Aussehen, sondern die Vollstaendigkeit der Abbildungen:
eine Restart oder eine Zuordnungsart, die niemand einer Stufe zugewiesen hat,
faellt sonst stillschweigend in den naechstbesten Topf - und die Leiter zeigte
eine Verteilung, die es nicht gibt.
"""

from __future__ import annotations

from portfolio_agent.durchschau.modelle import Restgrund
from portfolio_agent.oberflaeche.app import _ABSEITS, _REST_AUF_STUFE, _STUFEN
from portfolio_agent.zuordnung import Zuordnungsart


def test_jeder_restgrund_ist_einer_stufe_zugewiesen() -> None:
    fehlend = {g.value for g in Restgrund} - set(_REST_AUF_STUFE)
    assert not fehlend, f"ohne Stufe: {sorted(fehlend)}"


def test_jede_reststufe_zeigt_auf_eine_bekannte_gruppe() -> None:
    assert set(_REST_AUF_STUFE.values()) <= set(_ABSEITS)


def test_jede_zuordnungsart_erscheint_auf_der_leiter() -> None:
    """Was die Zuordnung liefern kann, muss die Anzeige benennen koennen.

    Ausgenommen sind die beiden Arten, die keine Firma ergeben - sie kommen
    ueber die Restposten herein, nicht ueber die Beitraege.
    """
    auf_leiter = {s[0] for s in _STUFEN}
    ueber_rest = {Zuordnungsart.KEINE_FIRMA.value, Zuordnungsart.UNBEKANNT.value}
    fehlend = {a.value for a in Zuordnungsart} - auf_leiter - ueber_rest
    assert not fehlend, f"ohne Sprosse: {sorted(fehlend)}"


def test_direktbestand_ist_eine_eigene_sprosse() -> None:
    """Er wird nicht in 'isin' eingerechnet: die Herkunft ist eine andere."""
    assert "direktbestand" in {s[0] for s in _STUFEN}


def test_die_leiter_beginnt_verlaesslich_und_endet_unsicher() -> None:
    """Die Reihenfolge ist die Aussage der Grafik, nicht ihre Dekoration."""
    sicherheiten = [s[2] for s in _STUFEN]
    assert sicherheiten[0] is True
    assert sicherheiten[-1] is False
    # Kein Rueckfall: einmal unsicher, immer unsicher.
    assert sicherheiten == sorted(sicherheiten, reverse=True)


def test_jede_sprosse_erklaert_sich() -> None:
    for schluessel, name, _, erklaerung in _STUFEN:
        assert name and erklaerung, schluessel
    for schluessel, (name, _, erklaerung) in _ABSEITS.items():
        assert name and erklaerung, schluessel


class TestEinstellungen:
    """Was die Seite ueber die .env sagt - und was sie daraus nie zeigt.

    Der Block auf der Betriebsseite nennt Schalter, die in einer Datei mit
    Zugangsdaten stehen. Zwischen "ich zeige den Stand" und "ich zeige die
    Datei" liegt genau ein unbedachtes Feld. Deshalb steht der Prueflauf hier
    und nicht im Kopf des Entwicklers.
    """

    GEHEIM = ("+4915112345678", "4711")

    def _antwort(self, monkeypatch) -> str:
        import asyncio
        from pathlib import Path

        from portfolio_agent.konfiguration import Konfiguration
        from portfolio_agent.oberflaeche import app

        # Von Hand zusammengesetzt und nicht aus der echten Datei abgeleitet:
        # so laeuft der Prueflauf auch ohne .env - und wer der Konfiguration
        # ein Feld hinzufuegt, muss hier vorbeikommen und entscheiden, ob es
        # geheim ist. Genau diese Entscheidung soll niemand ueberspringen.
        konf = Konfiguration(
            umgebung="betrieb", datenbank_url="postgresql:///probe",
            daten_verzeichnis=Path("/tmp/probe"), abzug_verzeichnis=Path("/tmp/probe"),
            tr_telefonnummer=self.GEHEIM[0], tr_pin=self.GEHEIM[1],
            tr_sitzungsdatei=Path("/tmp/probe/tr-sitzung"), tr_login_v2=True,
            zeitzone="Europe/Berlin", sec_kontakt="Wer Jemand wer@example.org",
            kommentar_modell=None, anthropic_api_key=None,
            ollama_adresse="http://127.0.0.1:11434", kommentar_mit_betraegen=False,
            briefing_im_tageslauf=False,
        )
        monkeypatch.setattr(app, "konfiguration", lambda: konf)
        antwort = asyncio.run(app.einstellungen(None))
        return antwort.body.decode("utf-8")

    def test_weder_pin_noch_nummer_stehen_darin(self, monkeypatch):
        text = self._antwort(monkeypatch)
        for geheim in self.GEHEIM:
            assert geheim not in text

    def test_jeder_eintrag_nennt_seine_zeile(self, monkeypatch):
        """Ein Stand ohne den Namen der Zeile laesst den Leser suchen."""
        import json

        for eintrag in json.loads(self._antwort(monkeypatch))["eintraege"]:
            assert eintrag["zeile"] and eintrag["zeile"].isupper() or "," in eintrag["zeile"]
            assert eintrag["name"] and eintrag["erklaerung"]

    def test_der_briefingschalter_ist_dabei(self, monkeypatch):
        """Der Anlass fuer den ganzen Block: er stand nirgends auf der Seite."""
        import json

        zeilen = {e["zeile"] for e in json.loads(self._antwort(monkeypatch))["eintraege"]}
        assert "BRIEFING_IM_TAGESLAUF" in zeilen
