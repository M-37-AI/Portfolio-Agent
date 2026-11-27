"""Werkzeug: Durchschau.

Effektive Gewichte je Firma ueber alle Fonds und Direktbestaende hinweg, dazu
die Angabe, wieviel des Depots ueberhaupt aufgeloest werden konnte.

Die Antwort nennt immer beides: was aufgeloest wurde und was nicht. Wer nur das
Erste liest, bekommt Quoten, die zu hoch aussehen.
"""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur, prozent, quote
from ...durchschau import rechne_durchschau, verdichte
from ...durchschau.verdichtung import ACHSEN
from ...speicher import (
    depotpositionen,
    firmennamen,
    fondsbestaende,
    indexzusammensetzungen,
    klassifikationen,
    neuester_schnappschuss,
)
from .gemeinsam import kein_schnappschuss, stichtag_aus


def lade_und_rechne(stichtag_text: str | None):
    """Laedt den Schnappschuss und rechnet die Durchschau.

    Wird von Durchschau und Abweichung geteilt, damit beide garantiert
    dieselbe Rechnung sehen.
    """
    tag = stichtag_aus(stichtag_text)
    schnappschuss = neuester_schnappschuss(tag)
    if schnappschuss is None:
        return None, None, kein_schnappschuss(tag)

    positionen = depotpositionen(schnappschuss["schnappschuss_id"])
    stand = schnappschuss["stichtag"]

    fonds = [p.isin for p in positionen if p.art == "fonds" and p.replikationsart != "swap"]
    indizes = [p.index_name for p in positionen if p.replikationsart == "swap" and p.index_name]

    ergebnis = rechne_durchschau(
        positionen,
        fondsbestaende(fonds, stand),
        indexzusammensetzungen(indizes, stand),
        namen=firmennamen(),
        stichtag=stand,
    )
    return schnappschuss, ergebnis, None


