"""Aus gerissenen Regeln werden Sätze - Lage, Bedeutung, Frage.

Das Regelwerk sagt: "Kein Land ab 60 %, Ist 84,56 %, gerissen." Das ist
richtig und hilft niemandem weiter, der nicht ohnehin weiss, warum das eine
Regel ist.

Ein Hinweis sagt dreierlei:

* **Lage** - die Zahl und die Konvention, an der sie gemessen wurde.
* **Bedeutung** - was daraus folgt, in einer Rechnung, die man nachprüfen
  kann: "Ein Dollarverlust von 10 % trifft rechnerisch 8,5 % des Depotwerts."
* **Frage** - was zu klären wäre, als Frage an den Inhaber.

**Warum Fragen und keine Anweisungen.** "Reduzieren Sie ViaSat" wäre eine
Empfehlung, und die setzt Ziele voraus, die dieses Programm nicht kennt:
Anlagehorizont, übriges Vermögen, Risikotragfähigkeit, Steuerlage im
Einzelfall. Was es kennt, sind die Zahlen. Deshalb benennt ein Hinweis, was
auffällt und was daraus folgt, und stellt die Frage, die dann zu beantworten
ist. Die Antwort gehört dem, dem das Depot gehört.

**Warum die Texte hier stehen und nicht im Prompt.** Sie sind aus Zahlen
gebaut und immer gleich. Ein Modell, das sie formuliert, formuliert sie jedes
Mal anders - und dann ist nicht mehr zu sehen, ob sich die Lage geändert hat
oder nur die Wortwahl.

Kein Netz, keine Datenbank, kein Zustand.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

#: Welche Regel zu welchem Feld des Risikoprofils gehört. Regeln, die hier
#: nicht stehen, sind Betriebs- oder Steuerregeln und ergeben keinen Hinweis
#: zur Aufstellung des Depots.
FELD_JE_REGEL: dict[str, str] = {
    "klumpen": "konzentration",
    "streuung": "konzentration",
    "ziel": "einseitigkeit",
    "spitze_land": "einseitigkeit",
    "spitze_sektor": "einseitigkeit",
    "thema": "einseitigkeit",
    "beta": "schwankung",
    "gleichlauf": "gleichlauf",
    "verlustschreiber": "substanz",
    "reichweite": "substanz",
}

#: Ein Marktrückgang, an dem sich das Beta veranschaulichen lässt, und ein
#: Währungsverlust für die Länderspitze. Beides Rechenbeispiele, keine
#: Prognosen - sie sagen, was eine Bewegung bedeutete, nicht dass sie kommt.
BEISPIELRUECKGANG = 0.10
BEISPIELWAEHRUNG = 0.10


@dataclass(frozen=True)
class Hinweis:
    schluessel: str
    feld: str
    titel: str
    lage: str
    bedeutung: str
    frage: str
    #: Wie weit über der Konvention, als Vielfaches. Für die Reihenfolge.
    schaerfe: float = 1.0


def _prozent(wert: float | None, stellen: int = 1) -> str:
    """Ein Anteil zwischen 0 und 1 als Prozentangabe."""
    if wert is None:
        return "keine Angabe"
    return f"{wert * 100:.{stellen}f}".replace(".", ",") + " %"


def _grenze(regel: dict, stellen: int = 0) -> str:
    """Die Grenze einer Regel, die schon in Prozentpunkten vorliegt.

    Das Regelwerk legt Quoten als Prozentzahl ab (10,0 für zehn Prozent), weil
    der Pegelbalken auf der Seite damit rechnet. Hier noch einmal mal hundert
    zu nehmen ergäbe "keine Firma ab 1000 %".
    """
    wert = regel.get("grenze")
    if wert is None:
        return "keine Angabe"
    return f"{wert:.{stellen}f}".replace(".", ",") + " %"


def _zahl(wert: float | None, stellen: int = 2) -> str:
    return "keine Angabe" if wert is None else f"{wert:.{stellen}f}".replace(".", ",")


def _schaerfe(regel: dict) -> float:
    """Wie weit die Regel gerissen ist, als Vielfaches ihrer Grenze."""
    wert, grenze = regel.get("wert"), regel.get("grenze")
    if wert is None or not grenze:
        return 1.0
    if regel.get("richtung") == "min":
        return grenze / wert if wert else 2.0
    return wert / grenze


# --- Die Texte -------------------------------------------------------------
# Je Regel eine Funktion, die aus Regel, Kennzahlen und Managementlage die
# drei Sätze baut. Alles, was sie rechnen, steht als Zahl daneben.

def _klumpen(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    groesste = k.get("groesste_firma") or {}
    name = groesste.get("name", "Die größte Position")
    anteil = groesste.get("gewicht")
    szenarien = m.get("szenarien") or []
    wirkung = None
    for s in szenarien:
        if s["name"] == name:
            wirkung = (s.get("wirkung") or {}).get("-0.5", {}).get("anteil")
    bedeutung = (f"Ein Rückgang von 50 % bei dieser einen Position kostet "
                 f"{_prozent(abs(wirkung))} des Depotwerts."
                 if wirkung is not None else
                 "Was dieser Firma geschieht, geschieht einem Fünftel des Depots.")
    return (
        f"{name} trägt {_prozent(anteil)} des Depots",
        f"Konvention: keine Firma ab {_grenze(regel)}.",
        bedeutung,
    ), ("Ist dieses Gewicht so gewollt, oder ist die Position dorthin gelaufen?",)[0]


def _streuung(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    effektiv = k.get("effektive_anzahl")
    firmen = k.get("firmen")
    return (
        f"Die Streuung entspricht {_zahl(effektiv, 1)} gleich großen Positionen",
        f"Im Depot liegen {firmen} Firmen. Konvention: mindestens "
        f"{_zahl(regel.get('grenze'), 0)}.",
        "Die Zahl der Namen sagt wenig über die Streuung, solange einige davon "
        "das Gewicht tragen. Diese Kennzahl sagt, wieviele es wirklich sind.",
    ), "Soll die Streuung breiter werden, oder ist die Auswahl Absicht?"


def _ziel(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    return (
        f"Zielallokation verfehlt: {regel.get('ist', '')}",
        f"Konvention: {regel.get('schwelle', '')}.",
        "Eine Abweichung entsteht durch Kauf oder durch Kursentwicklung. Die "
        "Zielquote allein sagt nicht, welches von beidem es war.",
    ), "Gilt das Ziel noch, oder ist inzwischen die Abweichung die richtige Zahl?"


def _spitze_land(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    spitze = (k.get("spitzen") or {}).get("land") or {}
    anteil = spitze.get("gewicht")
    treffer = anteil * BEISPIELWAEHRUNG if anteil is not None else None
    return (
        f"Auf {spitze.get('name', 'ein Land')} entfallen {_prozent(anteil)} des Depots",
        f"{spitze.get('firmen', 0)} Firmen, direkt und über Fonds. Konvention: "
        f"unter {_grenze(regel)}.",
        f"Währung, Rechtsraum und Konjunktur wirken auf diesen Teil gleichzeitig. "
        f"Verlöre die Währung {_prozent(BEISPIELWAEHRUNG, 0)}, entspräche das "
        f"rechnerisch {_prozent(treffer)} des Depotwerts.",
    ), "Ist dieses Land eine bewusste Wette, oder ist es über die Fonds hineingewachsen?"


def _spitze_sektor(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    spitze = (k.get("spitzen") or {}).get("sektor") or {}
    return (
        f"Auf {spitze.get('name', 'einen Sektor')} entfallen "
        f"{_prozent(spitze.get('gewicht'))} des Depots",
        f"{spitze.get('firmen', 0)} Firmen. Konvention: unter {_grenze(regel)}.",
        "Was die Branche trifft - Regulierung, Zinsen, ein Technologiewechsel -, "
        "trifft diesen Teil gemeinsam.",
    ), "Soll die Branche dieses Gewicht haben?"


def _thema(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    thema = m.get("groesstes_thema") or {}
    anzahl = next((t["anzahl"] for t in (m.get("themen") or [])
                   if t["name"] == thema.get("name")), None)
    return (
        f"Thema {thema.get('name', '')}: {_prozent(thema.get('gewicht'))} des Depots",
        f"{anzahl} Firmen in diesem Thema. Konvention: unter {_grenze(regel)} je Thema.",
        "Verschiedene Firmen, eine Wette: Was der Sache schadet, schadet allen "
        "zugleich - unabhängig davon, in welcher Branche sie geführt werden.",
    ), "Wieviel Prozent des Depots soll dieses Thema haben?"


def _beta(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    wert = (m.get("beta") or {}).get("wert")
    abdeckung = (m.get("beta") or {}).get("abdeckung")
    folge = wert * BEISPIELRUECKGANG if wert is not None else None
    return (
        f"Das gewichtete Beta der Einzelwerte liegt bei {_zahl(wert)}",
        f"Gemessen über {_prozent(abdeckung, 0)} der Einzelwerte. Konvention: "
        f"höchstens {_zahl(regel.get('grenze'), 1)}.",
        f"Ein Marktrückgang von {_prozent(BEISPIELRUECKGANG, 0)} entspräche bei "
        f"diesen Werten rechnerisch {_prozent(folge)}.",
    ), "Ist diese Marktnähe gewollt, oder ein Nebenprodukt der Auswahl?"


def _gleichlauf(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    paare = (m.get("korrelationen") or {}).get("hoechste") or []
    paar = paare[0] if paare else {}
    weitere = [p for p in paare[1:4] if p.get("r", 0) >= (regel.get("grenze") or 0.7)]
    zusatz = (" Ebenso: " + ", ".join(f"{p['a']} / {p['b']} ({_zahl(p['r'])})"
                                      for p in weitere) + ".") if weitere else ""
    return (
        f"{paar.get('a', '')} und {paar.get('b', '')} laufen mit "
        f"{_zahl(paar.get('r'))} gleich",
        f"Gemessen über {paar.get('wochen', 0)} gemeinsame Wochen. Konvention: "
        f"unter {_zahl(regel.get('grenze'))}.{zusatz}",
        "Zwei Positionen mit diesem Gleichlauf sind risikoseitig nahezu eine. "
        "Sie als zwei zu zählen überschätzt die Streuung.",
    ), "Zählen diese Werte als zwei Positionen oder als eine?"


def _verlustschreiber(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    v = m.get("verlustschreiber") or {}
    return (
        f"{_prozent(v.get('gewicht'))} des Depots schreiben Jahresverlust",
        f"Abschlüsse liegen für {_prozent(v.get('abdeckung'), 0)} des Depots vor. "
        f"Konvention: unter {_grenze(regel)}.",
        "Diese Firmen finanzieren sich aus der Kasse oder aus neuem Kapital, "
        "nicht aus dem Geschäft. Das ist bei jungen Firmen üblich und heißt "
        "nicht, dass es dabei bleibt.",
    ), "Welcher Anteil an Firmen ohne Gewinn ist tragbar?"


def _reichweite(regel: dict, k: dict, m: dict) -> tuple[str, str, str]:
    knapp = [(n, r) for n, r in (m.get("reichweiten") or [])
             if r is not None and r < (regel.get("grenze") or 12)]
    knapp.sort(key=lambda x: x[1])
    liste = ", ".join(f"{n} ({r:.0f} Monate)" for n, r in knapp)
    return (
        f"Bei {len(knapp)} Firmen reicht die Kasse unter zwölf Monate",
        f"{liste}. Gerechnet mit dem Mittelabfluss des letzten Geschäftsjahrs.",
        "Reicht die Kasse nicht, folgt eine Kapitalerhöhung oder eine Anleihe. "
        "Beides verwässert, und der Zeitpunkt liegt nicht beim Anleger.",
    ), "Was soll geschehen, wenn eine dieser Firmen frisches Kapital aufnimmt?"


_TEXTE: dict[str, Callable[[dict, dict, dict], tuple[tuple[str, str, str], str]]] = {
    "klumpen": _klumpen,
    "streuung": _streuung,
    "ziel": _ziel,
    "spitze_land": _spitze_land,
    "spitze_sektor": _spitze_sektor,
    "thema": _thema,
    "beta": _beta,
    "gleichlauf": _gleichlauf,
    "verlustschreiber": _verlustschreiber,
    "reichweite": _reichweite,
}


def hinweise(regeln: list[dict], kennzahlen: dict[str, Any] | None,
             management: dict[str, Any] | None) -> list[Hinweis]:
    """Aus den gerissenen Regeln des Depots werden Sätze, schärfste zuerst.

    Nur Regeln, die die Aufstellung betreffen. Eine abgelaufene Frist und ein
    fehlgeschlagener Abruf sind ebenfalls Befunde, aber sie sagen nichts
    darüber, wie das Depot steht - sie stehen weiter im Regelwerk.

    Rein: dieselben Regeln ergeben dieselben Sätze.
    """
    kennzahlen = kennzahlen or {}
    management = management or {}
    gefunden: list[Hinweis] = []

    for regel in regeln:
        schluessel = regel.get("schluessel")
        if regel.get("bestanden") is not False or schluessel not in _TEXTE:
            continue
        (titel, lage, bedeutung), frage = _TEXTE[schluessel](regel, kennzahlen, management)
        gefunden.append(Hinweis(
            schluessel=schluessel,
            feld=FELD_JE_REGEL[schluessel],
            titel=titel, lage=lage, bedeutung=bedeutung, frage=frage,
            schaerfe=round(_schaerfe(regel), 2),
        ))

    gefunden.sort(key=lambda h: -h.schaerfe)
    return gefunden


def als_json(liste: list[Hinweis]) -> list[dict[str, Any]]:
    return [{"schluessel": h.schluessel, "feld": h.feld, "titel": h.titel,
             "lage": h.lage, "bedeutung": h.bedeutung, "frage": h.frage,
             "schaerfe": h.schaerfe} for h in liste]
