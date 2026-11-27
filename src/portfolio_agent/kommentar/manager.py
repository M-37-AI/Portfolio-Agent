"""Der Managerkommentar: Lage, Risiken, Implikationen, Fragen - keine Anweisungen.

Kurz gehalten mit Absicht. Die Zahlen stehen alle auf derselben Seite; der
Kommentar ist nicht ihre Wiederholung in Prosa, sondern das, was aus ihnen
folgt. Ein Text, der jede Kennzahl noch einmal nennt, wird nicht gelesen -
und die Kennzahl daneben auch nicht mehr.

Eingaben sind die Zahlen der Analyse, zusammengekuerzt auf das, was ein
Manager liest: Struktur, Risikokennzahlen, Themen, Regelwerk, Befunde, die
groessten Positionen mit ihren Risikozahlen. Betraege in Euro fehlen, sofern
nicht ausdruecklich gewuenscht - Gewichte in Prozent tragen dieselbe Auskunft
und verraten die Depotgroesse nicht.

Der Prompt sagt dem Modell, was es ist: ein Leser, kein Berater. Er verlangt
Belege (jede Aussage mit der Zahl, auf der sie steht), verbietet Kauf- und
Verkaufsanweisungen und erbittet am Ende pruefbare Aussagen - die koennen
spaeter ins Prognose-Logbuch.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from ..datenbank import abfrage, ausfuehren, eine_zeile
from .modell import Sprachmodell

PROMPT_VERSION = "manager-2"

SYSTEM = """Du bist ein erfahrener Portfoliomanager und liest die Kennzahlen eines privaten Wertpapierdepots.
Du schreibst auf Deutsch, nüchtern, in ganzen Sätzen, für den Inhaber des Depots.

