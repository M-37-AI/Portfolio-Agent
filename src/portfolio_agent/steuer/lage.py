"""Steuerlage aus der Datenbank: Saetze laden, Stand zusammentragen.

Der Broker fuehrt die Steuer automatisch ab. Der Wert liegt in der Planung
davor - und Planung braucht den Stand von heute, nicht den vom Jahresende.
"""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

from ..datenbank import abfrage, eine_zeile
from .fifo import Buchung, Fifolage, bilde_fifolage
from .saetze import Steuerparameterfehlt, Steuersaetze
from .veranlagung import Topfstand

_TEILFREISTELLUNGSARTEN = (
    "keine", "aktienfonds", "mischfonds", "immobilienfonds",
    "immobilienfonds_ausland",
)


def _parameter(stichtag: date) -> dict[str, Decimal]:
    """Alle zum Stichtag gueltigen Parameter."""
    zeilen = abfrage(
        """
        select distinct on (schluessel) schluessel, wert
        from steuerparameter
        where gueltig_ab <= %(stichtag)s
          and (gueltig_bis is null or gueltig_bis >= %(stichtag)s)
        order by schluessel, gueltig_ab desc
        """,
        {"stichtag": stichtag},
    )
    return {z["schluessel"]: Decimal(z["wert"]) for z in zeilen}


def lade_saetze(stichtag: date | None = None) -> Steuersaetze:
    """Baut die Saetze fuer einen Stichtag aus Datenbank und Umgebung.

    Die Rechtsgroessen kommen aus der Datenbank, die persoenlichen Merkmale
    (Veranlagung, Kirchensteuerpflicht, Bundesland) aus der Umgebung: sie sind
    keine Rechtsgroessen und gehoeren nicht in dieselbe Tabelle.
    """
    tag = stichtag or date.today()
    werte = _parameter(tag)

    fehlend = [
        s for s in ("kapitalertragsteuer", "solidaritaetszuschlag")
        if s not in werte
    ]
    if fehlend:
        raise Steuerparameterfehlt(
            f"Zum {tag} fehlen die Steuerparameter {', '.join(fehlend)}. "
            "Sie werden von Migration 004 angelegt."
        )

    veranlagung = os.environ.get("STEUER_VERANLAGUNG", "einzel").lower()
    schluessel = (
        "sparerpauschbetrag_zusammen"
        if veranlagung in {"zusammen", "gemeinsam", "zusammenveranlagung"}
        else "sparerpauschbetrag_einzel"
    )

    kirche = Decimal(0)
    if os.environ.get("STEUER_KIRCHENSTEUER", "nein").lower() in {"ja", "true", "1"}:
        # Bayern und Baden-Wuerttemberg erheben 8 %, die uebrigen Laender 9 %.
        land = os.environ.get("STEUER_BUNDESLAND", "").upper()
        kirche = werte.get(
            "kirchensteuer_8" if land in {"BY", "BW"} else "kirchensteuer_9",
            Decimal(0),
        )

    # Alle hinterlegten Basiszinsen einsammeln - unabhaengig vom Stichtag,
    # weil die Vorabpauschale immer ein zurueckliegendes Jahr betrifft.
    basiszins = {
        int(z["schluessel"].removeprefix("basiszins_")): Decimal(z["wert"])
        for z in abfrage(
            # Muster als Parameter, nicht im SQL-Text: ein Prozentzeichen in
            # der Abfrage haelt psycopg fuer einen Platzhalter.
            "select schluessel, wert from steuerparameter "
            "where schluessel like %(muster)s",
            {"muster": "basiszins\\_%"},
        )
    }

    return Steuersaetze(
        stichtag=tag,
        kapitalertragsteuer=werte["kapitalertragsteuer"],
        solidaritaetszuschlag=werte["solidaritaetszuschlag"],
        kirchensteuer=kirche,
        sparerpauschbetrag=werte.get(schluessel, Decimal(0)),
        veranlagung=veranlagung,
        teilfreistellung={
            art: werte.get(f"teilfreistellung_{art}", Decimal(0))
            for art in _TEILFREISTELLUNGSARTEN
        },
        basiszins=basiszins,
        vorabpauschale_faktor=werte.get("vorabpauschale_faktor", Decimal("0.7")),
    )


