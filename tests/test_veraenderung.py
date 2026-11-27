"""Was sich zwischen zwei Ständen geändert hat.

Geprüft wird vor allem die eine Sache, die eine solche Aufstellung wertlos
machen würde: eine Zerlegung, die die Summe verfehlt. Wenn Kurs- und
Mengenanteil sich nicht exakt zur Wertänderung addieren, ist jede Aussage
darüber, "woran es lag", geraten.

Ohne Datenbank, ohne Netz.
"""

from __future__ import annotations

from decimal import Decimal as D

import pytest

from portfolio_agent.veraenderung import (
    NENNSCHWELLE_EUR, STUECKSCHWELLE, Stand, als_json, vergleiche)


def s(isin, name, stueck, kurs) -> Stand:
    """Eine Position; der Wert ist Stück mal Kurs, wie im Bestand auch."""
    return Stand(isin, name, D(str(stueck)), D(str(kurs)),
                 D(str(stueck)) * D(str(kurs)))


class TestZerlegung:
    def test_ein_reiner_kursgewinn_hat_keinen_mengenanteil(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 10, 110)])
        w = v.wandel[0]
        assert w.art == "kurs"
        assert w.kursanteil == D(100)
        assert w.mengenanteil == D(0)

    def test_ein_reiner_nachkauf_hat_keinen_kursanteil(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 15, 100)])
        w = v.wandel[0]
        assert w.art == "aufstockung"
        assert w.kursanteil == D(0)
        assert w.mengenanteil == D(500)

    def test_kauf_und_kurs_zusammen_werden_getrennt(self):
        """200 Euro mehr koennen ein Anstieg sein oder ein Nachkauf - das ist
        derselbe Betrag und eine voellig andere Nachricht."""
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 12, 110)])
        w = v.wandel[0]
        assert w.kursanteil == D(100)      # 10 Stueck * 10 Euro Kursplus
        assert w.mengenanteil == D(220)    # 2 Stueck zum neuen Kurs
        assert w.wertaenderung == D(320)

    @pytest.mark.parametrize("stueck_b, kurs_b", [
        (10, 110), (12, 110), (8, 90), (10, 90), (0.5, 333.33), (7, 142.857),
    ])
    def test_die_zerlegung_trifft_die_summe_immer(self, stueck_b, kurs_b):
        """Die Probe: Kurs plus Menge ist die Wertänderung, auf den Cent.

        Ohne Nennschwelle, denn geprüft wird hier die Zerlegung und nicht die
        Frage, ab wann eine Bewegung erwähnenswert ist - der letzte Fall liegt
        absichtlich einen Zehntelcent auseinander.
        """
        v = vergleiche([s("X", "Alpha", 10, 100)],
                       [s("X", "Alpha", stueck_b, kurs_b)], schwelle=D(0))
        w = v.wandel[0]
        assert w.kursanteil + w.mengenanteil == w.wertaenderung

    def test_auch_ueber_das_ganze_depot(self):
        vorher = [s("A", "Alpha", 10, 100), s("B", "Beta", 5, 40),
                  s("C", "Gamma", 3, 70)]
        nachher = [s("A", "Alpha", 12, 110), s("B", "Beta", 5, 38),
                   s("D", "Delta", 2, 50)]
        v = vergleiche(vorher, nachher)
        assert v.kursanteil + v.mengenanteil == v.wertaenderung


class TestArten:
    def test_ein_neues_papier_ist_ein_zugang(self):
        v = vergleiche([], [s("X", "Alpha", 10, 100)])
        assert v.wandel[0].art == "zugang"

    def test_ein_verschwundenes_ist_ein_abgang(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [])
        assert v.wandel[0].art == "abgang"

    def test_ein_zugang_hat_keinen_kursanteil(self):
        """Was vorher nicht da war, kann nicht gestiegen sein."""
        v = vergleiche([], [s("X", "Alpha", 10, 100)])
        assert v.wandel[0].kursanteil == D(0)
        assert v.wandel[0].mengenanteil == D(1000)

    def test_weniger_stuecke_sind_ein_abbau(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 4, 100)])
        assert v.wandel[0].art == "abbau"

    def test_bruchstuecke_aus_sparplaenen_sind_kein_ereignis(self):
        """Unter der Stueckschwelle ist es Rundung, kein Kauf."""
        winzig = float(STUECKSCHWELLE) / 2
        v = vergleiche([s("X", "Alpha", 10, 100)],
                       [s("X", "Alpha", 10 + winzig, 110)])
        assert v.wandel[0].art == "kurs"


class TestSchwelle:
    def test_kleinkram_wird_gezaehlt_statt_genannt(self):
        """Bei 181 Firmen bewegt sich immer irgendwo ein Cent; eine Liste, in
        der alles steht, sagt nichts."""
        vorher = [s(f"P{i}", f"Pos {i}", 10, 100) for i in range(20)]
        nachher = [s(f"P{i}", f"Pos {i}", 10, 100.01) for i in range(20)]
        v = vergleiche(vorher, nachher)
        assert v.wandel == []
        assert v.unter_schwelle == 20

    def test_was_darueber_liegt_steht_drin(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 10, 101)])
        assert len(v.wandel) == 1

    def test_die_schwelle_steht_im_modul(self):
        assert NENNSCHWELLE_EUR == D("1")


