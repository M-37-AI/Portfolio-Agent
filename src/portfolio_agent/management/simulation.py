"""Was eine neue Position mit der Aufstellung macht - vorher, nachher, Abstand.

Die Frage vor einem Kauf ist nicht, ob die Firma gut ist. Das ist eine andere
Frage, und dieses Programm beantwortet sie nicht. Die Frage hier ist: Was
macht dieser Kauf mit dem, was schon da liegt? Wird die Streuung breiter oder
enger? Wächst das Land, das ohnehin schon vier Fünftel trägt? Rutscht das
Thema über seine Schwelle?

**Was gerechnet wird und was nicht.** Gewichte, Anteile und Gruppen lassen
sich für den Zustand nach dem Kauf vollständig ausrechnen: sie folgen aus
Beträgen. Schwankung und Gleichlauf nicht - dafür bräuchte es die Kursreihe
der neuen Position und ihre Korrelation zu allem übrigen, und beides liegt
vor einem Kauf nicht vor.

Also steht bei jedem Feld, ob es neu gerechnet oder übernommen wurde. Eine
Zahl, die sich nicht geändert hat, weil sie sich nicht ändern konnte, sieht
sonst aus wie eine Zahl, die sich nicht geändert hat, weil nichts geschah.

**Ein Fonds wird durchgeschaut, wenn wir wissen, was drinsteckt.** Sonst
zählt er als ein Posten, und das steht dabei: Ein Welt-ETF, der als eine
Position in einem Land geführt wird, verschöbe jede Aussage über Streuung ins
Gegenteil.

**Der Betrag braucht einen Bezugspunkt.** Eine Zahl allein - "nach dem Kauf
86,2 % in den Vereinigten Staaten" - sagt nicht, ob 2.000 Euro viel sind.
Deshalb drei Dinge dazu: welches Gewicht die Position danach hätte, welche
Regeln durch den Kauf reißen oder aufhören zu reißen, und ab welchem Betrag
die erste Regel kippt. Das letzte beantwortet die Frage, die der Betrag
eigentlich stellt: wieviel geht, bevor etwas anschlägt.

**Angenommen wird frisches Geld.** Das Depot wächst um den Betrag; nichts
wird verkauft. Wer stattdessen umschichten will, liest die Zahlen anders, und
deshalb steht die Annahme bei jeder Rechnung dabei.

Kein Netz, keine Datenbank, kein Zustand.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .risiko import als_json as profil_als_json
from .risiko import risikoprofil

#: Wie die Felder des Risikoprofils auf die Simulation reagieren. "gerechnet"
#: heisst, der Wert folgt aus Betraegen und wurde neu bestimmt; "uebernommen"
#: heisst, er braeuchte Kursreihen, die es vor einem Kauf nicht gibt.
FELDLAGE: dict[str, str] = {
    "konzentration": "gerechnet",
    "einseitigkeit": "gerechnet",
    "substanz": "gerechnet",
    "schwankung": "teilweise",   # Beta gerechnet, Jahresschwankung übernommen
    "gleichlauf": "uebernommen",
}


@dataclass(frozen=True)
class Posten:
    """Eine Firma im Depot, so wie die Durchschau sie sieht."""

    schluessel: str
    name: str
    wert_eur: float
    sektor: str | None = None
    land: str | None = None
    thema: str | None = None
    beta: float | None = None
    #: True, wenn die Firma Jahresverlust schreibt; None, wenn unbekannt.
    verlust: bool | None = None


@dataclass(frozen=True)
class NeuePosition:
    """Was gekauft werden soll, und was darüber bekannt ist."""

    name: str
    betrag_eur: float
    #: "aktie" oder "fonds". Ein Fonds ohne Bestandteile zählt als ein Posten.
    art: str = "aktie"
    sektor: str | None = None
    land: str | None = None
    thema: str | None = None
    beta: float | None = None
    verlust: bool | None = None
    #: Für einen Fonds: die Firmen darin, mit ihrem Anteil am Fonds (0..1).
    bestandteile: tuple[Posten, ...] = ()
    #: Kennung, falls die Position schon im Depot liegt - dann wird aufgestockt.
    schluessel: str | None = None


@dataclass(frozen=True)
class Wert:
    """Eine Kennzahl vorher und nachher."""

    name: str
    vorher: float | None
    nachher: float | None
    einheit: str = "%"
    #: "gerechnet" oder "uebernommen" - siehe FELDLAGE.
    lage: str = "gerechnet"
    #: Zusatz zur Beschriftung, etwa der Name der grössten Gruppe.
    bemerkung_vorher: str = ""
    bemerkung_nachher: str = ""

    @property
    def abstand(self) -> float | None:
        if self.vorher is None or self.nachher is None:
            return None
        return round(self.nachher - self.vorher, 4)


@dataclass
class Vergleich:
    werte: list[Wert]
    profil_vorher: dict[str, Any]
    profil_nachher: dict[str, Any]
    hinweise: list[str] = field(default_factory=list)
    #: Die groessten neuen Posten, zur Kontrolle. Gekappt, deshalb steht die
    #: volle Zahl daneben - sonst hiesse es "eingerechnet als 12 Posten",
    #: wenn es 94 waren.
    zugang: list[dict[str, Any]] = field(default_factory=list)
    zugang_gesamt: int = 0
    #: Welches Gewicht die neue Position danach hätte.
    gewicht_danach: float = 0.0
    #: Wieviel des Betrags in Firmen fliesst, die schon im Depot liegen.
    ueberschneidung: float = 0.0
    regeln_neu_gerissen: list[str] = field(default_factory=list)
    regeln_geheilt: list[str] = field(default_factory=list)
    regeln_weiter_gerissen: list[str] = field(default_factory=list)
    #: Ab welchem Betrag welche heute erfüllte Regel kippt.
    spielraum: list[dict[str, Any]] = field(default_factory=list)


def _gruppen(posten: list[Posten], achse: str) -> dict[str, float]:
    summe: dict[str, float] = {}
    for p in posten:
        schluessel = getattr(p, achse)
        if schluessel:
            summe[schluessel] = summe.get(schluessel, 0.0) + p.wert_eur
    return summe


def _spitze(posten: list[Posten], achse: str, gesamt: float) -> tuple[str, float] | None:
    gruppen = _gruppen(posten, achse)
    if not gruppen or not gesamt:
        return None
    name = max(gruppen, key=lambda s: gruppen[s])
    return name, gruppen[name] / gesamt


def _effektive_anzahl(anteile: list[float]) -> float | None:
    """Wieviele gleich grosse Positionen dieselbe Streuung ergäben.

    Der Kehrwert der Summe der quadrierten Anteile - dieselbe Rechnung wie in
    ``kennzahlen.rechne_konzentration``, hier auf Fliesskommazahlen, weil die
    Simulation ohnehin mit geschätzten Beträgen arbeitet.
    """
    quadrate = sum(a * a for a in anteile if a > 0)
    return round(1 / quadrate, 1) if quadrate else None


def _zusammenlegen(posten: list[Posten]) -> list[Posten]:
    """Dieselbe Firma zweimal - direkt und über einen Fonds - ist eine."""
    nach_schluessel: dict[str, Posten] = {}
    for p in posten:
        vorhanden = nach_schluessel.get(p.schluessel)
        if vorhanden is None:
            nach_schluessel[p.schluessel] = p
            continue
        nach_schluessel[p.schluessel] = Posten(
            schluessel=p.schluessel, name=vorhanden.name,
            wert_eur=vorhanden.wert_eur + p.wert_eur,
            sektor=vorhanden.sektor or p.sektor, land=vorhanden.land or p.land,
            thema=vorhanden.thema or p.thema,
            beta=vorhanden.beta if vorhanden.beta is not None else p.beta,
            verlust=vorhanden.verlust if vorhanden.verlust is not None else p.verlust,
        )
    return list(nach_schluessel.values())


def zugang(neu: NeuePosition) -> list[Posten]:
    """Die neue Position als Liste von Posten - durchgeschaut, wo möglich.

    Ein Fonds mit bekannten Bestandteilen wird auf sie verteilt; die Anteile
    werden auf ihre Summe normiert, damit ein unvollständiger Bestand nicht
    stillschweigend Geld verschwinden lässt.
    """
    if neu.art == "fonds" and neu.bestandteile:
        summe = sum(b.wert_eur for b in neu.bestandteile)
        if summe > 0:
            return [Posten(schluessel=b.schluessel, name=b.name,
                           wert_eur=neu.betrag_eur * b.wert_eur / summe,
                           sektor=b.sektor, land=b.land, thema=b.thema,
                           beta=b.beta, verlust=b.verlust)
                    for b in neu.bestandteile]
    return [Posten(schluessel=neu.schluessel or f"neu:{neu.name}", name=neu.name,
                   wert_eur=neu.betrag_eur, sektor=neu.sektor, land=neu.land,
                   thema=neu.thema, beta=neu.beta, verlust=neu.verlust)]


def _kennzahlen(posten: list[Posten], gesamt: float) -> dict[str, Any]:
    """Die Eingaben, die das Risikoprofil von der Durchschau erwartet."""
    anteile = sorted((p.wert_eur / gesamt for p in posten if p.wert_eur > 0), reverse=True)
    groesster = max(posten, key=lambda p: p.wert_eur) if posten else None
    spitzen = {}
    for achse in ("land", "sektor"):
        spitze = _spitze(posten, achse, gesamt)
        if spitze:
            spitzen[achse] = {"name": spitze[0], "gewicht": spitze[1],
                              "firmen": sum(1 for p in posten
                                            if getattr(p, achse) == spitze[0])}
    return {
        "firmen": len(posten),
        "effektive_anzahl": _effektive_anzahl(anteile),
        "groesste_firma": ({"name": groesster.name, "gewicht": groesster.wert_eur / gesamt}
                           if groesster else None),
        "top_fuenf": sum(anteile[:5]) if anteile else None,
        "spitzen": spitzen,
    }


def _management(posten: list[Posten], gesamt: float, vorher: dict[str, Any],
                ) -> dict[str, Any]:
    """Die Managementlage nach dem Kauf - neu, wo es geht, sonst übernommen."""
    mit_beta = [p for p in posten if p.beta is not None]
    beta_summe = sum(p.wert_eur * p.beta for p in mit_beta)
    beta_gewicht = sum(p.wert_eur for p in mit_beta)
    verlust = sum(p.wert_eur for p in posten if p.verlust)
    bekannt = sum(p.wert_eur for p in posten if p.verlust is not None)
    spitze_thema = _spitze(posten, "thema", gesamt)

    return {
        **vorher,
        "vorhanden": True,
        "beta": {"wert": (beta_summe / beta_gewicht) if beta_gewicht else None,
                 "abdeckung": beta_gewicht / gesamt if gesamt else 0.0},
        "verlustschreiber": {"gewicht": verlust / gesamt if gesamt else 0.0,
                             "abdeckung": bekannt / gesamt if gesamt else 0.0},
        "groesstes_thema": ({"name": spitze_thema[0], "gewicht": spitze_thema[1]}
                            if spitze_thema else None),
    }


#: Welche Depotregeln der Kauf überhaupt verschiebt. Kassenreichweite und
#: Gleichlauf stehen nicht darin: sie werden übernommen, und eine Regel als
#: "bleibt gerissen" zu melden, die gar nicht nachgerechnet wurde, wäre eine
#: Aussage über etwas, das hier niemand geprüft hat.
SIMULIERTE_REGELN = ("klumpen", "spitze_land", "spitze_sektor", "streuung",
                     "thema", "beta", "verlustschreiber")


def regelstand(kennzahlen: dict[str, Any],
               management: dict[str, Any]) -> dict[str, tuple[str, bool]]:
    """Welche Depotregeln dieser Zustand erfüllt - je Regel Name und Befund.

    Benutzt die Regeln des Regelwerks unverändert, damit Schwelle und
    Benennung an einer Stelle stehen. Die Klumpenregel kommt dort aus der
    Durchschau und nicht aus den Kennzahlen; sie wird hier mit derselben
    Konvention auf das größte Gewicht angewandt.

    Regeln ohne Befund (nichts gepflegt, nichts klassifiziert) fehlen. Sie
    später als "erfüllt" zu zählen, hiesse Unwissen als Entwarnung zu lesen.
    """
    from ..befunde import KLUMPEN_SCHWELLE, risikoregeln, strukturregeln

    erlaubt = set(SIMULIERTE_REGELN)
    stand: dict[str, tuple[str, bool]] = {}
    for regel in strukturregeln(kennzahlen) + risikoregeln(management):
        if regel.schluessel in erlaubt and regel.bestanden is not None:
            stand[regel.schluessel] = (regel.name, regel.bestanden)

    groesste = (kennzahlen.get("groesste_firma") or {}).get("gewicht")
    if groesste is not None:
        stand["klumpen"] = (f"Keine Firma ab {float(KLUMPEN_SCHWELLE) * 100:.0f} %",
                            groesste < float(KLUMPEN_SCHWELLE))
    return stand


#: Wie weit über den eingegebenen Betrag hinaus nach dem ersten Anschlag
#: gesucht wird, als Vielfaches des heutigen Depotwerts. Darüber hinaus ist
#: die Frage keine mehr: wer das Zehnfache seines Depots in eine Position
#: legt, hat kein Depot mehr, sondern eine Position.
SPIELRAUM_GRENZE = 10.0
#: Wieviele Beträge abgetastet werden. Abgetastet und nicht halbiert, weil
#: nicht jede Regel gleichmässig kippt: eine neue Firma verbreitert die
#: Streuung zuerst und verengt sie erst, wenn sie gross genug ist.
SPIELRAUM_SCHRITTE = 90


def spielraum(bestand: list[Posten], neu: NeuePosition,
              management: dict[str, Any] | None = None,
              grenze: float = SPIELRAUM_GRENZE) -> list[dict[str, Any]]:
    """Ab welchem Betrag welche Regel kippt - für die, die heute erfüllt sind.

    Für jede Regel der kleinste abgetastete Betrag, bei dem sie reisst. Regeln,
    die heute schon reissen, stehen nicht darin: für sie ist die Frage nicht
    "ab wann", sondern "wieviel schlimmer", und das zeigt der Vergleich.
    """
    management = dict(management or {"vorhanden": True})
    alt = _zusammenlegen(bestand)
    gesamt = sum(p.wert_eur for p in alt)
    if not gesamt:
        return []

    heute = regelstand(_kennzahlen(alt, gesamt), _management(alt, gesamt, management))
    offen = {schluessel for schluessel, (_, erfuellt) in heute.items() if erfuellt}
    if not offen:
        return []

    gefunden: list[dict[str, Any]] = []
    for schritt in range(1, SPIELRAUM_SCHRITTE + 1):
        # Geometrisch abgetastet: nahe null dicht, weiter oben grob - eine
        # Regel, die bei 300 Euro kippt, will genauer benannt sein als eine,
        # die bei 90.000 kippt.
        anteil = grenze ** (schritt / SPIELRAUM_SCHRITTE) - 1
        betrag = gesamt * anteil
        if betrag <= 0:
            continue
        probe = NeuePosition(
            name=neu.name, betrag_eur=betrag, art=neu.art, sektor=neu.sektor,
            land=neu.land, thema=neu.thema, beta=neu.beta, verlust=neu.verlust,
            bestandteile=neu.bestandteile, schluessel=neu.schluessel)
        jung = _zusammenlegen(alt + zugang(probe))
        gesamt_neu = gesamt + betrag
        stand = regelstand(_kennzahlen(jung, gesamt_neu),
                           _management(jung, gesamt_neu, management))
        for schluessel in sorted(offen):
            eintrag = stand.get(schluessel)
            if eintrag and not eintrag[1]:
                gefunden.append({"regel": eintrag[0], "schluessel": schluessel,
                                 "ab_betrag_eur": round(betrag, -1),
                                 "ab_anteil": betrag / gesamt_neu})
                offen.discard(schluessel)
        if not offen:
            break
    return gefunden


def simuliere(bestand: list[Posten], neu: NeuePosition,
              management: dict[str, Any] | None = None) -> Vergleich:
    """Das Depot vor und nach dem Kauf, Feld für Feld.

    ``management`` ist die gemessene Lage von heute; daraus werden die Felder
    übernommen, die sich ohne Kursreihe der neuen Position nicht neu rechnen
    lassen (Jahresschwankung, Gleichlauf).
    """
    management = dict(management or {"vorhanden": True})
    alt = _zusammenlegen(bestand)
    gesamt_alt = sum(p.wert_eur for p in alt)
    neue = zugang(neu)
    jung = _zusammenlegen(alt + neue)
    gesamt_neu = gesamt_alt + neu.betrag_eur

    if not gesamt_alt or not gesamt_neu:
        return Vergleich(werte=[], profil_vorher={}, profil_nachher={},
                         hinweise=["Ohne Depotwert lässt sich nichts vergleichen."])

    k_alt = _kennzahlen(alt, gesamt_alt)
    k_neu = _kennzahlen(jung, gesamt_neu)
    m_alt = _management(alt, gesamt_alt, management)
    m_neu = _management(jung, gesamt_neu, management)

    def spitzenwert(k: dict, achse: str) -> tuple[float | None, str]:
        eintrag = (k.get("spitzen") or {}).get(achse)
        return (eintrag["gewicht"], eintrag["name"]) if eintrag else (None, "")

    land_alt, land_alt_name = spitzenwert(k_alt, "land")
    land_neu, land_neu_name = spitzenwert(k_neu, "land")
    sektor_alt, sektor_alt_name = spitzenwert(k_alt, "sektor")
    sektor_neu, sektor_neu_name = spitzenwert(k_neu, "sektor")
    thema_alt = (m_alt.get("groesstes_thema") or {})
    thema_neu = (m_neu.get("groesstes_thema") or {})

    werte = [
        Wert("Depotwert", gesamt_alt, gesamt_neu, einheit="EUR"),
        Wert("Firmen", float(len(alt)), float(len(jung)), einheit=""),
        Wert("Effektive Anzahl", k_alt.get("effektive_anzahl"),
             k_neu.get("effektive_anzahl"), einheit=""),
        Wert("Größte Position",
             (k_alt.get("groesste_firma") or {}).get("gewicht"),
             (k_neu.get("groesste_firma") or {}).get("gewicht"),
             bemerkung_vorher=(k_alt.get("groesste_firma") or {}).get("name", ""),
             bemerkung_nachher=(k_neu.get("groesste_firma") or {}).get("name", "")),
        Wert("Top 5", k_alt.get("top_fuenf"), k_neu.get("top_fuenf")),
        Wert("Größtes Land", land_alt, land_neu,
             bemerkung_vorher=land_alt_name, bemerkung_nachher=land_neu_name),
        Wert("Größter Sektor", sektor_alt, sektor_neu,
             bemerkung_vorher=sektor_alt_name, bemerkung_nachher=sektor_neu_name),
        Wert("Größtes Thema", thema_alt.get("gewicht"), thema_neu.get("gewicht"),
             bemerkung_vorher=thema_alt.get("name", ""),
             bemerkung_nachher=thema_neu.get("name", "")),
        Wert("Gewichtetes Beta", (m_alt.get("beta") or {}).get("wert"),
             (m_neu.get("beta") or {}).get("wert"), einheit=""),
        Wert("Firmen mit Jahresverlust",
             (m_alt.get("verlustschreiber") or {}).get("gewicht"),
             (m_neu.get("verlustschreiber") or {}).get("gewicht")),
    ]

    # Was der Kauf an den Regeln aendert - der Bezug zur Bewertung oben.
    stand_alt = regelstand(k_alt, m_alt)
    stand_neu = regelstand(k_neu, m_neu)

    def _nach(schluessel: str) -> bool | None:
        eintrag = stand_neu.get(schluessel)
        return eintrag[1] if eintrag else None

    neu_gerissen = sorted(name for s, (name, vorher) in stand_alt.items()
                          if vorher and _nach(s) is False)
    geheilt = sorted(name for s, (name, vorher) in stand_alt.items()
                     if not vorher and _nach(s) is True)
    weiter_gerissen = sorted(name for s, (name, vorher) in stand_alt.items()
                             if not vorher and _nach(s) is False)

    # Wieviel des Geldes in Firmen fliesst, die schon im Depot liegen. Bei
    # einem Fonds ist das die eigentliche Auskunft: ein Welt-ETF neben einem
    # Technologiedepot kauft zur Haelfte, was man schon hat.
    bekannt = {p.schluessel for p in alt}
    ueberschneidung = sum(p.wert_eur for p in neue if p.schluessel in bekannt)

    hinweise: list[str] = []
    if neu.art == "fonds" and neu.bestandteile:
        hinweise.append(f"Der Fonds wurde auf {len(neu.bestandteile)} Firmen "
                        "durchgeschaut.")
    elif neu.art == "fonds":
        hinweise.append("Zu diesem Fonds ist kein Bestand bekannt - er zählt als "
                        "ein Posten. Streuung und Gruppen sind dadurch zu eng "
                        "gerechnet.")
    if neu.beta is None and neu.art != "fonds":
        hinweise.append("Ohne Beta der neuen Position sinkt die Abdeckung des "
                        "gewichteten Betas; der Wert ist dadurch nicht direkt "
                        "vergleichbar.")
    if neu.verlust is None:
        hinweise.append("Ob die neue Position Gewinn schreibt, ist nicht bekannt. "
                        "Der Anteil der Verlustschreiber sinkt allein dadurch, dass "
                        "das Depot größer wird.")
    hinweise.append("Gerechnet mit frischem Geld: das Depot wächst um den Betrag, "
                    "nichts wird verkauft.")
    hinweise.append("Jahresschwankung und Gleichlauf bleiben unverändert: dafür "
                    "bräuchte es die Kursreihe der neuen Position und ihre "
                    "Korrelation zum Übrigen.")
    if not any(p.land for p in neue):
        hinweise.append("Ohne Land der neuen Position bleibt die Länderspitze "
                        "rechnerisch unberührt, obwohl das Depot gewachsen ist.")

    return Vergleich(
        werte=werte,
        profil_vorher=profil_als_json(risikoprofil(k_alt, m_alt)),
        profil_nachher=profil_als_json(risikoprofil(k_neu, m_neu)),
        gewicht_danach=neu.betrag_eur / gesamt_neu,
        ueberschneidung=(ueberschneidung / neu.betrag_eur) if neu.betrag_eur else 0.0,
        regeln_neu_gerissen=neu_gerissen,
        regeln_geheilt=geheilt,
        regeln_weiter_gerissen=weiter_gerissen,
        spielraum=spielraum(bestand, neu, management),
        hinweise=hinweise,
        zugang_gesamt=len(neue),
        zugang=[{"name": p.name, "betrag_eur": round(p.wert_eur, 2),
                 "sektor": p.sektor, "land": p.land, "thema": p.thema}
                for p in sorted(neue, key=lambda p: -p.wert_eur)[:12]],
    )


def als_json(vergleich: Vergleich) -> dict[str, Any]:
    return {
        "werte": [
            {"name": w.name, "vorher": w.vorher, "nachher": w.nachher,
             "abstand": w.abstand, "einheit": w.einheit, "lage": w.lage,
             "bemerkung_vorher": w.bemerkung_vorher,
             "bemerkung_nachher": w.bemerkung_nachher}
            for w in vergleich.werte
        ],
        "profil_vorher": vergleich.profil_vorher,
        "profil_nachher": vergleich.profil_nachher,
        "feldlage": FELDLAGE,
        "hinweise": vergleich.hinweise,
        "zugang": vergleich.zugang,
        "zugang_gesamt": vergleich.zugang_gesamt,
        "gewicht_danach": vergleich.gewicht_danach,
        "ueberschneidung": vergleich.ueberschneidung,
        "regeln": {
            "neu_gerissen": vergleich.regeln_neu_gerissen,
            "geheilt": vergleich.regeln_geheilt,
            "weiter_gerissen": vergleich.regeln_weiter_gerissen,
        },
        "spielraum": vergleich.spielraum,
    }