def topfstand(jahr: int, stichtag: date | None = None) -> tuple[Topfstand, date | None]:
    """Juengster erfasster Stand der Verlusttoepfe eines Jahres."""
    stand: dict[str, Decimal] = {}
    stand_am: date | None = None
    for art in ("aktien", "sonstige", "quellensteuer"):
        zeile = eine_zeile(
            "select stand_eur, stand_am from verlusttopf "
            "where art = %(art)s and jahr = %(jahr)s "
            "and stand_am <= %(stichtag)s "
            "order by stand_am desc limit 1",
            {"art": art, "jahr": jahr, "stichtag": stichtag or date.today()},
        )
        stand[art] = Decimal(zeile["stand_eur"]) if zeile else Decimal(0)
        if zeile and (stand_am is None or zeile["stand_am"] > stand_am):
            stand_am = zeile["stand_am"]

    return Topfstand(**stand), stand_am


def freibetrag_offen(jahr: int, saetze: Steuersaetze) -> tuple[Decimal, Decimal, bool]:
    """Wieviel Sparerpauschbetrag im Jahr noch nicht ausgeschoepft ist.

    Gibt zusaetzlich zurueck, ob der Verbrauch aus einer erfassten Meldung
    stammt. Ist nichts erfasst, wird nicht geschaetzt: dann steht der volle
    Betrag da, versehen mit dem Hinweis, dass er ungeprueft ist.
    """
    zeile = eine_zeile(
        "select betrag_eur, stand_am from steuerabzug "
        "where jahr = %(jahr)s and art = 'freistellung_genutzt' "
        "order by stand_am desc limit 1",
        {"jahr": jahr},
    )
    genutzt = Decimal(zeile["betrag_eur"]) if zeile else Decimal(0)
    offen = max(Decimal(0), saetze.sparerpauschbetrag - genutzt)
    return offen, genutzt, zeile is not None


def buchungen_zu(isin: str) -> list[Buchung]:
    """Kauf- und Verkaufsbuchungen eines Papiers, chronologisch."""
    zeilen = abfrage(
        """
        select transaktion_id, datum, art, stueck, kurs, gebuehren_eur, betrag_eur
        from transaktion
        where isin = %(isin)s and art in ('kauf','verkauf')
        order by datum, transaktion_id
        """,
        {"isin": isin.strip().upper()},
    )
    buchungen = []
    for z in zeilen:
        stueck = Decimal(z["stueck"] or 0)
        if not stueck:
            continue
        kurs = z["kurs"]
        if kurs is None:
            # Ohne Kurs laesst sich aus Betrag und Stueckzahl zurueckrechnen;
            # die Gebuehren stecken dann bereits im Betrag.
            kurs = abs(Decimal(z["betrag_eur"])) / stueck
        buchungen.append(
            Buchung(
                transaktion_id=z["transaktion_id"],
                datum=z["datum"],
                art=z["art"],
                stueck=stueck,
                kurs=Decimal(kurs),
                gebuehren=Decimal(z["gebuehren_eur"] or 0),
            )
        )
    return buchungen


def fifolage_zu(isin: str) -> Fifolage:
    return bilde_fifolage(buchungen_zu(isin))


def ertraege_im_jahr(jahr: int) -> dict[str, Decimal]:
    """Was im Jahr bereits geflossen und einbehalten wurde."""
    zeilen = abfrage(
        """
        select art, sum(betrag_eur) as betrag, sum(steuern_eur) as steuern,
               sum(gebuehren_eur) as gebuehren, count(*) as anzahl
        from transaktion
        where extract(year from datum) = %(jahr)s
        group by art
        """,
        {"jahr": jahr},
    )
    return {
        z["art"]: {
            "betrag": Decimal(z["betrag"] or 0),
            "steuern": Decimal(z["steuern"] or 0),
            "gebuehren": Decimal(z["gebuehren"] or 0),
            "anzahl": z["anzahl"],
        }
        for z in zeilen
    }
