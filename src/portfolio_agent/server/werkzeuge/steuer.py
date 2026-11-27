"""Werkzeuge: Steuerlage und Teilverkauf.

Der Teil, in dem deutsche Anleger real Geld liegenlassen. Der Broker fuehrt die
Steuer automatisch ab; der Wert liegt in der Planung davor.

Alles deterministisch, alles nachrechenbar: jede Antwort fuehrt die
Rechenschritte mit, damit das Modell sie wiedergeben kann, statt sie zu
erfinden. Es ist eine Analyse, keine Steuerberatung.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import eur, quote
from ...datenbank import abfrage, eine_zeile
from ...steuer.fifo import rechne_teilverkauf
from ...steuer.lage import (
    ertraege_im_jahr, fifolage_zu, freibetrag_offen, lade_saetze, topfstand,
)
from ...steuer.saetze import Steuerparameterfehlt
from ...steuer.veranlagung import veranlage
from ...steuer.vorabpauschale import rechne_vorabpauschale

_VORBEHALT = (
    "Analyse auf Grundlage der erfassten Buchungen, keine Steuerberatung. "
    "Massgeblich ist die Abrechnung des Brokers."
)


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="steuerlage",
        title="Steuerlage",
        description=(
            "Stand der Steuerlage: Ausschoepfung des Sparerpauschbetrags im "
            "laufenden Jahr, Stand der beiden Verlustverrechnungstoepfe, "
            "Teilfreistellung je Fonds im Depot, bereits einbehaltene Steuern "
            "und die zum Jahreswechsel faellige Vorabpauschale. Deterministisch "
            "gerechnet; jede Zahl fuehrt ihre Herkunft mit."
        ),
    )
    def steuerlage(
        jahr: Annotated[
            int | None,
            Field(default=None, description="Kalenderjahr; ohne Angabe das laufende."),
        ] = None,
    ) -> dict[str, Any]:
        steuerjahr = jahr or date.today().year
        stichtag = date.today() if steuerjahr == date.today().year else date(steuerjahr, 12, 31)

        try:
            saetze = lade_saetze(stichtag)
        except Steuerparameterfehlt as fehler:
            return {"vorhanden": False, "hinweis": str(fehler)}

        offen, genutzt, gemeldet = freibetrag_offen(steuerjahr, saetze)
        toepfe, topf_stand_am = topfstand(steuerjahr, stichtag)
        ertraege = ertraege_im_jahr(steuerjahr)

        hinweise = [_VORBEHALT]
        if not gemeldet:
            hinweise.append(
                "Zur Ausschoepfung des Sparerpauschbetrags liegt keine Meldung "
                "des Brokers vor. Ausgewiesen ist der volle Betrag; er kann "
                "tatsaechlich bereits teilweise verbraucht sein."
            )
        if topf_stand_am is None:
            hinweise.append(
                "Zu den Verlustverrechnungstoepfen liegt kein Stand vor. Sie "
                "werden mit null ausgewiesen, was sie nicht sein muessen - die "
                "Jahressteuerbescheinigung des Brokers nennt den Stand."
            )

        return {
            "vorhanden": True,
            "jahr": steuerjahr,
            "stichtag": stichtag.isoformat(),
            "saetze": {
                "kapitalertragsteuer": quote(saetze.kapitalertragsteuer),
                "solidaritaetszuschlag": quote(saetze.solidaritaetszuschlag),
                "kirchensteuer": quote(saetze.kirchensteuer),
                "veranlagung": saetze.veranlagung,
            },
            "sparerpauschbetrag": {
                "betrag_eur": eur(saetze.sparerpauschbetrag),
                "genutzt_eur": eur(genutzt),
                "offen_eur": eur(offen),
                "ausschoepfung": quote(
                    genutzt / saetze.sparerpauschbetrag
                    if saetze.sparerpauschbetrag else 0
                ),
                "aus_brokermeldung": gemeldet,
            },
            "verlusttoepfe": {
                "aktien_eur": eur(toepfe.aktien),
                "sonstige_eur": eur(toepfe.sonstige),
                "anrechenbare_quellensteuer_eur": eur(toepfe.quellensteuer),
                "stand_am": topf_stand_am.isoformat() if topf_stand_am else None,
                "erlaeuterung": (
                    "Verluste aus Aktienverkaeufen duerfen nur mit Gewinnen aus "
                    "Aktienverkaeufen verrechnet werden; sonstige Verluste mit "
                    "allen Kapitalertraegen."
                ),
            },
            "ertraege_im_jahr": {
                art: {
                    "betrag_eur": eur(werte["betrag"]),
                    "einbehaltene_steuern_eur": eur(werte["steuern"]),
                    "gebuehren_eur": eur(werte["gebuehren"]),
                    "buchungen": werte["anzahl"],
                }
                for art, werte in sorted(ertraege.items())
            },
            "teilfreistellung_im_depot": _teilfreistellungen(saetze),
            "vorabpauschale": _vorabpauschale(steuerjahr, saetze),
            "hinweise": hinweise,
        }

    @server.tool(
        name="teilverkauf",
        title="Was ein Teilverkauf nach FIFO kostet",
        description=(
            "Rechnet einen gedachten Teilverkauf durch: welche Tranche nach "
            "FIFO zuerst dran waere, welcher Gewinn dabei entsteht, wie "
            "Teilfreistellung, Verlusttoepfe und Sparerpauschbetrag wirken und "
            "was am Ende an Steuer anfaellt. Es wird nichts verkauft - das "
            "Werkzeug rechnet nur."
        ),
    )
    def teilverkauf(
        isin: Annotated[str, Field(description="ISIN der Position.")],
        stueck: Annotated[float, Field(gt=0, description="Zu verkaufende Stueckzahl.")],
        kurs: Annotated[
            float | None,
            Field(default=None, description="Verkaufskurs; ohne Angabe der letzte erfasste."),
        ] = None,
        veraeusserungskosten: Annotated[
            float, Field(default=0.0, ge=0.0, description="Ordergebuehr in EUR.")
        ] = 0.0,
    ) -> dict[str, Any]:
        papier = isin.strip().upper()
        wertpapier = eine_zeile(
            "select isin, name, art, teilfreistellung_art from wertpapier "
            "where isin = %(isin)s",
            {"isin": papier},
        )
        if wertpapier is None:
            return {
                "gefunden": False,
                "isin": papier,
                "hinweis": "Zu dieser ISIN sind keine Stammdaten erfasst.",
            }

        verkaufskurs = Decimal(str(kurs)) if kurs is not None else _letzter_kurs(papier)
        if verkaufskurs is None:
            return {
                "gefunden": True,
                "isin": papier,
                "hinweis": (
                    "Kein Kurs angegeben und keiner erfasst. Ohne Kurs laesst "
                    "sich der Erloes nicht rechnen; ein geschaetzter waere "
                    "wertlos."
                ),
            }

        lage = fifolage_zu(papier)
        if not lage.tranchen:
            return {
                "gefunden": True,
                "isin": papier,
                "hinweis": (
                    "Zu dieser Position sind keine Kaufbuchungen erfasst. Ohne "
                    "Anschaffungskosten gibt es keine FIFO-Lage. Der Abruf holt "
                    "die Historie beim Erstlauf vollstaendig - siehe "
                    "'skripte/abruf.py --tage 0'."
                ),
                "warnungen": lage.warnungen,
            }

        verkauf = rechne_teilverkauf(
            lage, Decimal(str(stueck)), verkaufskurs,
            Decimal(str(veraeusserungskosten)),
        )

        jahr = date.today().year
        saetze = lade_saetze()
        toepfe, _ = topfstand(jahr)
        offen, _, gemeldet = freibetrag_offen(jahr, saetze)
        ist_aktie = wertpapier["art"] != "fonds"

        vorab = _bereits_versteuerte_vorabpauschalen(papier, verkauf.stueck, lage.stueck)
        rechnung = veranlage(
            verkauf.gewinn,
            saetze,
            ist_aktie=ist_aktie,
            teilfreistellung_art=wertpapier["teilfreistellung_art"],
            angerechnete_vorabpauschalen=vorab,
            topfstand=toepfe,
            freibetrag_offen=offen,
        )

        hinweise = [_VORBEHALT, *verkauf.warnungen]
        if vorab:
            hinweise.append(
                "Die angerechneten Vorabpauschalen sind nach dem Verhaeltnis "
                "verkaufter zu gehaltener Stuecke verteilt. Genau waeren nur "
                "die Vorabpauschalen der konkret verkauften Tranchen; bei zu "
                "verschiedenen Zeitpunkten erworbenen Tranchen weicht das ab."
            )
        if not gemeldet:
            hinweise.append(
                "Der Sparerpauschbetrag wird als voll verfuegbar angenommen, "
                "weil keine Brokermeldung erfasst ist. Ist er bereits "
                "verbraucht, faellt die Steuer entsprechend hoeher aus."
            )

        return {
            "gefunden": True,
            "isin": papier,
            "bezeichnung": wertpapier["name"],
            "art": wertpapier["art"],
            "verkauf": {
                "stueck": float(verkauf.stueck),
                "kurs": float(verkauf.kurs),
                "erloes_brutto_eur": eur(verkauf.erloes_brutto),
                "veraeusserungskosten_eur": eur(verkauf.veraeusserungskosten),
                "anschaffungskosten_eur": eur(verkauf.anschaffungskosten),
                "gewinn_eur": eur(verkauf.gewinn),
            },
            "fifo_tranchen": [
                {
                    "kaufdatum": z.kaufdatum.isoformat(),
                    "transaktion_id": z.transaktion_id,
                    "stueck": float(z.stueck),
                    "kaufkurs": float(z.kaufkurs),
                    "anschaffungskosten_eur": eur(z.anschaffungskosten),
                    "gewinn_eur": eur(z.gewinn),
                    "haltedauer_tage": z.haltedauer_tage,
                }
                for z in verkauf.zuteilungen
            ],
            "steuer": {
                "teilfreistellungssatz": quote(rechnung.teilfreistellungssatz),
                "teilfreistellung_eur": eur(rechnung.teilfreistellung_eur),
                "angerechnete_vorabpauschalen_eur": eur(
                    rechnung.angerechnete_vorabpauschalen
                ),
                "steuerpflichtiger_ertrag_eur": eur(rechnung.steuerpflichtiger_ertrag),
                "verrechnet_aus_aktientopf_eur": eur(rechnung.verrechnet_aus_aktientopf),
                "verrechnet_aus_sonstigem_topf_eur": eur(
                    rechnung.verrechnet_aus_sonstigem_topf
                ),
                "genutzter_sparerpauschbetrag_eur": eur(rechnung.genutzter_freibetrag),
                "bemessungsgrundlage_eur": eur(rechnung.bemessungsgrundlage),
                "kapitalertragsteuer_eur": eur(rechnung.steuer.kapitalertragsteuer),
                "solidaritaetszuschlag_eur": eur(rechnung.steuer.solidaritaetszuschlag),
                "kirchensteuer_eur": eur(rechnung.steuer.kirchensteuer),
                "steuer_gesamt_eur": eur(rechnung.steuer_gesamt),
            },
            "netto_erloes_eur": eur(verkauf.erloes_netto - rechnung.steuer_gesamt),
            "restbestand_stueck": float(lage.stueck - verkauf.stueck),
            "rechenweg": rechnung.schritte,
            "topfstand_danach": {
                "aktien_eur": eur(rechnung.neuer_topfstand.aktien),
                "sonstige_eur": eur(rechnung.neuer_topfstand.sonstige),
            },
            "hinweise": hinweise,
        }


def _letzter_kurs(isin: str) -> Decimal | None:
    zeile = eine_zeile(
        "select kurs from kurs where isin = %(isin)s order by datum desc limit 1",
        {"isin": isin},
    )
    return Decimal(zeile["kurs"]) if zeile else None


def _bereits_versteuerte_vorabpauschalen(
    isin: str, verkaufte_stueck: Decimal, bestand: Decimal
) -> Decimal:
    """Anteilige Vorabpauschalen, die auf die verkauften Stuecke entfallen.

    Sie mindern den Veraeusserungsgewinn, damit dieselbe Wertsteigerung nicht
    zweimal besteuert wird.

    Naeherung: verteilt wird nach dem Verhaeltnis verkaufter zu gehaltener
    Stuecke. Genau waeren nur die Vorabpauschalen, die auf die konkret
    verkauften Tranchen waehrend ihrer jeweiligen Haltedauer entfallen. Der
    Unterschied entsteht, wenn Tranchen zu verschiedenen Zeitpunkten erworben
    wurden. Das Werkzeug weist die Naeherung aus, statt sie zu verschweigen.
    """
    if not bestand:
        return Decimal(0)
    zeile = eine_zeile(
        "select coalesce(sum(betrag_eur), 0) as summe from vorabpauschale "
        "where isin = %(isin)s",
        {"isin": isin},
    )
    gesamt = Decimal(zeile["summe"]) if zeile else Decimal(0)
    return gesamt * verkaufte_stueck / bestand


def _teilfreistellungen(saetze) -> list[dict[str, Any]]:
    zeilen = abfrage(
        """
        select distinct w.isin, w.name, w.teilfreistellung_art
        from wertpapier w
        join bestand b on b.isin = w.isin
        where w.art = 'fonds'
        order by w.name
        """
    )
    return [
        {
            "isin": z["isin"],
            "bezeichnung": z["name"],
            "art": z["teilfreistellung_art"],
            "satz": quote(saetze.teilfreistellungssatz(z["teilfreistellung_art"])),
        }
        for z in zeilen
    ]


def _vorabpauschale(jahr: int, saetze) -> dict[str, Any]:
    """Vorabpauschale des abgelaufenen Jahres, faellig zum Jahreswechsel."""
    betroffenes_jahr = jahr - 1 if date.today().month <= 2 else jahr
    zeilen = abfrage(
        "select * from vorabpauschale where jahr = %(jahr)s order by isin",
        {"jahr": betroffenes_jahr},
    )
    if zeilen:
        return {
            "jahr": betroffenes_jahr,
            "berechnet": True,
            "posten": [
                {
                    "isin": z["isin"],
                    "betrag_eur": eur(z["betrag_eur"]),
                    "steuerpflichtig_eur": eur(z["steuerpflichtig_eur"]),
                }
                for z in zeilen
            ],
            "summe_steuerpflichtig_eur": eur(
                sum(Decimal(z["steuerpflichtig_eur"] or 0) for z in zeilen)
            ),
        }

    if betroffenes_jahr not in saetze.basiszins:
        return {
            "jahr": betroffenes_jahr,
            "berechnet": False,
            "hinweis": (
                f"Fuer {betroffenes_jahr} ist kein Basiszins hinterlegt. Er wird "
                "jaehrlich vom Bundesministerium der Finanzen veroeffentlicht "
                "und gehoert als Parameter 'basiszins_"
                f"{betroffenes_jahr}' in die Tabelle steuerparameter. Ohne ihn "
                "wird nichts gerechnet - eine geratene Vorabpauschale waere "
                "schlimmer als keine."
            ),
        }

    return {
        "jahr": betroffenes_jahr,
        "berechnet": False,
        "hinweis": (
            "Noch nicht gerechnet. Die Vorabpauschale braucht den "
            "Ruecknahmepreis am Jahresanfang und am Jahresende je Fonds; sie "
            "wird ueber 'skripte/vorabpauschale.py' gefuellt."
        ),
    }
