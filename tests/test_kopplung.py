"""Die Geraetekopplung mit Trade Republic.

Geprueft wird das, was hier schon einmal schiefging: eine Kopplung, die sich
selbst nicht nachweist. pytr meldet die Bestaetigung aus der App und speichert
danach, was in der Sitzung steht - auch wenn darin keine Anmeldung steckt.
Zurueck bleibt eine Datei, die aussieht wie eine gueltige Sitzung, waehrend
jeder Abruf an ihr scheitert.

Ohne Netz, ohne Datenbank: der Zugang wird eingesetzt, nicht aufgebaut.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from portfolio_agent.abruf.trade_republic import (
    MINDESTZIFFERN, TradeRepublicQuelle, version_aus_seite, vollstaendige_nummer)


class FalscherZugang:
    """Ein pytr-Zugang, der sich so verhaelt, wie der Versuch es vorgibt."""

    def __init__(self, *, sitzung_traegt: bool, braucht_authenticator: bool = False):
        self._traegt = sitzung_traegt
        self.weblogin_needs_authenticator = braucht_authenticator
        self.gespeichert = False
        self.abgeschlossen_mit = "nicht aufgerufen"
        self.reihenfolge: list[str] = []

    def resume_websession(self):
        return False

    def initiate_weblogin(self):
        return 120

    def complete_weblogin(self, code=None):
        self.abgeschlossen_mit = code
        self.reihenfolge.append("code")

    def _await_weblogin_confirmation(self):
        self.reihenfolge.append("bestaetigung")

    def save_websession(self):
        self.gespeichert = True
        self.reihenfolge.append("gespeichert")

    def settings(self):
        if not self._traegt:
            raise RuntimeError("401 Client Error: Unauthorized")
        return {"ok": True}


def quelle(tmp_path: Path, zugang: FalscherZugang,
           nummer: str = "+491701234567") -> TradeRepublicQuelle:
    """Die Quelle mit eingesetztem Zugang - und ohne Netz.

    Der Versionsabgleich fragt die Anmeldeseite; hier wird nur vermerkt, dass
    er stattfand. Ein Test, der ins Netz greift, prueft die Leitung mit.
    """
    q = TradeRepublicQuelle(nummer, "1234", tmp_path / "tr-sitzung", v2=True)
    q._erzeuge_api = lambda fuer_kopplung=False: zugang   # noqa: SLF001
    q.version_abgeglichen = False
    def _abgleich():
        q.version_abgeglichen = True
    q._gleiche_frontend_version_an = _abgleich            # noqa: SLF001
    return q


class TestNachweis:
    def test_eine_tragende_sitzung_gilt_als_gekoppelt(self, tmp_path, capsys):
        zugang = FalscherZugang(sitzung_traegt=True)
        quelle(tmp_path, zugang).koppeln()
        assert zugang.gespeichert
        assert "gekoppelt" in capsys.readouterr().out

    def test_eine_leere_sitzung_gilt_nicht(self, tmp_path):
        """Der Fall vom 11.9.2026: in der App bestaetigt, gespeichert, und
        trotzdem lag keine Anmeldung in der Datei."""
        zugang = FalscherZugang(sitzung_traegt=False)
        with pytest.raises(RuntimeError, match="trägt nicht"):
            quelle(tmp_path, zugang).koppeln()

    def test_der_fehlschlag_nennt_die_datei(self, tmp_path):
        zugang = FalscherZugang(sitzung_traegt=False)
        with pytest.raises(RuntimeError, match="tr-sitzung"):
            quelle(tmp_path, zugang).koppeln()

    def test_die_version_wird_vor_der_anmeldung_abgeglichen(self, tmp_path):
        """Sonst geht die Anmeldung mit der Version los, die pytr vor Wochen
        eingetragen hat."""
        q = quelle(tmp_path, FalscherZugang(sitzung_traegt=True))
        q.koppeln()
        assert q.version_abgeglichen

    def test_ohne_authenticator_wird_auf_die_app_gewartet(self, tmp_path):
        zugang = FalscherZugang(sitzung_traegt=True)
        quelle(tmp_path, zugang).koppeln()
        assert zugang.abgeschlossen_mit is None


class TestRufnummer:
    @pytest.mark.parametrize("nummer", ["+491701234567", "+49 170 123 4567",
                                        "+41791234567"])
    def test_ganze_nummern_gehen_durch(self, nummer):
        assert vollstaendige_nummer(nummer)

    @pytest.mark.parametrize("nummer", ["+49", "", None, "0170123456", "49170"])
    def test_halbe_nummern_nicht(self, nummer):
        """"+49" besteht jede Pruefung auf "gesetzt" und erreicht niemanden."""
        assert not vollstaendige_nummer(nummer)

    def test_die_grenze_steht_im_modul(self):
        """Damit sie sich aendern laesst, ohne den Code zu lesen."""
        assert MINDESTZIFFERN == 9

    def test_die_kopplung_lehnt_eine_halbe_nummer_ab(self, tmp_path):
        """Sonst scheitert sie erst bei Trade Republic, wo die Meldung nicht
        mehr sagt, woran es lag."""
        echt = TradeRepublicQuelle("+49", "1234", tmp_path / "tr-sitzung", v2=True)
        with pytest.raises(RuntimeError, match="unvollständig"):
            echt.koppeln()

    def test_ohne_zugangsdaten_gar_nicht(self, tmp_path):
        echt = TradeRepublicQuelle(None, None, tmp_path / "tr-sitzung", v2=True)
        with pytest.raises(RuntimeError, match="TR_TELEFONNUMMER"):
            echt.koppeln()


class TestFrontendVersion:
    """Trade Republic verlangt die Version seines Frontends im Kopf der
    Anmeldung. Ist sie veraltet, wird der Vorgang bestaetigt und trotzdem
    keine Sitzung ausgestellt - der Fehler vom 11.9.2026."""

    SEITE = ('<meta name="viewport" content="width=device-width"/>'
             '<meta name="app-version" content="2.2637.14"/><link rel="preconnect"/>')

    def test_sie_steht_im_meta_feld(self):
        assert version_aus_seite(self.SEITE) == "2.2637.14"

    def test_ohne_feld_wird_nichts_geraten(self):
        """Eine erfundene Version waere schlimmer als die von pytr: sie sieht
        aktuell aus und ist es nicht."""
        assert version_aus_seite("<html><body>Wartung</body></html>") is None
        assert version_aus_seite("") is None
        assert version_aus_seite(None) is None

    def test_eine_blosse_zahl_im_text_zaehlt_nicht(self):
        assert version_aus_seite("<p>Stand 2.2637.14</p>") is None


class TestZweiterSchritt:
    """Der Authenticator-Code ist nicht der letzte Schritt.

    Danach steht der Anmeldevorgang weiter auf PENDING: Trade Republic will
    zusaetzlich die Bestaetigung in der App. pytr hoert nach dem Code auf -
    daher die leere Sitzung vom 11.9.2026.
    """

    def totp(self, tmp_path, **k):
        zugang = FalscherZugang(braucht_authenticator=True, **k)
        return zugang, quelle(tmp_path, zugang)

    def test_nach_dem_code_wird_auf_die_app_gewartet(self, tmp_path, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "123456")
        zugang, q = self.totp(tmp_path, sitzung_traegt=True)
        q.koppeln()
        assert zugang.reihenfolge == ["code", "bestaetigung", "gespeichert"]

    def test_gespeichert_wird_erst_danach(self, tmp_path, monkeypatch):
        """Sonst steht in der Datei der Zustand von vor der Bestaetigung."""
        monkeypatch.setattr("builtins.input", lambda *_: "123456")
        zugang, q = self.totp(tmp_path, sitzung_traegt=True)
        q.koppeln()
        assert zugang.reihenfolge.index("bestaetigung") < \
               zugang.reihenfolge.index("gespeichert")

    def test_ohne_authenticator_wird_nicht_zweimal_gewartet(self, tmp_path):
        """Der App-Zweig wartet schon in complete_weblogin."""
        zugang = FalscherZugang(sitzung_traegt=True, braucht_authenticator=False)
        quelle(tmp_path, zugang).koppeln()
        assert "bestaetigung" not in zugang.reihenfolge

    def test_eine_pytr_fassung_ohne_warten_wird_gemeldet(self, tmp_path, monkeypatch):
        """Ein uebersprungener Schritt sieht hier aus wie Erfolg."""
        monkeypatch.setattr("builtins.input", lambda *_: "123456")
        zugang, q = self.totp(tmp_path, sitzung_traegt=True)
        del type(zugang)._await_weblogin_confirmation
        try:
            with pytest.raises(RuntimeError, match="Warten auf die App-Bestätigung"):
                q.koppeln()
        finally:
            type(zugang)._await_weblogin_confirmation = \
                lambda self: self.reihenfolge.append("bestaetigung")

    def test_ohne_code_wird_nicht_gewartet(self, tmp_path, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "")
        zugang, q = self.totp(tmp_path, sitzung_traegt=True)
        with pytest.raises(RuntimeError, match="Ohne Code"):
            q.koppeln()
        assert zugang.reihenfolge == []