Regeln:
- Du gibst keine Kauf-, Verkaufs- oder Umschichtungsanweisungen. Keine Sätze wie "verkaufen Sie", "kaufen Sie", "reduzieren Sie".
- Du benennst Lage, Risiken und Implikationen und formulierst Optionen und Fragen, die der Inhaber sich stellen sollte. Die Entscheidung trifft er.
- Jede Aussage stützt sich auf eine Zahl aus den Eingaben und nennt sie. Was nicht in den Eingaben steht, weißt du nicht; du erfindest nichts und schätzt keine Kurse.
- Du nennst die Grenzen der Daten, wo die Eingaben sie nennen (Abdeckung, fehlende Abschlüsse, kurze Kursreihen).
- Struktur, mit diesen Überschriften als Markdown (###): Lage, Risiken, Implikationen, Fragen an den Inhaber, Prüfbare Aussagen.
- Unter "Prüfbare Aussagen" stehen zwei bis drei Sätze, die sich an einem Datum als wahr oder falsch erweisen können (ein Bezug, eine Richtung, ein Datum).
- Jeder Absatz beginnt mit dem Namen oder der Zahl, um die es geht, fett gesetzt (**so**). Wer den Text überfliegt, soll an den fetten Stellen erkennen, wovon die Abschnitte handeln.
- Höchstens 280 Wörter, kein Abschnitt länger als 70. Kürze nicht, indem du Abschnitte weglässt, sondern indem du je Abschnitt bei den zwei, drei Zahlen bleibst, die etwas entscheiden. Eine Zahl, die keine Frage beantwortet, gehört nicht in den Text - sie steht auf der Seite daneben."""

#: Formulierungen, die wie eine Anweisung klingen. Sie machen den Text nicht
#: ungueltig, aber sie werden dem Leser als Hinweis dazugelegt.
_ANWEISUNGEN = re.compile(
    r"\b(kaufen|verkaufen|reduzieren|aufstocken|umschichten|abstoßen|nachkaufen)\s+sie\b"
    r"|\bsie sollten\s+(kaufen|verkaufen|reduzieren|aufstocken|umschichten)\b",
    re.IGNORECASE,
)


@dataclass
class Kommentar:
    art: str
    datum: date
    modell: str
    prompt_version: str
    text: str
    eingaben: dict[str, Any]
    hinweise: list[str] = field(default_factory=list)
    erstellt_am: datetime | None = None


def _pct(wert) -> str | None:
    return None if wert is None else f"{float(wert) * 100:.1f} %"


def baue_eingaben(analyse: dict[str, Any], mit_betraegen: bool = False) -> dict[str, Any]:
    """Aus der Analyse-Antwort das, was der Kommentar lesen soll.

    Rein: dieselbe Analyse ergibt dieselben Eingaben. Betraege in Euro bleiben
    draussen, solange ``mit_betraegen`` nicht gesetzt ist.
    """
    k = analyse.get("kennzahlen") or {}
    m = analyse.get("management") or {}
    eingaben: dict[str, Any] = {
        "stichtag": analyse.get("stichtag"),
        "struktur": {
            "firmen_nach_durchschau": k.get("firmen"),
            "positionen": k.get("positionen"),
            "groesste_firma": {"name": k["groesste_firma"]["name"],
                               "gewicht": _pct(k["groesste_firma"]["gewicht"])} if k.get("groesste_firma") else None,
            "top_5": _pct(k.get("top_fuenf")), "top_10": _pct(k.get("top_zehn")),
            "effektive_anzahl": k.get("effektive_anzahl"),
            "effektive_anzahl_auf_positionsebene": k.get("effektive_anzahl_positionen"),
            "groesster_sektor": {**k["spitzen"]["sektor"], "gewicht": _pct(k["spitzen"]["sektor"]["gewicht"])}
            if (k.get("spitzen") or {}).get("sektor") else None,
            "groesstes_land": {**k["spitzen"]["land"], "gewicht": _pct(k["spitzen"]["land"]["gewicht"])}
            if (k.get("spitzen") or {}).get("land") else None,
            "direkt_gehalten": _pct(k.get("direkt")), "aufgeloest": _pct(k.get("aufloesung")),
        },
    }
    if m.get("vorhanden"):
        v = m["volatilitaet"]
        eingaben["risiko"] = {
            "volatilitaet_pa": _pct(v.get("depot")),
            "einzelvolatilitaet_gewichtet": _pct(v.get("gewichteter_schnitt")),
            "diversifikationsquote": round(v["diversifikationsquote"], 2) if v.get("diversifikationsquote") else None,
            "volatilitaet_abdeckung": _pct(v.get("abdeckung")), "wochen": v.get("wochen"),
            "ohne_kursreihe": v.get("fehlend"),
            "gewichtetes_beta": round(m["beta"]["wert"], 2) if m["beta"].get("wert") is not None else None,
            "beta_abdeckung": _pct(m["beta"].get("abdeckung")),
            "firmen_mit_jahresverlust": _pct(m["verlustschreiber"].get("gewicht")),
            "abschluss_bekannt_fuer": _pct(m["verlustschreiber"].get("abdeckung")),
            "mittlere_korrelation": round(m["korrelationen"]["mittel"], 2) if m["korrelationen"].get("mittel") is not None else None,
            "engste_paare": [f"{p['a']} / {p['b']}: {p['r']}" for p in m["korrelationen"].get("hoechste", [])[:4]],
        }
        eingaben["themen"] = [{"thema": t["name"], "gewicht": _pct(t["gewicht"]), "firmen": t["anzahl"]}
                              for t in m.get("themen", [])]
        eingaben["szenarien"] = [{"position": s["name"], "gewicht": _pct(s["gewicht"]),
                                  "minus_30": _pct(s["wirkung"]["-0.3"]["anteil"]),
                                  "minus_50": _pct(s["wirkung"]["-0.5"]["anteil"]),
                                  **({"minus_50_eur": s["wirkung"]["-0.5"]["eur"]} if mit_betraegen else {})}
                                 for s in m.get("szenarien", [])]
        eingaben["einzelwerte"] = [{
            "firma": f["name"], "gewicht": _pct(f["gewicht"]),
            "beta": f.get("beta") and round(f["beta"], 2),
            "volatilitaet_pa": _pct(f.get("volatilitaet")),
            "groesster_rueckgang": _pct(f.get("rueckgang")),
            "nettoergebnis_letztes_gj": (f"{float(f['nettoergebnis']['wert']) / 1e6:.1f} Mio {f['nettoergebnis']['einheit']} ({f['nettoergebnis']['jahr']})"
                                         if f.get("nettoergebnis") else None),
            "kassenreichweite_monate": round(f["kassenreichweite_monate"]) if f.get("kassenreichweite_monate") is not None else None,
        } for f in m.get("firmen", [])]
    eingaben["regelwerk"] = [{"regel": r["name"], "ist": r["ist"], "schwelle": r["schwelle"],
                              "status": {True: "erfüllt", False: "gerissen", None: "nicht prüfbar"}[r["bestanden"]]}
                             for r in analyse.get("regeln", [])]
    eingaben["befunde"] = [{"stufe": b["dringlichkeit"], "titel": b["titel"],
                            "text": re.sub(r"\(\d[\d.,]*\s*EUR\)", "", b["text"]).strip() if not mit_betraegen else b["text"]}
                           for b in analyse.get("befunde", [])]
    return eingaben


def baue_prompt(eingaben: dict[str, Any]) -> str:
    return ("Hier sind die Kennzahlen des Depots zum Stichtag "
            f"{eingaben.get('stichtag')}, als JSON. Gewichte sind Anteile am Gesamtdepot.\n\n"
            + json.dumps(eingaben, ensure_ascii=False, indent=1)
            + "\n\nSchreibe den Kommentar.")


def pruefe_text(text: str) -> list[str]:
    """Hinweise zum Text - Formulierungen, die wie Anweisungen klingen."""
    hinweise = []
    for treffer in _ANWEISUNGEN.finditer(text):
        hinweise.append(f"Klingt wie eine Anweisung: „{treffer.group(0)}“")
    fehlend = [h for h in ("Lage", "Risiken", "Implikationen", "Prüfbare Aussagen")
               if f"### {h}" not in text and f"## {h}" not in text]
    if fehlend:
        hinweise.append("Abschnitte fehlen: " + ", ".join(fehlend))
    return hinweise


def erstelle_kommentar(modell: Sprachmodell, analyse: dict[str, Any], mit_betraegen: bool = False,
                       heute: date | None = None) -> Kommentar:
    eingaben = baue_eingaben(analyse, mit_betraegen)
    text = modell.antworte(SYSTEM, baue_prompt(eingaben))
    return Kommentar(art="manager", datum=heute or date.today(), modell=modell.name,
                     prompt_version=PROMPT_VERSION, text=text, eingaben=eingaben,
                     hinweise=pruefe_text(text))


def speichere_kommentar(k: Kommentar) -> None:
    ausfuehren(
        """
        insert into kommentar (art, datum, modell, prompt_version, text, eingaben, hinweise)
        values (%(art)s, %(datum)s, %(modell)s, %(version)s, %(text)s, %(eingaben)s, %(hinweise)s)
        on conflict (art, datum) do update set
            erstellt_am = now(), modell = excluded.modell,
            prompt_version = excluded.prompt_version, text = excluded.text,
            eingaben = excluded.eingaben, hinweise = excluded.hinweise
        """,
        {"art": k.art, "datum": k.datum, "modell": k.modell, "version": k.prompt_version,
         "text": k.text, "eingaben": json.dumps(k.eingaben, ensure_ascii=False),
         "hinweise": k.hinweise or None},
    )


def lies_kommentar(art: str = "manager") -> dict[str, Any] | None:
    z = eine_zeile(
        "select art, datum, erstellt_am, modell, prompt_version, text, eingaben, hinweise "
        "from kommentar where art = %(art)s order by datum desc, erstellt_am desc limit 1",
        {"art": art})
    if z is None:
        return None
    return {"art": z["art"], "datum": z["datum"].isoformat(), "erstellt_am": z["erstellt_am"].isoformat(),
            "modell": z["modell"], "prompt_version": z["prompt_version"], "text": z["text"],
            "eingaben": z["eingaben"], "hinweise": z["hinweise"] or []}


def kommentar_archiv(art: str = "manager", anzahl: int = 30) -> list[dict[str, Any]]:
    return [{"datum": z["datum"].isoformat(), "modell": z["modell"]} for z in abfrage(
        "select datum, modell from kommentar where art = %(art)s order by datum desc limit %(n)s",
        {"art": art, "n": anzahl})]
