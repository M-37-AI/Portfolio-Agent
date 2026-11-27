"""Werkzeuge: Prognose eintragen und pruefen.

Die einzigen schreibenden Werkzeuge, und sie schreiben ausschliesslich in die
eigene Datenbank. Der Server handelt nicht.

Jede Einschaetzung des Modells wird mit Zeitstempel, Begruendung, Kursstand und
Pruefdatum weggeschrieben; nach Ablauf wird ausgewertet, was daraus geworden
ist. Angenommen werden nur falsifizierbare Aussagen.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from mcp.server import MCPServer
from pydantic import Field

from ...darstellung import quote
from ...datenbank import abfrage, eine_zeile, verbindung
from ...prognosen.auswertung import Status, Trefferbilanz, werte_aus
from ...prognosen.falsifizierbarkeit import (
    Bezugsart, Richtung, pruefe_falsifizierbarkeit,
)
from .gemeinsam import stichtag_aus


def registriere(server: MCPServer) -> None:
    @server.tool(
        name="prognose_eintragen",
        title="Prognose ins Logbuch eintragen",
        description=(
            "Traegt eine Einschaetzung mit Zeitstempel, Begruendung, Kursstand "
            "und Pruefdatum ins Logbuch ein. Angenommen werden nur "
            "falsifizierbare Aussagen: ein Bezug, eine Richtung, ein Datum in "
            "der Zukunft. 'Tech ist ambitioniert bewertet' wird abgelehnt; "
            "'US67066G1040 liegt am 31.12.2026 unter 120 EUR' wird angenommen. "
            "Eine Ablehnung nennt, was fehlt - sie ist kein Fehler, sondern die "
            "Aufforderung, die Aussage pruefbar zu machen."
        ),
    )
    def prognose_eintragen(
        aussage: Annotated[
            str,
            Field(description="Die Aussage im Wortlaut, so wie sie geprueft wird."),
        ],
        begruendung: Annotated[
            str,
            Field(description=(
                "Warum. Wird mitgeschrieben, damit spaeter nachlesbar ist, "
                "worauf die Einschaetzung beruhte."
            )),
        ],
        bezug: Annotated[
            str | None,
            Field(default=None, description="ISIN oder Firmen-ID, falls nicht im Text."),
        ] = None,
        richtung: Annotated[
            str | None,
            Field(default=None, description="unter, ueber, steigt oder faellt."),
        ] = None,
        schwelle: Annotated[
            float | None,
            Field(default=None, description="Wert, gegen den geprueft wird."),
        ] = None,
        einheit: Annotated[str | None, Field(default=None, description="EUR, USD, %.")] = None,
        pruefdatum: Annotated[
            str | None,
            Field(default=None, description="JJJJ-MM-TT, falls nicht im Text."),
        ] = None,
        modell: Annotated[str | None, Field(default=None)] = None,
    ) -> dict[str, Any]:
        ergebnis = pruefe_falsifizierbarkeit(
            aussage,
            bezug=bezug,
            richtung=richtung,
            schwelle=Decimal(str(schwelle)) if schwelle is not None else None,
            pruefdatum=stichtag_aus(pruefdatum),
            einheit=einheit,
        )

        if not ergebnis.angenommen:
            # Abgelehnte Aussagen werden mitgeschrieben. Wer nur die
            # angenommenen zaehlt, fuehrt eine geschoente Statistik.
            with verbindung() as verb, verb.cursor() as zeiger:
                zeiger.execute(
                    "insert into prognose_abgelehnt (aussage, grund, fehlend, modell) "
                    "values (%s, %s, %s, %s)",
                    (aussage, ergebnis.begruendung, ergebnis.fehlend, modell),
                )
                verb.commit()
            return {
                "angenommen": False,
                "aussage": aussage,
                "fehlend": ergebnis.fehlend,
                "begruendung": ergebnis.begruendung,
            }

        kurs, kursdatum = _kursstand(ergebnis.bezug, ergebnis.bezug_art)
        if ergebnis.schwelle is None and kurs is None:
            return {
                "angenommen": False,
                "aussage": aussage,
                "fehlend": ["kursstand"],
                "begruendung": (
                    f"Die Aussage bezieht sich auf die Kursentwicklung von "
                    f"{ergebnis.bezug}, aber zu diesem Bezug ist kein Kurs "
                    "erfasst. Ohne Bezugspunkt liesse sie sich spaeter nicht "
                    "auswerten. Entweder einen festen Wert angeben "
                    "('unter 120 EUR') oder erst einen Kurs erfassen."
                ),
            }

        with verbindung() as verb, verb.cursor() as zeiger:
            zeiger.execute(
                """
                insert into prognose (aussage, bezug_art, bezug, richtung, schwelle,
                                      schwelle_prozent, inklusive, einheit,
                                      pruefdatum, kursstand, kursstand_datum,
                                      begruendung, modell)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning prognose_id, erstellt_am
                """,
                (aussage, ergebnis.bezug_art.value, ergebnis.bezug,
                 ergebnis.richtung.value, ergebnis.schwelle,
                 ergebnis.schwelle_prozent, ergebnis.inklusive, ergebnis.einheit,
                 ergebnis.pruefdatum, kurs, kursdatum, begruendung, modell),
            )
            zeile = zeiger.fetchone()
            verb.commit()

        return {
            "angenommen": True,
            "prognose_id": zeile["prognose_id"],
            "erstellt_am": zeile["erstellt_am"].isoformat(),
            "aussage": aussage,
            "bezug": ergebnis.bezug,
            "bezug_art": ergebnis.bezug_art.value,
            "richtung": ergebnis.richtung.value,
            "schwelle": float(ergebnis.schwelle) if ergebnis.schwelle is not None else None,
            "schwelle_prozent": (
                float(ergebnis.schwelle_prozent)
                if ergebnis.schwelle_prozent is not None else None
            ),
            "einschliesslich_grenzwert": ergebnis.inklusive,
            "einheit": ergebnis.einheit,
            "pruefdatum": ergebnis.pruefdatum.isoformat(),
            "kursstand": float(kurs) if kurs is not None else None,
            "kursstand_datum": kursdatum.isoformat() if kursdatum else None,
            "was_geprueft_wird": ergebnis.begruendung,
        }

    @server.tool(
        name="prognose_pruefen",
        title="Faellige Prognosen auswerten",
        description=(
            "Wertet alle faelligen Prognosen aus und gibt die Trefferbilanz "
            "zurueck: eingetroffen, verfehlt, offen, nicht pruefbar - und die "
            "Zahl der abgelehnten Aussagen, die in keiner Quote auftauchen. "
            "Ohne 'nur_ansehen' werden die Ergebnisse festgeschrieben."
        ),
    )
    def prognose_pruefen(
        stichtag: Annotated[
            str | None,
            Field(default=None, description="Bis zu welchem Datum geprueft wird."),
        ] = None,
        nur_ansehen: Annotated[
            bool,
            Field(default=False, description="Nur rechnen, nichts festschreiben."),
        ] = False,
        anzahl: Annotated[int, Field(default=50, ge=1, le=500)] = 50,
    ) -> dict[str, Any]:
        tag = stichtag_aus(stichtag) or date.today()

        faellig = abfrage(
            "select * from prognose where status = 'offen' and pruefdatum <= %(tag)s "
            "order by pruefdatum",
            {"tag": tag},
        )

        ausgewertet = []
        for eintrag in faellig:
            istwert, istwert_datum = _kursstand(
                eintrag["bezug"], Bezugsart(eintrag["bezug_art"]), bis=eintrag["pruefdatum"]
            )
            auswertung = werte_aus(
                richtung=Richtung(eintrag["richtung"]),
                istwert=istwert,
                schwelle=(
                    Decimal(eintrag["schwelle"]) if eintrag["schwelle"] is not None else None
                ),
                schwelle_prozent=(
                    Decimal(eintrag["schwelle_prozent"])
                    if eintrag["schwelle_prozent"] is not None else None
                ),
                kursstand=(
                    Decimal(eintrag["kursstand"]) if eintrag["kursstand"] is not None else None
                ),
                inklusive=bool(eintrag["inklusive"]),
            )

            if not nur_ansehen:
                with verbindung() as verb, verb.cursor() as zeiger:
                    zeiger.execute(
                        "update prognose set status = %s, geprueft_am = now(), "
                        "istwert = %s, istwert_datum = %s, pruefnotiz = %s "
                        "where prognose_id = %s",
                        (auswertung.status.value, auswertung.istwert, istwert_datum,
                         auswertung.begruendung, eintrag["prognose_id"]),
                    )
                    verb.commit()

            ausgewertet.append(
                {
                    "prognose_id": eintrag["prognose_id"],
                    "aussage": eintrag["aussage"],
                    "pruefdatum": eintrag["pruefdatum"].isoformat(),
                    "status": auswertung.status.value,
                    "istwert": float(auswertung.istwert) if auswertung.istwert is not None else None,
                    "schwelle_effektiv": (
                        float(auswertung.schwelle_effektiv)
                        if auswertung.schwelle_effektiv is not None else None
                    ),
                    "begruendung_damals": eintrag["begruendung"],
                    "auswertung": auswertung.begruendung,
                }
            )

        return {
            "stichtag": tag.isoformat(),
            "gerade_ausgewertet": len(ausgewertet),
            "nur_angesehen": nur_ansehen,
            "ergebnisse": ausgewertet,
            "bilanz": _bilanz(),
            "offene": _offene(anzahl),
        }


def _kursstand(
    bezug: str | None, art: Bezugsart | None, bis: date | None = None
) -> tuple[Decimal | None, date | None]:
    """Juengster erfasster Kurs zum Bezug, wahlweise bis zu einem Datum.

    Bei einem Firmenbezug wird ueber die zugehoerigen ISINs gesucht. Gibt es
    mehrere, wird die mit dem juengsten Kurs genommen - eine Firma mit zwei
    Gattungen hat zwei Kurse, und eine erfundene Mischung waere keiner davon.
    """
    if not bezug:
        return None, None

    if art is Bezugsart.ISIN:
        isins = [bezug.strip().upper()]
    else:
        isins = [
            z["isin"] for z in abfrage(
                "select isin from firma_isin where firmen_id = %(id)s",
                {"id": bezug.strip()},
            )
        ] or [bezug.strip().upper()]

    zeile = eine_zeile(
        "select kurs, datum from kurs where isin = any(%(isins)s) "
        + ("and datum <= %(bis)s " if bis else "")
        + "order by datum desc limit 1",
        {"isins": isins, "bis": bis} if bis else {"isins": isins},
    )
    return (Decimal(zeile["kurs"]), zeile["datum"]) if zeile else (None, None)


def _bilanz() -> dict[str, Any]:
    bilanz = Trefferbilanz()
    for zeile in abfrage("select status, count(*) as anzahl from prognose group by status"):
        setattr(bilanz, zeile["status"], zeile["anzahl"])
    abgelehnt = eine_zeile("select count(*) as anzahl from prognose_abgelehnt")
    bilanz.abgelehnt = abgelehnt["anzahl"] if abgelehnt else 0

    return {
        "eingetroffen": bilanz.eingetroffen,
        "verfehlt": bilanz.verfehlt,
        "offen": bilanz.offen,
        "nicht_pruefbar": bilanz.nicht_pruefbar,
        "abgelehnt": bilanz.abgelehnt,
        "ausgewertet": bilanz.ausgewertet,
        "trefferquote": quote(bilanz.trefferquote),
        "hinweis": bilanz.hinweis,
    }


def _offene(anzahl: int) -> list[dict[str, Any]]:
    return [
        {
            "prognose_id": z["prognose_id"],
            "aussage": z["aussage"],
            "pruefdatum": z["pruefdatum"].isoformat(),
            "tage_bis_pruefung": (z["pruefdatum"] - date.today()).days,
        }
        for z in abfrage(
            "select prognose_id, aussage, pruefdatum from prognose "
            "where status = 'offen' order by pruefdatum limit %(anzahl)s",
            {"anzahl": anzahl},
        )
    ]
