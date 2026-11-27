"""Der volle Abruf - der Ablauf, den Dienst und Knopf gemeinsam haben.

Bis der Knopf dazukam, stand dieser Ablauf nur im Skript. Zwei Abläufe
nebeneinander wären auseinandergelaufen, und der Unterschied fiele erst auf,
wenn die Zahlen vom Knopf andere sind als die vom Dienst. Geprüft wird hier
deshalb vor allem, dass die Entscheidungen an einer Stelle liegen.

Ohne Netz, ohne Datenbank: Zeiger und Quellen werden eingesetzt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pytest

from portfolio_agent.abruf.lauf import Laufergebnis
from portfolio_agent.abruf import tageslauf
from portfolio_agent.abruf.tageslauf import (
    UEBERLAPPUNG_TAGE, Vollzug, buchungen_ab, nachrichtenquellen)

TAG = date(2026, 9, 11)


@dataclass
class Konf:
    """Nur die Felder, auf die es hier ankommt."""

    sec_kontakt: str | None = None
    briefing_im_tageslauf: bool = False
    kommentar_modell: str | None = None
    anthropic_api_key: str | None = None
    ollama_adresse: str = "http://127.0.0.1:11434"


class TestBuchungsfenster:
    def test_eine_zahl_zaehlt_tage_zurueck(self):
        assert buchungen_ab(30, TAG) == TAG - timedelta(days=30)

    def test_null_heisst_alles_und_nicht_nichts(self):
        """Der Erstlauf braucht die volle Historie: ohne alle Käufe gibt es
        keine FIFO-Lage, und eine halbe wäre schlimmer als keine."""
        assert buchungen_ab(0, TAG) is None

    def test_ohne_angabe_zaehlt_die_juengste_buchung(self, monkeypatch):
        monkeypatch.setattr(tageslauf, "eine_zeile",
                            lambda *a, **k: {"datum": date(2026, 9, 1)})
        assert buchungen_ab(None, TAG) == date(2026, 9, 1) - timedelta(
            days=UEBERLAPPUNG_TAGE)

    def test_ohne_erfasste_buchung_wird_alles_geholt(self, monkeypatch):
        monkeypatch.setattr(tageslauf, "eine_zeile", lambda *a, **k: {"datum": None})
        assert buchungen_ab(None, TAG) is None

    def test_die_ueberlappung_steht_im_modul(self):
        """Abrechnungen werden nachträglich eingebucht; ohne Überlappung
        fehlten genau die."""
        assert UEBERLAPPUNG_TAGE == 7


class TestNachrichtenquellen:
    def test_ohne_sec_kontakt_nur_die_presse(self, monkeypatch):
        """Die SEC verlangt eine erreichbare Adresse im Kopf jeder Anfrage."""
        monkeypatch.setattr(tageslauf, "abfrage", lambda *a, **k: [])
        quellen = nachrichtenquellen(Konf(sec_kontakt=None))
        assert [q.schluessel for q in quellen] == ["google_news"]

    def test_ohne_zugeordnete_nummern_ebenfalls(self, monkeypatch):
        """Die Pflichtmeldungen kommen erst, wenn der Abschlussabruf die
        SEC-Nummern gefunden hat."""
        monkeypatch.setattr(tageslauf, "abfrage", lambda *a, **k: [])
        quellen = nachrichtenquellen(Konf(sec_kontakt="Wer Jemand wer@example.org"))
        assert [q.schluessel for q in quellen] == ["google_news"]

    def test_mit_kontakt_und_nummern_beide(self, monkeypatch):
        monkeypatch.setattr(tageslauf, "abfrage",
                            lambda *a, **k: [{"firmen_id": "ibm", "cik": 51143}])
        quellen = nachrichtenquellen(Konf(sec_kontakt="Wer Jemand wer@example.org"))
        assert [q.schluessel for q in quellen] == ["google_news", "sec_edgar"]


class TestVollzug:
    def test_die_antwort_traegt_die_zahlen_des_laufs(self):
        e = Laufergebnis(stichtag=TAG, schnappschuss_id=7, positionen=17,
                         kurspunkte=6293, fondsbestaende={"a": 100, "b": 113})
        d = Vollzug(ergebnis=e, neue_meldungen=2, neue_abschluesse=5).als_json()
        assert d["stichtag"] == "2026-09-11"
        assert d["erfolgreich"] is True
        assert d["positionen"] == 17
        assert d["kurspunkte"] == 6293
        assert d["fondsbestaende"] == 213
        assert d["neue_meldungen"] == 2
        assert d["neue_abschluesse"] == 5

    def test_ohne_schnappschuss_gilt_der_lauf_als_gescheitert(self):
        """Der Broker trägt den Schnappschuss. Fällt er aus, gibt es keinen -
        und das darf die Seite nicht als Erfolg anzeigen."""
        d = Vollzug(ergebnis=Laufergebnis(stichtag=TAG)).als_json()
        assert d["erfolgreich"] is False

    def test_warnungen_werden_durchgereicht(self):
        e = Laufergebnis(stichtag=TAG, warnungen=["Zu 4 Papieren fehlt die Kursreihe"])
        assert Vollzug(ergebnis=e).als_json()["warnungen"] == [
            "Zu 4 Papieren fehlt die Kursreihe"]


def test_die_reihenfolge_ist_fest(monkeypatch):
    """Presse nach Broker: die Nachrichtenquellen brauchen die Positionen von
    eben, sonst wissen sie nicht, wonach sie suchen sollen."""
    ablauf = []

    class Quelle:
        schluessel = "probe"

        def schliessen(self):
            ablauf.append("geschlossen")

    def abruf(quelle, **k):
        ablauf.append("broker")
        return Laufergebnis(stichtag=TAG, schnappschuss_id=1)

    monkeypatch.setattr(tageslauf, "fuehre_abruf_aus", abruf)
    monkeypatch.setattr(tageslauf, "nachrichtenquellen", lambda konf: [])
    monkeypatch.setattr(tageslauf, "hole_nachrichten",
                        lambda q, e: ablauf.append("presse") or 0)

    vollzug = tageslauf.voller_lauf(Konf(), Quelle(), stichtag=TAG,
                                    transaktionen_seit=None)
    assert ablauf == ["broker", "geschlossen", "presse"]
    assert vollzug.ergebnis.erfolgreich


def test_die_verbindung_wird_auch_nach_einem_fehler_geschlossen(monkeypatch):
    """Websocket und Ereignisschleife gehören geschlossen, auch wenn
    mittendrin etwas schiefgeht."""
    geschlossen = []

    class Quelle:
        schluessel = "probe"

        def schliessen(self):
            geschlossen.append(True)

    def abruf(quelle, **k):
        raise RuntimeError("Keine gültige Sitzung")

    monkeypatch.setattr(tageslauf, "fuehre_abruf_aus", abruf)
    with pytest.raises(RuntimeError, match="Keine gültige Sitzung"):
        tageslauf.voller_lauf(Konf(), Quelle(), stichtag=TAG, transaktionen_seit=None)
    assert geschlossen == [True]


class TestBriefingImLauf:
    """Das Briefing am Ende des Laufs - und sein eigener Schalter.

    Es ist der einzige Schritt, bei dem etwas ausser Haus geht, das nicht
    schon dort war: die Schlagzeilen gehen an ein Sprachmodell. Deshalb wird
    hier vor allem geprüft, wann er ausbleibt.
    """

    def _lauf(self, monkeypatch, konf, *, erfolgreich=True, geschrieben=None):
        class Quelle:
            schluessel = "probe"

            def schliessen(self):
                pass

        monkeypatch.setattr(tageslauf, "fuehre_abruf_aus", lambda q, **k: Laufergebnis(
            stichtag=TAG, schnappschuss_id=1 if erfolgreich else None))
        monkeypatch.setattr(tageslauf, "nachrichtenquellen", lambda konf: [])
        monkeypatch.setattr(tageslauf, "hole_nachrichten", lambda q, e: 0)
        if geschrieben is not None:
            monkeypatch.setattr(tageslauf, "schreibe_briefing",
                                lambda k, e, *, heute: geschrieben.append(heute) or "getan")
        return tageslauf.voller_lauf(konf, Quelle(), stichtag=TAG,
                                     transaktionen_seit=None)

    def test_ohne_schalter_bleibt_es_aus(self, monkeypatch):
        """Auch mit eingerichtetem Modell: ein Dienst, der jede Nacht
        unbeaufsichtigt Schlagzeilen verschickt, ist eine zweite Entscheidung."""
        geschrieben = []
        vollzug = self._lauf(monkeypatch, Konf(kommentar_modell="ollama:llama3.1"),
                             geschrieben=geschrieben)
        assert geschrieben == []
        assert vollzug.briefing is None

    def test_mit_schalter_wird_es_geschrieben(self, monkeypatch):
        geschrieben = []
        vollzug = self._lauf(monkeypatch, Konf(briefing_im_tageslauf=True),
                             geschrieben=geschrieben)
        assert geschrieben == [TAG]
        assert vollzug.briefing == "getan"

    def test_ohne_schnappschuss_gar_nicht(self, monkeypatch):
        """Ohne Gewichte keine Rangfolge - und ohne Schnappschuss keine Gewichte."""
        geschrieben = []
        vollzug = self._lauf(monkeypatch, Konf(briefing_im_tageslauf=True),
                             erfolgreich=False, geschrieben=geschrieben)
        assert geschrieben == []
        assert "kein Schnappschuss" in vollzug.briefing

    def test_es_steht_in_der_antwort(self):
        e = Laufergebnis(stichtag=TAG, schnappschuss_id=7)
        d = Vollzug(ergebnis=e, briefing="20 Geschichten aus 1 Tag(en)").als_json()
        assert d["briefing"] == "20 Geschichten aus 1 Tag(en)"


class TestSchreibeBriefing:
    """Was ``schreibe_briefing`` zurückgibt - immer einen Satz, nie eine Ausnahme."""

    def test_ohne_modell_sagt_es_warum(self):
        ergebnis = Laufergebnis(stichtag=TAG, schnappschuss_id=1)
        satz = tageslauf.schreibe_briefing(Konf(), ergebnis, heute=TAG)
        assert "nicht geschrieben" in satz and "KOMMENTAR_MODELL" in satz
        assert ergebnis.warnungen == []

    def test_ein_stummes_modell_ist_eine_warnung_kein_abbruch(self, monkeypatch):
        """Die Zahlen des Laufs stehen dann alle - nur der Text fehlt."""
        from portfolio_agent.kommentar import briefing as briefingmodul

        class Modell:
            name = "probe"

            def antworte(self, system, prompt):
                raise RuntimeError("Zeitüberschreitung")

        monkeypatch.setattr("portfolio_agent.kommentar.modell.modell_aus_konfiguration",
                            lambda *a, **k: (Modell(), None))
        monkeypatch.setattr(briefingmodul, "letztes_briefing", lambda: None)
        monkeypatch.setattr(briefingmodul, "briefinglage", lambda *a, **k: (
            briefingmodul.Briefinglage(eingaben={"meldungen": [{"firma": "IBM"}]})))
        ergebnis = Laufergebnis(stichtag=TAG, schnappschuss_id=1)
        satz = tageslauf.schreibe_briefing(Konf(kommentar_modell="probe"), ergebnis,
                                           heute=TAG)
        assert satz == "fehlgeschlagen"
        assert any("Modell antwortet nicht" in w for w in ergebnis.warnungen)

    def test_ohne_geschichten_wird_nichts_geschrieben(self, monkeypatch):
        """Ein Briefing über null Meldungen wäre ein Text über nichts."""
        from portfolio_agent.kommentar import briefing as briefingmodul

        monkeypatch.setattr("portfolio_agent.kommentar.modell.modell_aus_konfiguration",
                            lambda *a, **k: (object(), None))
        monkeypatch.setattr(briefingmodul, "letztes_briefing", lambda: None)
        monkeypatch.setattr(briefingmodul, "briefinglage", lambda *a, **k:
                            briefingmodul.Briefinglage(eingaben={"meldungen": []}))
        ergebnis = Laufergebnis(stichtag=TAG, schnappschuss_id=1)
        assert "nichts zu briefen" in tageslauf.schreibe_briefing(
            Konf(kommentar_modell="probe"), ergebnis, heute=TAG)