def _rest_gruppiert(ergebnis) -> list[dict[str, Any]]:
    """Restposten nach Grund zusammengefasst, mit Beispielen."""
    nach_grund: dict[str, dict[str, Any]] = {}
    for posten in ergebnis.rest:
        eintrag = nach_grund.setdefault(
            posten.grund.value,
            {"grund": posten.grund.value, "wert_eur": 0, "posten": 0,
             "erlaeuterung": posten.erlaeuterung, "beispiele": []},
        )
        eintrag["wert_eur"] += posten.wert_eur
        eintrag["posten"] += 1
        if len(eintrag["beispiele"]) < 5:
            eintrag["beispiele"].append(
                {"bezeichnung": posten.bezeichnung, "isin": posten.isin,
                 "wert_eur": eur(posten.wert_eur)}
            )

    gruppen = sorted(nach_grund.values(), key=lambda g: abs(g["wert_eur"]), reverse=True)
    for gruppe in gruppen:
        gruppe["gewicht"] = quote(gruppe["wert_eur"] / ergebnis.gesamtwert_eur) \
            if ergebnis.gesamtwert_eur else None
        gruppe["wert_eur"] = eur(gruppe["wert_eur"])
    return gruppen


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="durchschau",
        title="Durchschau auf Firmenebene",
        description=(
            "Loest Fonds in ihre Bestandteile auf und rechnet das effektive "
            "Gewicht je Firma ueber alle Fonds und Direktbestaende hinweg. "
            "Wahlweise verdichtet nach Firma, Sektor, Land oder Waehrung. "
            "Weist immer aus, welcher Teil des Depots NICHT aufgeloest werden "
            "konnte und warum - swapbasierte Fonds, fehlende Bestandsdateien, "
            "Fondskasse, Derivate. Diese Anteile fehlen in allen Quoten."
        ),
    )
    def durchschau(
        achse: Annotated[
            str,
            Field(default="firma", description=f"Eine von: {', '.join(ACHSEN)}."),
        ] = "firma",
        stichtag: Annotated[
            str | None,
            Field(default=None, description="Stichtag JJJJ-MM-TT; ohne Angabe der juengste."),
        ] = None,
        mindestgewicht: Annotated[
            float,
            Field(
                default=0.0,
                ge=0.0,
                le=1.0,
                description=(
                    "Untergrenze als Anteil (0.005 = 0,5 %). Kleinere Gruppen "
                    "werden zusammengefasst, nicht weggelassen."
                ),
            ),
        ] = 0.0,
    ) -> dict[str, Any]:
        if achse not in ACHSEN:
            raise ValueError(f"Achse {achse!r} unbekannt; erlaubt: {', '.join(ACHSEN)}")

        schnappschuss, ergebnis, fehlend = lade_und_rechne(stichtag)
        if fehlend:
            return fehlend

        verdichtung = verdichte(ergebnis, achse, klassifikationen())
        schwelle = mindestgewicht

        gross = [g for g in verdichtung.gruppen if g.gewicht >= schwelle]
        klein = [g for g in verdichtung.gruppen if g.gewicht < schwelle]

        gruppen = [
            {
                "schluessel": g.schluessel,
                "wert_eur": eur(g.wert_eur),
                "gewicht": quote(g.gewicht),
                "firmenzahl": len(g.firmen),
                "unsichere_zuordnung": g.unsicher,
            }
            for g in gross
        ]
        if klein:
            gruppen.append(
                {
                    "schluessel": f"(zusammengefasst: {len(klein)} unter "
                                  f"{prozent(schwelle)})",
                    "wert_eur": eur(sum(g.wert_eur for g in klein)),
                    "gewicht": quote(sum(g.gewicht for g in klein)),
                    "firmenzahl": sum(len(g.firmen) for g in klein),
                    "unsichere_zuordnung": any(g.unsicher for g in klein),
                }
            )

        unsichere = [
            {"firma": k.bezeichnung, "wert_eur": eur(k.wert_eur)}
            for k in ergebnis.klumpen
            if k.unsicher
        ]

        return {
            "vorhanden": True,
            "stichtag": ergebnis.stichtag.isoformat(),
            "achse": achse,
            "gesamtwert_eur": eur(ergebnis.gesamtwert_eur),
            "aufgeloest_eur": eur(ergebnis.aufgeloest_eur),
            "aufloesungsquote": quote(ergebnis.aufloesungsquote),
            "nicht_aufgeloest_eur": eur(ergebnis.nicht_aufgeloest_eur),
            "gruppen": gruppen,
            "nicht_aufgeloest": _rest_gruppiert(ergebnis),
            "unsichere_zuordnungen": unsichere,
            "klassifikationsquellen": list(verdichtung.quellen),
            "probe_geht_auf": ergebnis.geht_auf,
            "hinweis": (
                f"{prozent(ergebnis.aufloesungsquote)} des Depotwerts sind auf "
                f"Firmen aufgeloest. Die uebrigen "
                f"{prozent(1 - ergebnis.aufloesungsquote)} stehen unter "
                "'nicht_aufgeloest' und sind in keiner Quote enthalten; die "
                "ausgewiesenen Gewichte sind daher Untergrenzen. "
                + verdichtung.hinweis
            ),
        }

    @server.tool(
        name="durchschau_firma",
        title="Herkunft eines Klumpens",
        description=(
            "Zerlegt das effektive Gewicht einer einzelnen Firma danach, aus "
            "welchen Fonds und Direktbestaenden es stammt. Beantwortet die "
            "Frage, ueber wieviele Wege dieselbe Firma im Depot steckt."
        ),
    )
    def durchschau_firma(
        firma: Annotated[
            str,
            Field(description="Firmen-ID oder Name, wie in 'durchschau' ausgewiesen."),
        ],
        stichtag: Annotated[str | None, Field(default=None)] = None,
    ) -> dict[str, Any]:
        _, ergebnis, fehlend = lade_und_rechne(stichtag)
        if fehlend:
            return fehlend

        gesucht = firma.strip().casefold()
        treffer = [
            k for k in ergebnis.klumpen
            if k.schluessel.casefold() == gesucht or k.bezeichnung.casefold() == gesucht
        ]
        if not treffer:
            treffer = [k for k in ergebnis.klumpen if gesucht in k.bezeichnung.casefold()]
        if not treffer:
            return {
                "gefunden": False,
                "firma": firma,
                "hinweis": (
                    "Keine Firma dieses Namens in der Durchschau. Moeglich ist "
                    "auch, dass sie nur in nicht aufgeloesten Teilen des Depots "
                    "steckt - siehe 'nicht_aufgeloest' in 'durchschau'."
                ),
            }

        klumpen = treffer[0]
        return {
            "gefunden": True,
            "stichtag": ergebnis.stichtag.isoformat(),
            "firma": klumpen.bezeichnung,
            "firmen_id": klumpen.schluessel,
            "wert_eur": eur(klumpen.wert_eur),
            "effektives_gewicht": quote(ergebnis.gewicht(klumpen)),
            "quellenzahl": klumpen.quellenzahl,
            "unsichere_zuordnung": klumpen.unsicher,
            "beitraege": [
                {
                    "quelle_isin": b.quelle_isin,
                    "quelle": b.quelle_name,
                    "wert_eur": eur(b.wert_eur),
                    "gewicht_in_quelle": quote(b.gewicht_in_quelle),
                    "ueber_indexzusammensetzung": b.ueber_index,
                    "zuordnung_sicher": b.sicher,
                }
                for b in sorted(klumpen.beitraege, key=lambda b: b.wert_eur, reverse=True)
            ],
        }