class TestReihenfolge:
    def test_die_groesste_bewegung_steht_vorn(self):
        vorher = [s("A", "Alpha", 10, 100), s("B", "Beta", 10, 100)]
        nachher = [s("A", "Alpha", 10, 105), s("B", "Beta", 10, 140)]
        v = vergleiche(vorher, nachher)
        assert [w.isin for w in v.wandel] == ["B", "A"]

    def test_ein_grosser_verlust_steht_auch_vorn(self):
        """Sortiert wird nach Betrag, nicht nach Vorzeichen - ein Einbruch ist
        die wichtigere Nachricht als ein kleiner Gewinn."""
        vorher = [s("A", "Alpha", 10, 100), s("B", "Beta", 10, 100)]
        nachher = [s("A", "Alpha", 10, 110), s("B", "Beta", 10, 40)]
        v = vergleiche(vorher, nachher)
        assert v.wandel[0].isin == "B"

    def test_treiber_sind_nur_die_mit_kursanteil(self):
        vorher = [s("A", "Alpha", 10, 100)]
        nachher = [s("A", "Alpha", 10, 100), s("B", "Beta", 10, 100)]
        v = vergleiche(vorher, nachher)
        assert [w.isin for w in v.bewegungen] == ["B"]
        assert v.treiber == []


class TestQuoten:
    def test_die_kursquote_bezieht_sich_auf_den_alten_wert(self):
        v = vergleiche([s("X", "Alpha", 10, 100)], [s("X", "Alpha", 10, 125)])
        assert v.wandel[0].kursquote == D("0.25")

    def test_ohne_alten_wert_gibt_es_keine_quote(self):
        """Eine Rendite auf null ist keine Zahl, sondern eine Division."""
        v = vergleiche([], [s("X", "Alpha", 10, 100)])
        assert v.wandel[0].kursquote is None
        assert vergleiche([], [s("X", "Alpha", 10, 100)]).quote is None


class TestAntwort:
    def test_die_antwort_trennt_bewegung_von_kurs(self):
        vorher = [s("A", "Alpha", 10, 100), s("B", "Beta", 10, 100)]
        nachher = [s("A", "Alpha", 14, 100), s("B", "Beta", 10, 130)]
        d = als_json(vergleiche(vorher, nachher))
        assert [b["name"] for b in d["bewegungen"]] == ["Alpha"]
        assert [t["name"] for t in d["treiber"]] == ["Beta"]
        assert d["mengenanteil"] == 400.0
        assert d["kursanteil"] == 300.0

    def test_die_treiberliste_ist_gedeckelt(self):
        vorher = [s(f"P{i}", f"Pos {i}", 10, 100) for i in range(30)]
        nachher = [s(f"P{i}", f"Pos {i}", 10, 100 + i + 1) for i in range(30)]
        assert len(als_json(vergleiche(vorher, nachher), hoechstzahl=5)["treiber"]) == 5

    def test_ohne_unterschied_bleibt_die_liste_leer(self):
        gleich = [s("A", "Alpha", 10, 100)]
        d = als_json(vergleiche(gleich, list(gleich)))
        assert d["wertaenderung"] == 0.0
        assert d["bewegungen"] == [] and d["treiber"] == []


def test_kein_bezeichner_in_sql_traegt_einen_umlaut():
    """Die Gegenprobe zu einem Fehler, der teuer war.

    Der Umlautlauf über die angezeigten Texte hat zwei SQL-Bezeichner
    miterwischt: eine Spalte und den Namen eines Zwischenschritts. Die Spalte
    ließ einen Endpunkt mit 500 abbrechen, und auffallen konnte das nur, wenn
    jemand genau diese Seite öffnet.

    Geprüft wird deshalb an der Wurzel: in einer Zeichenkette, die nach SQL
    aussieht, hat ein Umlaut nichts zu suchen. In Werten schon - aber die
    stehen im Projekt durchweg als Parameter daneben, nie im Text.
    """
    import io
    import re
    import tokenize
    from pathlib import Path

    sql = re.compile(r"\b(select|insert into|update|delete from)\b", re.I)
    umlaut = re.compile(r"[äöüÄÖÜß]")
    wurzel = Path(__file__).resolve().parent.parent / "src"

    gefunden = []
    for datei in sorted(wurzel.rglob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        for marke in tokenize.generate_tokens(io.StringIO(quelle).readline):
            if marke.type != tokenize.STRING or not sql.search(marke.string):
                continue
            if umlaut.search(marke.string):
                gefunden.append(f"{datei.name}:{marke.start[0]}")
    assert not gefunden, f"Umlaut in einer SQL-Zeichenkette: {', '.join(gefunden)}"
