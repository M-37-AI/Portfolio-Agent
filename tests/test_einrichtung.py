"""Die Einrichtung über die Oberfläche.

Geprüft wird, was dort nicht schiefgehen darf: dass die .env nur an den
bekannten Zeilen geändert wird, dass Geheimes nie zurückkommt, dass PIN und
Telefonnummer nicht auf der Platte landen, dass die Kopplung dieselbe ist wie
im Terminal, und dass die CSV so gelesen wird wie beim Abruf.

Ohne Netz, ohne Datenbank, ohne Trade Republic: der Zugang wird eingesetzt.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from portfolio_agent import einrichtung as E
from portfolio_agent.abruf.trade_republic import TradeRepublicQuelle
from portfolio_agent.konfiguration import konfiguration

NUMMER, PIN = "+491701234567", "4711"


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    env = tmp_path / "konf" / ".env"
    env.parent.mkdir()
    env.write_text("# Kopf\nPORTFOLIO_AGENT_UMGEBUNG=entwicklung\nDATENBANK_URL_ENTWICKLUNG=postgresql:///gibtsnicht\n"
                   "STEUER_VERANLAGUNG=einzel\n# SEC_KONTAKT=Vorname Nachname a@b.de\n", encoding="utf-8")
    monkeypatch.setenv("PORTFOLIO_AGENT_ENV_DATEI", str(env))
    monkeypatch.setenv("PORTFOLIO_AGENT_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("TR_SITZUNGSDATEI", str(tmp_path / "daten" / "tr-sitzung"))
    monkeypatch.setenv("DATENBANK_URL_ENTWICKLUNG", "postgresql:///gibtsnicht")
    for name in ("PORTFOLIO_AGENT_EINRICHTUNG_DEMO", "DEPOT_QUELLE", "SEC_KONTAKT", "ANTHROPIC_API_KEY",
                 "KOMMENTAR_MODELL", "EINRICHTUNG_BESTAETIGT", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(E, "_schnappschuesse", lambda: 0)
    E._DEMO.clear()
    konfiguration.cache_clear()
    yield env
    konfiguration.cache_clear()


class TestEnv:
    def test_bekannte_zeilen_werden_ersetzt_der_rest_bleibt(self, umgebung):
        E.setze_env({"STEUER_VERANLAGUNG": "zusammen", "SEC_KONTAKT": "Max Muster max@example.org"})
        text = umgebung.read_text()
        assert "STEUER_VERANLAGUNG=zusammen" in text and "einzel" not in text
        assert "# Kopf" in text and "DATENBANK_URL_ENTWICKLUNG=postgresql:///gibtsnicht" in text
        assert 'SEC_KONTAKT="Max Muster max@example.org"' in text
        assert "# SEC_KONTAKT=Vorname" in text            # Kommentare bleiben stehen
        assert umgebung.stat().st_mode & 0o777 == 0o600

    def test_none_entfernt_und_gilt_sofort(self, umgebung):
        E.setze_env({"DEPOT_QUELLE": "csv"})
        assert konfiguration().depot_quelle == "csv"
        E.setze_env({"DEPOT_QUELLE": None})
        assert "DEPOT_QUELLE" not in umgebung.read_text()
        assert konfiguration().depot_quelle == "trade_republic"

    @pytest.mark.parametrize("werte", [
        {"TR_PIN": "1234"}, {"TR_TELEFONNUMMER": NUMMER}, {"DATENBANK_URL_BETRIEB": "postgresql:///x"},
        {"STEUER_BUNDESLAND": "XX"}, {"DEPOT_QUELLE": "csv\nTR_PIN=1"}, {"SEC_KONTAKT": "nur ein name"},
        {"OLLAMA_ADRESSE": "file:///etc/passwd"},
    ])
    def test_fremde_zeilen_und_falsche_werte_werden_abgelehnt(self, umgebung, werte):
        vorher = umgebung.read_text()
        with pytest.raises(ValueError):
            E.setze_env(werte)
        assert umgebung.read_text() == vorher

    def test_leeres_geheimnis_heisst_behalten(self, umgebung):
        E.speichere({"ANTHROPIC_API_KEY": "sk-ant-abcdefghijkl"})
        E.speichere({"ANTHROPIC_API_KEY": "", "KOMMENTAR_MODELL": "anthropic:claude-sonnet-5-5"})
        assert "ANTHROPIC_API_KEY=sk-ant-abcdefghijkl" in umgebung.read_text()

    def test_geheimes_kommt_nie_zurueck(self, umgebung):
        E.speichere({"ANTHROPIC_API_KEY": "sk-ant-geheim123456", "OPENROUTER_API_KEY": "sk-or-geheim123456",
                     "SEC_KONTAKT": "Max Muster max@example.org"})
        text = repr(E.zustand())
        for geheim in ("geheim123456", "max@example.org", "Muster"):
            assert geheim not in text
        z = E.zustand()
        assert z["ki"]["anthropic_schluessel"] and z["ki"]["openrouter_schluessel"] and z["sec"]["gesetzt"]

    def test_erststart_nur_ohne_bestaetigung_und_ohne_stand(self, umgebung, monkeypatch):
        assert E.erststart()
        E.setze_env({"EINRICHTUNG_BESTAETIGT": "ja"})
        assert not E.erststart()


class TestDemo:
    def test_demo_schreibt_nichts(self, umgebung, monkeypatch):
        monkeypatch.setenv("PORTFOLIO_AGENT_EINRICHTUNG_DEMO", "ja")
        vorher = umgebung.read_text()
        E.speichere({"STEUER_VERANLAGUNG": "zusammen", "DEPOT_QUELLE": "csv"})
        assert umgebung.read_text() == vorher
        assert E.zustand()["steuer"]["veranlagung"] == "zusammen"

    def test_demo_kopplung_ohne_trade_republic(self, umgebung, monkeypatch):
        monkeypatch.setenv("PORTFOLIO_AGENT_EINRICHTUNG_DEMO", "ja")
        monkeypatch.setattr(E.time, "sleep", lambda s: None)
        k = E.Kopplung(fabrik=lambda *a: pytest.fail("Demo darf Trade Republic nicht anfassen"))
        k.starten("+49 170 0000000", "0000")
        for _ in range(100):
            if k.stand()["phase"] == "fertig":
                break
            time.sleep(0.01)
        assert k.stand()["phase"] == "fertig" and E.zustand()["tr"]["gekoppelt"]
        assert not Path(konfiguration().tr_sitzungsdatei).exists()


class Zugang:
    """pytr-Zugang wie in test_kopplung: verhält sich, wie der Versuch es vorgibt."""

    def __init__(self, authenticator=False, traegt=True):
        self.weblogin_needs_authenticator = authenticator
        self._traegt = traegt
        self.code = None
        self.schritte = []

    def resume_websession(self): return False
    def initiate_weblogin(self): return 90
    def complete_weblogin(self, code=None): self.code = code; self.schritte.append("abschluss")
    def _await_weblogin_confirmation(self): self.schritte.append("bestaetigung")
    def save_websession(self): self.schritte.append("gespeichert")
    def settings(self):
        if not self._traegt:
            raise RuntimeError(f"401 fuer {NUMMER}")
        return {}


def fabrik(zugang, gesehen):
    def bauen(nummer, pin, datei, v2):
        q = TradeRepublicQuelle(nummer, pin, datei, v2)
        q._erzeuge_api = lambda fuer_kopplung=False: zugang      # noqa: SLF001
        q._gleiche_frontend_version_an = lambda: None             # noqa: SLF001
        gesehen.append(q)
        return q
    return bauen


def warte(k, phasen, frist=3.0):
    ende = time.time() + frist
    while time.time() < ende:
        if k.stand()["phase"] in phasen:
            return k.stand()
        time.sleep(0.01)
    raise AssertionError(k.stand())


class TestKopplung:
    def test_app_bestaetigung_und_nichts_geheimes_bleibt(self, umgebung):
        zugang, gesehen = Zugang(), []
        k = E.Kopplung(fabrik=fabrik(zugang, gesehen))
        k.starten("0049 170 1234567", PIN)
        assert warte(k, {"fertig"})["phase"] == "fertig"
        assert zugang.code is None and zugang.schritte == ["abschluss", "gespeichert"]
        text = umgebung.read_text()
        assert "DEPOT_QUELLE=trade_republic" in text
        assert PIN not in text and "1701234567" not in text
        assert gesehen[0]._pin is None and gesehen[0]._telefonnummer is None   # noqa: SLF001

    def test_authenticator_code_dann_app(self, umgebung):
        zugang = Zugang(authenticator=True)
        k = E.Kopplung(fabrik=fabrik(zugang, []))
        k.starten(NUMMER, PIN)
        stand = warte(k, {"code"})
        assert stand["art"] == "authenticator" and stand["rest"] > 0
        k.code("123 456")
        warte(k, {"fertig"})
        assert zugang.code == "123456"
        assert zugang.schritte == ["abschluss", "bestaetigung", "gespeichert"]

    def test_sitzung_ohne_anmeldung_ist_ein_fehler_ohne_nummer(self, umgebung):
        k = E.Kopplung(fabrik=fabrik(Zugang(traegt=False), []))
        k.starten(NUMMER, PIN)
        stand = warte(k, {"fehler"})
        assert "trägt nicht" in stand["fehler"] and NUMMER not in stand["fehler"]
        assert "DEPOT_QUELLE" not in umgebung.read_text()

    @pytest.mark.parametrize("nummer, pin", [("0170 123", PIN), (NUMMER, "12"), (NUMMER, "abcd")])
    def test_halbe_angaben_starten_nichts(self, umgebung, nummer, pin):
        k = E.Kopplung(fabrik=lambda *a: pytest.fail("darf nicht starten"))
        with pytest.raises(ValueError):
            k.starten(nummer, pin)
        assert k.stand()["phase"] == "bereit"

    def test_code_nur_wenn_einer_erwartet_wird(self, umgebung):
        with pytest.raises(ValueError):
            E.Kopplung().code("1234")


class TestCsv:
    def test_vorlage_wird_erkannt(self, umgebung):
        p = E.pruefe_csv(E.VORLAGEN["positionen"], E.VORLAGEN["buchungen"])
        assert p["positionen"] == 3 and p["buchungen"] == 3
        assert {"isin", "stueck", "kurs"} <= set(p["erkannt"]["positionen"])
        assert p["beispiel"][0]["isin"] == "IE00B4L5Y983" and not p["warnungen"]

    def test_ohne_isin_spalte_eine_klare_meldung(self, umgebung):
        with pytest.raises(ValueError, match="isin"):
            E.pruefe_csv("name;stueck\nApple;3\n")

    def test_speichern_stellt_die_quelle_um(self, umgebung):
        E.speichere_csv(E.VORLAGEN["positionen"], "")
        ordner = konfiguration().daten_verzeichnis / "csv"
        assert (ordner / "positionen.csv").is_file() and not (ordner / "buchungen.csv").exists()
        assert (ordner / "positionen.csv").stat().st_mode & 0o777 == 0o600
        z = E.zustand()
        assert z["quelle"] == "csv" and z["quelle_bereit"] and z["csv"]["positionen"] == 3

    def test_abruf_nimmt_dann_die_csv(self, umgebung):
        from portfolio_agent.abruf.csv_quelle import CSVQuelle
        from portfolio_agent.abruf.wahl import depotquelle
        E.speichere_csv(E.VORLAGEN["positionen"], E.VORLAGEN["buchungen"])
        quelle = depotquelle(konfiguration(), None)
        assert isinstance(quelle, CSVQuelle) and len(quelle.positionen()) == 3
