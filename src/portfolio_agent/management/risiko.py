"""Das Risikoprofil: fünf Felder, jedes mit seiner Skala.

Ein einzelner Risikowert ist eine Zusammenfassung, und jede Zusammenfassung
wirft weg, was sie zusammenfasst. Wer "68 von 100" liest, weiss nicht, ob das
an drei Positionen liegt, an der Schwankung oder daran, dass die halbe
Auswahl in einem Land sitzt.

Deshalb ist das hier kein Wert, sondern fuenf - Konzentration, Schwankung,
Gleichlauf, Substanz und Einseitigkeit - und jeder nennt die Zahl, aus der er
entstanden ist, samt der Skala, auf der sie abgetragen wurde. Die
Gesamtnote steht daneben und ist der Mittelwert der messbaren Felder, mehr
nicht.

**Warum gleich gewichtet.** Zu sagen, Konzentration zaehle doppelt so viel
wie Substanz, waere eine Behauptung ueber Risiko, die niemand belegen kann.
Der gleiche Anteil je Feld ist auch eine Konvention, aber eine, die man sofort
durchschaut.

**Warum lineare Skalen mit benannten Enden.** Jede Umrechnung von "37 %
Volatilitaet" auf "Punkte" ist willkuerlich. Willkuerlich und nachlesbar ist
besser als willkuerlich und versteckt: zu jedem Feld stehen die beiden
Endpunkte dabei, und wer sie fuer falsch haelt, aendert eine Zeile.

**Was fehlt, wird nicht geraten.** Ein Feld ohne Eingangsgroesse ist nicht
null Punkte, sondern nicht messbar. Es faellt aus der Gesamtnote heraus, und
die Zahl der messbaren Felder steht dabei.

Kein Netz, keine Datenbank, kein Zustand.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: Die Stufen der Gesamtnote. Konventionen, keine Messwerte - sie geben dem
#: Wert ein Wort, damit man ihn nicht mit einer Wahrscheinlichkeit verwechselt.
STUFEN: tuple[tuple[int, str], ...] = (
    (25, "niedrig"),
    (50, "mittel"),
    (75, "erhöht"),
    (101, "hoch"),
)


@dataclass(frozen=True)
class Skala:
    """Eine Groesse und die zwei Enden, zwischen denen sie abgetragen wird."""

    name: str
    #: Wert, der null Punkte ergibt.
    ruhig: float
    #: Wert, der hundert Punkte ergibt.
    scharf: float
    einheit: str = "%"
    #: Wie der Wert im Text erscheint: "quote" (0..1 als Prozent), "zahl", "faktor".
    darstellung: str = "quote"

    def punkte(self, wert: float | None) -> float | None:
        """Linear zwischen den Enden, ausserhalb gekappt.

        >>> Skala("x", ruhig=25, scharf=4).punkte(25)
        0.0
        >>> Skala("x", ruhig=25, scharf=4).punkte(4)
        100.0
        >>> Skala("x", ruhig=25, scharf=4).punkte(2)
        100.0
        """
        if wert is None:
            return None
        spanne = self.scharf - self.ruhig
        if spanne == 0:
            return None
        anteil = (wert - self.ruhig) / spanne
        return round(max(0.0, min(1.0, anteil)) * 100, 1)

    def als_text(self, wert: float | None) -> str:
        """Deutsch geschrieben - mit Komma, wie alle Zahlen auf der Seite."""
        if wert is None:
            return "keine Angabe"
        if self.darstellung == "quote":
            return f"{wert * 100:.1f}".replace(".", ",") + " %"
        if self.darstellung == "faktor":
            return f"{wert:.2f}".replace(".", ",")
        return f"{wert:.1f}".replace(".", ",")

    def spanne_text(self) -> str:
        return f"{self.als_text(self.ruhig)} bis {self.als_text(self.scharf)}"


@dataclass(frozen=True)
class Messung:
    """Eine Eingangsgroesse eines Feldes, mit ihrer Umrechnung."""

    name: str
    wert: float | None
    punkte: float | None
    skala: Skala
    #: Woher die Zahl kommt, in einem Halbsatz.
    herkunft: str = ""

    @property
    def messbar(self) -> bool:
        return self.punkte is not None


@dataclass(frozen=True)
class Feld:
    """Eine Risikodimension: Name, Punkte, und woraus sie entstanden sind."""

    schluessel: str
    name: str
    frage: str
    messungen: tuple[Messung, ...]

    @property
    def messbar(self) -> bool:
        return any(m.messbar for m in self.messungen)

    @property
    def punkte(self) -> float | None:
        """Der Mittelwert der messbaren Eingangsgroessen."""
        vorhanden = [m.punkte for m in self.messungen if m.punkte is not None]
        if not vorhanden:
            return None
        return round(sum(vorhanden) / len(vorhanden), 1)


@dataclass(frozen=True)
class Risikoprofil:
    felder: tuple[Feld, ...]
    #: Felder ohne jede Eingangsgroesse, mit Namen.
    nicht_messbar: tuple[str, ...] = ()
    hinweise: tuple[str, ...] = field(default_factory=tuple)

    @property
    def punkte(self) -> float | None:
        messbar = [f.punkte for f in self.felder if f.punkte is not None]
        if not messbar:
            return None
        return round(sum(messbar) / len(messbar))

    @property
    def stufe(self) -> str | None:
        wert = self.punkte
        if wert is None:
            return None
        for grenze, wort in STUFEN:
            if wert < grenze:
                return wort
        return STUFEN[-1][1]

    @property
    def gemessene_felder(self) -> int:
        return sum(1 for f in self.felder if f.messbar)


# --- Die Skalen ------------------------------------------------------------
# Jede hat zwei benannte Enden. Wer sie fuer falsch haelt, aendert hier eine
# Zeile - und sieht sofort, was sich dadurch verschiebt.

SKALEN: dict[str, Skala] = {
    # Effektive Anzahl: wieviele gleich grosse Positionen dieselbe Streuung
    # ergaeben. 25 ist ein breiter Fonds, 4 ist eine Wette.
    "effektive_anzahl": Skala("Effektive Anzahl", ruhig=25, scharf=4,
                              einheit="", darstellung="zahl"),
    "groesste_position": Skala("Größte Position", ruhig=0.05, scharf=0.30),
    "volatilitaet": Skala("Jahresschwankung", ruhig=0.10, scharf=0.60),
    "beta": Skala("Beta zum Markt", ruhig=0.6, scharf=2.0,
                  einheit="", darstellung="faktor"),
    "korrelation": Skala("Mittlere Korrelation", ruhig=0.0, scharf=0.7,
                         einheit="", darstellung="faktor"),
    # Diversifikationsquote: gewichteter Schnitt der Einzelvolatilitaeten
    # geteilt durch die Depotvolatilitaet. 1,0 heisst, die Streuung bringt
    # nichts; ab etwa 1,8 arbeitet sie deutlich.
    "diversifikation": Skala("Diversifikationsquote", ruhig=1.8, scharf=1.0,
                             einheit="", darstellung="faktor"),
    "verlustschreiber": Skala("Firmen mit Jahresverlust", ruhig=0.0, scharf=0.60),
    "knappe_kasse": Skala("Kasse unter 12 Monaten", ruhig=0.0, scharf=0.30),
    # Das scharfe Ende liegt bei 90 %, nicht bei 70: ein Depot aus Weltfonds
    # liegt schnell ueber 70 % in einem Land, und dann waeren alle Werte
    # darueber gleich hundert - ein Kauf, der die Spitze von 85 auf 80 senkt,
    # saehe wirkungslos aus.
    "spitze": Skala("Größte Gruppe", ruhig=0.20, scharf=0.90),
}


def _messung(schluessel: str, wert: float | None, herkunft: str) -> Messung:
    skala = SKALEN[schluessel]
    return Messung(name=skala.name, wert=wert, punkte=skala.punkte(wert),
                   skala=skala, herkunft=herkunft)


def risikoprofil(kennzahlen: dict[str, Any] | None,
                 management: dict[str, Any] | None) -> Risikoprofil:
    """Fünf Felder aus den Zahlen, die Durchschau und Management schon liefern.

    Rein: dieselben Eingaben ergeben dasselbe Profil. Was fehlt, bleibt leer;
    ein Feld ohne Eingangsgroesse ist nicht ruhig, sondern unbekannt.
    """
    kennzahlen = kennzahlen or {}
    management = management or {}
    vorhanden = bool(management.get("vorhanden"))
    volatilitaet = management.get("volatilitaet") or {} if vorhanden else {}
    korrelationen = management.get("korrelationen") or {} if vorhanden else {}
    beta = management.get("beta") or {} if vorhanden else {}
    verlust = management.get("verlustschreiber") or {} if vorhanden else {}

    groesste = (kennzahlen.get("groesste_firma") or {}).get("gewicht")
    spitzen = kennzahlen.get("spitzen") or {}
    groesstes_thema = management.get("groesstes_thema") if vorhanden else None

    # Einseitigkeit: die groesste Gruppe, egal nach welcher Einteilung. Der
    # hoechste der drei Werte zaehlt - nicht ihr Mittel, denn eine Wette auf
    # ein Land wird nicht dadurch kleiner, dass die Branchen gestreut sind.
    gruppen: list[tuple[str, float]] = []
    for achse, beschriftung in (("land", "Land"), ("sektor", "Sektor")):
        eintrag = spitzen.get(achse)
        if eintrag and eintrag.get("gewicht") is not None:
            gruppen.append((f"{beschriftung} {eintrag['name']}", float(eintrag["gewicht"])))
    if groesstes_thema and groesstes_thema.get("gewicht") is not None:
        gruppen.append((f"Thema {groesstes_thema['name']}", float(groesstes_thema["gewicht"])))
    spitze = max(gruppen, key=lambda g: g[1]) if gruppen else None

    reichweiten = management.get("reichweiten") or [] if vorhanden else []
    firmen = management.get("firmen") or [] if vorhanden else []
    gewicht_knapp = None
    if reichweiten:
        knapp = {name for name, monate in reichweiten if monate is not None and monate < 12}
        gewicht_knapp = sum(float(f["gewicht"]) for f in firmen if f["name"] in knapp)

    felder = (
        Feld(
            schluessel="konzentration",
            name="Konzentration",
            frage="Auf wie wenige Namen kommt es an?",
            messungen=(
                _messung("effektive_anzahl", kennzahlen.get("effektive_anzahl"),
                         "Durchschau, effektive Anzahl der Firmen"),
                _messung("groesste_position", groesste, "größte Firma nach Durchschau"),
            ),
        ),
        Feld(
            schluessel="schwankung",
            name="Schwankung",
            frage="Wie stark bewegt sich das Ganze?",
            messungen=(
                _messung("volatilitaet", volatilitaet.get("depot"),
                         "Wochenrenditen der letzten 52 Wochen"),
                _messung("beta", beta.get("wert"), "gewichtetes Beta der Einzelwerte"),
            ),
        ),
        Feld(
            schluessel="gleichlauf",
            name="Gleichlauf",
            frage="Fallen die Positionen gemeinsam?",
            messungen=(
                _messung("korrelation", korrelationen.get("mittel"),
                         "Mittel über alle Paare"),
                _messung("diversifikation", volatilitaet.get("diversifikationsquote"),
                         "Einzelschwankung geteilt durch Depotschwankung"),
            ),
        ),
        Feld(
            schluessel="substanz",
            name="Substanz",
            frage="Verdienen die Firmen Geld?",
            messungen=(
                _messung("verlustschreiber", verlust.get("gewicht"),
                         "Anteil am Depot mit Jahresverlust"),
                _messung("knappe_kasse", gewicht_knapp,
                         "Kasse reicht bei gleichbleibendem Mittelabfluss unter zwölf Monate"),
            ),
        ),
        Feld(
            schluessel="einseitigkeit",
            name="Einseitigkeit",
            frage="Hängt vieles an derselben Sache?",
            messungen=(
                _messung("spitze", spitze[1] if spitze else None,
                         f"größte Gruppe: {spitze[0]}" if spitze else "keine Gruppe bekannt"),
            ),
        ),
    )

    hinweise: list[str] = []
    abdeckung = volatilitaet.get("abdeckung")
    if abdeckung is not None and abdeckung < 0.9:
        hinweise.append(
            f"Die Schwankung ist über {abdeckung * 100:.0f} % des Depots gemessen; "
            "für den Rest fehlen Kursreihen.")
    if verlust.get("abdeckung") is not None and verlust["abdeckung"] < 0.9:
        hinweise.append(
            f"Abschlüsse liegen für {verlust['abdeckung'] * 100:.0f} % des Depots vor.")
    if vorhanden and not management.get("themen_gepflegt"):
        hinweise.append("Ohne gepflegte Themen zählt bei der Einseitigkeit nur "
                        "Land und Sektor.")

    return Risikoprofil(
        felder=felder,
        nicht_messbar=tuple(f.name for f in felder if not f.messbar),
        hinweise=tuple(hinweise),
    )


def als_json(profil: Risikoprofil) -> dict[str, Any]:
    """Das Profil für Seite und Werkzeug - mit allem, was es belegt."""
    return {
        "punkte": profil.punkte,
        "stufe": profil.stufe,
        "gemessene_felder": profil.gemessene_felder,
        "felder_gesamt": len(profil.felder),
        "felder": [
            {
                "schluessel": f.schluessel,
                "name": f.name,
                "frage": f.frage,
                "punkte": f.punkte,
                "messungen": [
                    {
                        "name": m.name,
                        "wert": m.wert,
                        "wert_text": m.skala.als_text(m.wert),
                        "punkte": m.punkte,
                        "skala": m.skala.spanne_text(),
                        "herkunft": m.herkunft,
                    }
                    for m in f.messungen
                ],
            }
            for f in profil.felder
        ],
        "nicht_messbar": list(profil.nicht_messbar),
        "hinweise": list(profil.hinweise),
    }
