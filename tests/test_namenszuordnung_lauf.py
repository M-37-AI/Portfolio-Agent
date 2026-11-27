"""Der Abrufschritt, der Namen zu ISINs macht - gegen eine gespielte Quelle.

Geprueft wird hier nicht die Auswahl (das tut ``test_namenssuche``), sondern
das Verhalten drumherum: dass in Runden gefragt wird statt Firma fuer Firma,
dass eine Firma mit Treffer nicht noch einmal kuerzer gefragt wird, und dass
die Stammdaten nur dort nachgeholt werden, wo der Name allein nicht reicht.

Das Ganze laeuft ohne Datenbank und ohne Netz.
"""

from __future__ import annotations

from portfolio_agent.abruf.lauf import _belege_namen
from portfolio_agent.abruf.quelle import Namensquelle, RohStammdaten, RohSuchtreffer


class GespielteQuelle:
    """Eine Quelle, die vorgegebene Antworten gibt und mitschreibt.

    Der Mitschrieb ist der eigentliche Pruefgegenstand: an ihm laesst sich
    ablesen, wie oft und womit gefragt wurde.
    """

    schluessel = "gespielt"

    def __init__(self, antworten: dict, stammdaten: dict | None = None) -> None:
        self._antworten = antworten
        self._stammdaten = stammdaten or {}
        self.suchrunden: list[list[str]] = []
        self.stammabfragen: list[list[str]] = []

    def suche(self, begriffe: list[str]) -> dict[str, list[RohSuchtreffer]]:
        self.suchrunden.append(list(begriffe))
        return {b: self._antworten.get(b, []) for b in begriffe}

    def stammdaten(self, isins: list[str]) -> dict[str, RohStammdaten]:
        self.stammabfragen.append(list(isins))
        return {i: self._stammdaten[i] for i in isins if i in self._stammdaten}


def zeile(firmen_id: str, rohtext: str, land: str | None = None) -> dict:
    return {"firmen_id": firmen_id, "rohtext_name": rohtext, "land_roh": land}


def treffer(name: str, isin: str, *laender: str) -> RohSuchtreffer:
    return RohSuchtreffer(name=name, isin=isin, laender=frozenset(laender))


def test_die_quelle_erfuellt_die_schnittstelle():
    assert isinstance(GespielteQuelle({}), Namensquelle)


def test_eine_runde_fuer_alle_statt_einer_je_firma():
    """Gebuendelt fragen ist der Unterschied zwischen 3 und 3 mal n Anfragen.

    Einzeln waere es dieselbe Menge Anfragen in schlechterer Reihenfolge: eine
    Verbindung, hundertsechsundsechzig Rundlaeufe.
    """
    quelle = GespielteQuelle({
        "APPLE": [treffer("Apple", "US0378331005", "USA")],
        "NVIDIA": [treffer("NVIDIA", "US67066G1040", "USA")],
    })
    gefunden, offen = _belege_namen(quelle, [
        zeile("apple", "APPLE", "Vereinigte Staaten"),
        zeile("nvidia", "NVIDIA", "Vereinigte Staaten"),
    ])

    assert len(quelle.suchrunden) == 1
    assert sorted(quelle.suchrunden[0]) == ["APPLE", "NVIDIA"]
    assert {f: t.isin for f, t in gefunden.items()} == {
        "apple": "US0378331005", "nvidia": "US67066G1040"}
    assert not offen


def test_wer_getroffen_hat_wird_nicht_kuerzer_gefragt():
    """Sonst faengt die kuerzere Anfrage Namensvettern fuer bereits Geklaertes."""
    quelle = GespielteQuelle({
        "COSTCO WHOLESALE": [],
        "COSTCO": [treffer("Costco", "US22160K1051", "USA")],
        "APPLE": [treffer("Apple", "US0378331005", "USA")],
    })
    _belege_namen(quelle, [
        zeile("costco", "COSTCO WHOLESALE CORP", "Vereinigte Staaten"),
        zeile("apple", "APPLE", "Vereinigte Staaten"),
    ])

    assert quelle.suchrunden[0] == ["APPLE", "COSTCO WHOLESALE"]
    # Zweite Runde nur noch fuer Costco - Apple ist erledigt.
    assert quelle.suchrunden[1] == ["COSTCO"]


def test_ohne_treffer_bleibt_der_grund_stehen():
    quelle = GespielteQuelle({"ADVANCED MICRO DEVICES": [], "ADVANCED MICRO": []})
    gefunden, offen = _belege_namen(
        quelle, [zeile("amd", "ADVANCED MICRO DEVICES", "Vereinigte Staaten")])

    assert not gefunden
    assert offen["amd"].begruendung
    assert offen["amd"].isin is None


def test_stammdaten_werden_nur_bei_gleichstand_geholt():
    """Ein eindeutiger Treffer braucht keine zweite Abfrage.

    Die Stammdaten kosten einen weiteren Rundlauf. Sie zu holen, wo der Name
    schon entschieden hat, waere Verkehr ohne Erkenntnis.
    """
    quelle = GespielteQuelle({"APPLE": [treffer("Apple", "US0378331005", "USA")]})
    _belege_namen(quelle, [zeile("apple", "APPLE", "Vereinigte Staaten")])
    assert quelle.stammabfragen == []


def test_bei_gleichstand_entscheidet_das_nachgeholte_sitzland():
    """Broadcom heisst zweimal Broadcom: Aktie und kanadisches CDR.

    Der Name entscheidet nicht, das Land der Suchmarken auch nicht - erst das
    Sitzland aus den Stammdaten trennt beide. Genau dafuer gibt es die zweite
    Abfrage, und nur dafuer.
    """
    quelle = GespielteQuelle(
        antworten={"BROADCOM": [
            treffer("Broadcom", "US11135F1012", "USA"),
            treffer("Broadcom", "CA11134P1009", "USA"),
        ]},
        stammdaten={
            "US11135F1012": RohStammdaten(isin="US11135F1012", name="Broadcom",
                                          sitzland="US"),
            "CA11134P1009": RohStammdaten(isin="CA11134P1009", name="Broadcom",
                                          sitzland="US"),
        },
    )
    gefunden, offen = _belege_namen(
        quelle, [zeile("broadcom", "BROADCOM INC", "Vereinigte Staaten")])

    assert quelle.stammabfragen == [["US11135F1012", "CA11134P1009"]]
    assert gefunden["broadcom"].isin == "US11135F1012"
    assert not offen


def test_ohne_stammdaten_bleibt_der_gleichstand_ein_gleichstand():
    """Antwortet die Quelle nicht, wird nicht ersatzweise geraten."""
    quelle = GespielteQuelle(antworten={"BROADCOM": [
        treffer("Broadcom", "US11135F1012", "USA"),
        treffer("Broadcom", "CA11134P1009", "USA"),
    ]})
    gefunden, offen = _belege_namen(
        quelle, [zeile("broadcom", "BROADCOM INC", "Vereinigte Staaten")])

    assert not gefunden
    assert "broadcom" in offen


def test_eine_quelle_ohne_suche_wird_uebergangen():
    """Ein CSV-Import kann nicht suchen - und soll daran nicht scheitern."""
    from portfolio_agent.abruf.lauf import ordne_namen_zu

    class OhneSuche:
        schluessel = "csv"

    assert ordne_namen_zu(OhneSuche()) == 0
