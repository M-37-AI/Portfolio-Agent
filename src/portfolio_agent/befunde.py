"""Befunde: Zahlen, die eine Schwelle reissen.

Der Server gibt keine Empfehlung. Er kann zwei Dinge, und die sind hier
getrennt gehalten:

*Befunde* sind gerechnet. "ViaSat macht 23,1 % des Depots aus" ist eine
Tatsache; die Schwelle, ab der sie hier auftaucht, ist eine Konvention und
steht deshalb in jedem Befund ausdruecklich dabei. Wer sie anders setzt,
bekommt andere Befunde und dieselben Zahlen.

*Einschaetzungen* kommen vom Modell, landen im Prognose-Logbuch und werden
nach Ablauf ausgewertet. Sie stehen nicht in diesem Modul.

Was hier nicht vorkommt: kaufen, verkaufen, umschichten, halten. Nicht weil
sich das nicht formulieren liesse, sondern weil eine Zahl mit einer Schwelle
etwas anderes ist als ein Rat - und nur das erste laesst sich nachrechnen.

Das Modul kennt keine Datenbank; es rechnet auf uebergebenen Ergebnissen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from .darstellung import deutsch


class Dringlichkeit(StrEnum):
    """Wie sehr ein Befund auffaellt - nicht, wie schlimm er ist."""

    HINWEIS = "hinweis"
    BEACHTEN = "beachten"
    FRIST = "frist"


class Bereich(StrEnum):
    DEPOT = "depot"
    STEUER = "steuer"
    #: Befunde ueber das Werkzeug selbst. Nur hier ist ein naechster Schritt
    #: angebracht - er betrifft die Datenlage, nicht das Geld.
    BETRIEB = "betrieb"


@dataclass
class Befund:
    bereich: Bereich
    dringlichkeit: Dringlichkeit
    titel: str
    text: str
    #: Die Konvention, ab der dieser Befund erscheint. Ohne sie waere er eine
    #: Behauptung darueber, was viel ist.
    schwelle: str | None = None
    zahlen: dict[str, float] = field(default_factory=dict)
    #: Nur fuer Bereich.BETRIEB: was zu tun waere, damit die Zahlen stimmen.
    naechster_schritt: str | None = None


# --- Konventionen ----------------------------------------------------------
# Keine Wahrheiten, sondern Einstellungen. Sie stehen hier zusammen, damit man
# sie an einer Stelle aendern kann, und werden in jedem Befund mitgenannt.

KLUMPEN_SCHWELLE = Decimal("0.10")
ABWEICHUNG_SCHWELLE = Decimal("0.05")
AUFLOESUNG_SCHWELLE = Decimal("0.90")
UNSICHER_SCHWELLE = Decimal("0.01")
SCHNAPPSCHUSS_TAGE = 3
FREIBETRAG_RESTTAGE = 90
# Risikobudget - die Fragen des Managers als Schwellen. Konventionen wie die
# anderen: sichtbar, aenderbar, und jede Regel nennt sie.
#: Ab wieviel eine Gruppe das Depot bestimmt. Ein Land traegt weiter als eine
#: Branche - Waehrung, Rechtsraum und Konjunktur haengen daran -, deshalb sitzt
#: seine Schwelle hoeher: ein Depot aus Weltfonds liegt fast immer mehrheitlich
#: in den Vereinigten Staaten, und das allein ist noch kein Befund.
LAND_SCHWELLE = Decimal("0.60")
SEKTOR_SCHWELLE = Decimal("0.40")
#: Ab welchem Gleichlauf zwei Positionen als eine zu betrachten sind.
KORRELATION_SCHWELLE = Decimal("0.70")
#: Wieviele gleich grosse Positionen dieselbe Streuung ergaeben. Unter zehn
#: haengt das Ergebnis an einer Handvoll Namen.
STREUUNG_SCHWELLE = Decimal("10")
THEMA_SCHWELLE = Decimal("0.30")
BETA_SCHWELLE = Decimal("1.5")
VERLUSTSCHREIBER_SCHWELLE = Decimal("0.30")
REICHWEITE_MONATE = 12


def _quote(wert: Decimal) -> float:
    return float(round(wert * 100, 2))


def _prozent(wert: Decimal, stellen: int = 2) -> str:
    """Prozentangabe in deutscher Schreibweise, fuer Fliesstext."""
    return deutsch(wert * 100, stellen) + " %"


def depotbefunde(ergebnis, verdichtung=None, bericht=None) -> list[Befund]:
    """Befunde aus Durchschau, Verdichtung und Abweichung."""
    befunde: list[Befund] = []
    gesamt = ergebnis.gesamtwert_eur
    if not gesamt:
        return befunde

    # Klumpen. Der Punkt des ganzen Projekts: ein Engagement, das ueber mehrere
    # Fonds verteilt unsichtbar bleibt, aber eines ist.
    for klumpen in ergebnis.klumpen:
        gewicht = ergebnis.gewicht(klumpen)
        if gewicht < KLUMPEN_SCHWELLE:
            continue
        ueber = (
            f" - verteilt über {klumpen.quellenzahl} Quellen"
            if klumpen.quellenzahl > 1
            else ""
        )
        befunde.append(
            Befund(
                bereich=Bereich.DEPOT,
                dringlichkeit=Dringlichkeit.BEACHTEN,
                titel=f"{klumpen.bezeichnung}: {_prozent(gewicht)} des Depots",
                text=(
                    f"Effektives Gewicht {_prozent(gewicht)} "
                    f"({deutsch(klumpen.wert_eur)} EUR){ueber}."
                ),
                schwelle=f"ab {_prozent(KLUMPEN_SCHWELLE, 0)} Einzelgewicht",
                zahlen={"gewicht": _quote(gewicht),
                        "wert_eur": float(klumpen.wert_eur),
                        "quellen": klumpen.quellenzahl},
            )
        )

    # Auflösungsquote. Eine niedrige Quote macht alle anderen Befunde
    # unvollstaendig - deshalb steht sie mit dabei.
    quote = ergebnis.aufloesungsquote
    if quote < AUFLOESUNG_SCHWELLE:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.BEACHTEN,
                titel=f"Nur {_prozent(quote)} des Depots sind durchgeschaut",
                text=(
                    f"{deutsch(ergebnis.nicht_aufgeloest_eur)} EUR konnten "
                    "nicht auf Firmen aufgelöst werden. Alle Gewichte auf "
                    "dieser Seite sind deshalb Untergrenzen."
                ),
                schwelle=f"unter {_prozent(AUFLOESUNG_SCHWELLE, 0)} Auflösung",
                zahlen={"aufloesungsquote": _quote(quote),
                        "nicht_aufgeloest_eur": float(ergebnis.nicht_aufgeloest_eur)},
                naechster_schritt=(
                    "Fehlende Bestandsquellen in 'wertpapier' nachtragen, dann "
                    "'uv run skripte/abruf.py --nur-fondsbestaende'."
                ),
            )
        )

    # Unsichere Zuordnungen, die Gewicht tragen.
    unsicher = [k for k in ergebnis.klumpen if k.unsicher]
    unsicher_wert = sum((k.wert_eur for k in unsicher), Decimal(0))
    if unsicher and unsicher_wert / gesamt >= UNSICHER_SCHWELLE:
        namen = ", ".join(k.bezeichnung for k in unsicher[:5])
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.HINWEIS,
                titel=f"{len(unsicher)} Firmen nur unscharf zugeordnet",
                text=(
                    f"{deutsch(unsicher_wert)} EUR "
                    f"({_prozent(unsicher_wert / gesamt)}) hängen an "
                    f"Namensvergleichen, die geraten haben: {namen}."
                ),
                schwelle=f"ab {_prozent(UNSICHER_SCHWELLE, 0)} Depotgewicht",
                zahlen={"anzahl": len(unsicher), "wert_eur": float(unsicher_wert)},
                naechster_schritt=(
                    "Treffer prüfen und als Alias in 'firma_alias' "
                    "festschreiben, dann 'uv run skripte/zuordnen.py'."
                ),
            )
        )

    # Abweichung von der Zielallokation.
    if bericht is not None:
        for zeile in bericht.zeilen:
            if zeile.ohne_ziel or abs(zeile.abweichung) < ABWEICHUNG_SCHWELLE:
                continue
            richtung = "über" if zeile.abweichung > 0 else "unter"
            befunde.append(
                Befund(
                    bereich=Bereich.DEPOT,
                    dringlichkeit=Dringlichkeit.HINWEIS,
                    titel=(
                        f"{zeile.schluessel}: {deutsch(abs(zeile.abweichung) * 100, 2)} "
                        f"Punkte {richtung} der Zielquote"
                    ),
                    text=(
                        f"Ist {_prozent(zeile.ist_gewicht)}, "
                        f"Soll {_prozent(zeile.soll_gewicht)}. "
                        f"Der Unterschied entspricht "
                        f"{deutsch(abs(zeile.abweichung_eur))} EUR."
                    ),
                    schwelle=f"ab {deutsch(ABWEICHUNG_SCHWELLE * 100, 0)} Punkten Abweichung",
                    zahlen={"ist": _quote(zeile.ist_gewicht),
                            "soll": _quote(zeile.soll_gewicht),
                            "abweichung_eur": float(zeile.abweichung_eur)},
                )
            )

    # Gemischte Klassifikationsquellen.
    if verdichtung is not None and len(verdichtung.quellen) > 1:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.HINWEIS,
                titel="Sektorquoten stammen aus mehreren Einteilungen",
                text=(
                    f"Die Klassifikation kommt aus: "
                    f"{', '.join(verdichtung.quellen)}. Ihre Benennungen decken "
                    "sich nicht - gleichartige Gruppen erscheinen getrennt und "
                    "sind nicht ohne Weiteres addierbar."
                ),
                naechster_schritt=(
                    "Eine einheitliche Einteilung von Hand in 'klassifikation' "
                    "pflegen - wie die Zielallokation eine Eingabe, die kein "
                    "Modell treffen darf."
                ),
            )
        )

    return befunde


def steuerbefunde(
    jahr: int,
    freibetrag_offen: Decimal,
    freibetrag_gesamt: Decimal,
    aus_brokermeldung: bool,
    topf_aktien: Decimal,
    topf_sonstige: Decimal,
    heute: date | None = None,
) -> list[Befund]:
    """Befunde zur Steuerlage. Fristen, keine Ratschlaege."""
    heute = heute or date.today()
    befunde: list[Befund] = []

    resttage = (date(jahr, 12, 31) - heute).days
    if freibetrag_offen > 0 and 0 <= resttage <= FREIBETRAG_RESTTAGE:
        befunde.append(
            Befund(
                bereich=Bereich.STEUER,
                dringlichkeit=Dringlichkeit.FRIST,
                titel=(
                    f"{deutsch(freibetrag_offen)} EUR Sparerpauschbetrag "
                    f"offen, {resttage} Tage bis Jahresende"
                ),
                text=(
                    f"Von {deutsch(freibetrag_gesamt)} EUR sind "
                    f"{deutsch(freibetrag_offen)} EUR im Jahr {jahr} noch "
                    "nicht ausgeschöpft. Er verfällt zum Jahreswechsel und "
                    "lässt sich nicht übertragen."
                    + ("" if aus_brokermeldung else
                       " Achtung: es liegt keine Meldung des Brokers vor, der "
                       "tatsächliche Verbrauch kann höher sein.")
                ),
                schwelle=f"ab {FREIBETRAG_RESTTAGE} Tagen vor Jahresende",
                zahlen={"offen_eur": float(freibetrag_offen),
                        "resttage": resttage},
            )
        )

    for art, stand in (("Aktien", topf_aktien), ("sonstige", topf_sonstige)):
        if stand > 0:
            befunde.append(
                Befund(
                    bereich=Bereich.STEUER,
                    dringlichkeit=Dringlichkeit.HINWEIS,
                    titel=f"Verlusttopf {art}: {deutsch(stand)} EUR",
                    text=(
                        f"Im Topf {art} stehen {deutsch(stand)} EUR "
                        "Verluste, die mit künftigen Gewinnen verrechnet "
                        "werden können. "
                        + ("Verluste aus Aktienverkäufen nur mit Gewinnen aus "
                           "Aktienverkäufen." if art == "Aktien"
                           else "Verrechenbar mit allen Kapitalerträgen.")
                    ),
                    zahlen={"stand_eur": float(stand)},
                )
            )

    return befunde


def betriebsbefunde(
    stichtag: date | None,
    fonds_ohne_quelle: list[tuple[str, str]],
    faellige_prognosen: int,
    letzter_fehler: str | None = None,
    heute: date | None = None,
) -> list[Befund]:
    """Befunde ueber den Zustand des Werkzeugs selbst."""
    heute = heute or date.today()
    befunde: list[Befund] = []

    if stichtag is None:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.FRIST,
                titel="Kein Schnappschuss vorhanden",
                text="Es liegen keine Bestandsdaten vor. Alle Zahlen fehlen.",
                naechster_schritt="uv run skripte/abruf.py",
            )
        )
    else:
        alter = (heute - stichtag).days
        if alter > SCHNAPPSCHUSS_TAGE:
            befunde.append(
                Befund(
                    bereich=Bereich.BETRIEB,
                    dringlichkeit=Dringlichkeit.BEACHTEN,
                    titel=f"Daten sind {alter} Tage alt",
                    text=(
                        f"Der jüngste Schnappschuss ist vom {stichtag}. "
                        "Alle Kurse und Gewichte beziehen sich auf diesen Tag."
                    ),
                    schwelle=f"ab {SCHNAPPSCHUSS_TAGE} Tagen Alter",
                    zahlen={"alter_tage": alter},
                    naechster_schritt=(
                        "Abrufprotokoll prüfen; der Dienst läuft täglich um "
                        "22:30."
                    ),
                )
            )

    for isin, name in fonds_ohne_quelle:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.BEACHTEN,
                titel=f"{name}: keine Bestandsquelle hinterlegt",
                text=(
                    f"Zu {isin} fehlt die Adresse der täglichen Bestandsdatei. "
                    "Der Fonds wird nicht durchgeschaut und erscheint in voller "
                    "Höhe als nicht aufgelöst."
                ),
                naechster_schritt=(
                    "Adresse der Positions-CSV beim Emittenten heraussuchen und "
                    "in 'wertpapier.bestandsquelle' eintragen."
                ),
            )
        )

    if faellige_prognosen:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.HINWEIS,
                titel=f"{faellige_prognosen} Prognose(n) fällig",
                text=(
                    "Ihr Prüfdatum ist erreicht. Bis zur Auswertung fehlen sie "
                    "in der Trefferquote."
                ),
                naechster_schritt="Werkzeug 'prognose_pruefen' aufrufen.",
            )
        )

    if letzter_fehler:
        befunde.append(
            Befund(
                bereich=Bereich.BETRIEB,
                dringlichkeit=Dringlichkeit.BEACHTEN,
                titel="Letzter Abruf mit Fehler",
                text=letzter_fehler[:400],
                naechster_schritt="uv run skripte/abruf.py",
            )
        )

    return befunde


# --- Regelwerk -------------------------------------------------------------
# Dieselben Schwellen noch einmal, aber als vollstaendige Liste: jede Regel,
# die geprueft wird, mit Ist und Schwelle - auch die, die nichts anschlagen.
# Ein Befund sagt, was auffaellt; das Regelwerk sagt, was geprueft wurde.
# Ohne das zweite ist das erste nicht zu deuten: "kein Befund" kann heissen,
# dass alles in Ordnung ist, oder dass nichts geprueft wurde.


@dataclass
class Pruefung:
    schluessel: str
    name: str
    bereich: Bereich
    #: Der gemessene Wert, als Text fuer die Anzeige ("22,88 % (ViaSat)").
    ist: str
    schwelle: str
    #: True erfuellt, False gerissen, None nicht pruefbar (kein Ziel gepflegt).
    bestanden: bool | None
    #: Fuer einen Pegel: Wert und Grenze in derselben Einheit, wo es sie gibt.
    wert: float | None = None
    grenze: float | None = None
    #: "max": der Wert soll unter der Grenze bleiben; "min": darueber.
    richtung: str = "max"
    einheit: str = "%"


def regelwerk(
    ergebnis=None,
    verdichtung=None,
    bericht=None,
    *,
    jahr: int,
    freibetrag_offen: Decimal,
    topf_aktien: Decimal,
    topf_sonstige: Decimal,
    stichtag: date | None,
    fonds_gesamt: int,
    fonds_ohne_quelle: int,
    faellige_prognosen: int,
    letzter_fehler: str | None,
    management: dict | None = None,
    kennzahlen: dict | None = None,
    heute: date | None = None,
) -> list[Pruefung]:
    """Alle Regeln mit Ist und Schwelle, in fester Reihenfolge."""
    heute = heute or date.today()
    regeln: list[Pruefung] = []

    if ergebnis is not None and ergebnis.gesamtwert_eur:
        klumpen = sorted(ergebnis.klumpen, key=lambda k: -ergebnis.gewicht(k))
        groesstes = klumpen[0] if klumpen else None
        darueber = [k for k in klumpen if ergebnis.gewicht(k) >= KLUMPEN_SCHWELLE]
        regeln.append(Pruefung(
            "klumpen", "Kein Einzelgewicht ab 10 %", Bereich.DEPOT,
            ist=(f"{_prozent(ergebnis.gewicht(groesstes))} ({groesstes.bezeichnung})"
                 + (f", {len(darueber)} Firmen darüber" if len(darueber) > 1 else ""))
            if groesstes else "keine Firma",
            schwelle=f"unter {_prozent(KLUMPEN_SCHWELLE, 0)}",
            bestanden=not darueber,
            wert=_quote(ergebnis.gewicht(groesstes)) if groesstes else None,
            grenze=_quote(KLUMPEN_SCHWELLE),
        ))
        quote = ergebnis.aufloesungsquote
        regeln.append(Pruefung(
            "aufloesung", "Depot auf Firmen aufgelöst", Bereich.BETRIEB,
            ist=_prozent(quote), schwelle=f"mindestens {_prozent(AUFLOESUNG_SCHWELLE, 0)}",
            bestanden=quote >= AUFLOESUNG_SCHWELLE,
            wert=_quote(quote), grenze=_quote(AUFLOESUNG_SCHWELLE), richtung="min",
        ))
        unsicher = [k for k in ergebnis.klumpen if k.unsicher]
        unsicher_anteil = sum((k.wert_eur for k in unsicher), Decimal(0)) / ergebnis.gesamtwert_eur
        regeln.append(Pruefung(
            "unsicher", "Unscharfe Zuordnungen ohne Gewicht", Bereich.BETRIEB,
            ist=f"{_prozent(unsicher_anteil)} in {len(unsicher)} Firmen" if unsicher else "keine",
            schwelle=f"unter {_prozent(UNSICHER_SCHWELLE, 0)} des Depots",
            bestanden=not unsicher or unsicher_anteil < UNSICHER_SCHWELLE,
            wert=_quote(unsicher_anteil), grenze=_quote(UNSICHER_SCHWELLE),
        ))
        if bericht is not None and any(not z.ohne_ziel for z in bericht.zeilen):
            mit_ziel = [z for z in bericht.zeilen if not z.ohne_ziel]
            groesste = max(mit_ziel, key=lambda z: abs(z.abweichung))
            regeln.append(Pruefung(
                "ziel", "Abweichung von der Zielallokation", Bereich.DEPOT,
                ist=f"{deutsch(abs(groesste.abweichung) * 100, 2)} Punkte ({groesste.schluessel})",
                schwelle=f"unter {deutsch(ABWEICHUNG_SCHWELLE * 100, 0)} Punkten je Gruppe",
                bestanden=all(abs(z.abweichung) < ABWEICHUNG_SCHWELLE for z in mit_ziel),
                wert=_quote(abs(groesste.abweichung)), grenze=_quote(ABWEICHUNG_SCHWELLE),
                einheit="Punkte",
            ))
        else:
            regeln.append(Pruefung(
                "ziel", "Abweichung von der Zielallokation", Bereich.DEPOT,
                ist="kein Ziel gepflegt",
                schwelle=f"unter {deutsch(ABWEICHUNG_SCHWELLE * 100, 0)} Punkten je Gruppe",
                bestanden=None,
            ))
        if verdichtung is not None:
            regeln.append(Pruefung(
                "klassifikation", "Eine Einteilung für Sektoren", Bereich.BETRIEB,
                ist=(f"{len(verdichtung.quellen)} Quellen: {', '.join(verdichtung.quellen)}"
                     if len(verdichtung.quellen) != 1 else verdichtung.quellen[0]),
                schwelle="genau eine Quelle", bestanden=len(verdichtung.quellen) == 1,
                wert=float(len(verdichtung.quellen)), grenze=1, einheit="",
            ))

    if kennzahlen:
        regeln.extend(strukturregeln(kennzahlen))
    if management and management.get("vorhanden"):
        regeln.extend(risikoregeln(management))

    resttage = (date(jahr, 12, 31) - heute).days
    regeln.append(Pruefung(
        "freibetrag", "Sparerpauschbetrag rechtzeitig genutzt", Bereich.STEUER,
        ist=f"{deutsch(freibetrag_offen)} EUR offen, {resttage} Tage bis Jahresende",
        schwelle=f"offen nur bis {FREIBETRAG_RESTTAGE} Tage vor Jahresende",
        bestanden=not (freibetrag_offen > 0 and 0 <= resttage <= FREIBETRAG_RESTTAGE),
        wert=float(resttage), grenze=float(FREIBETRAG_RESTTAGE), richtung="min", einheit="Tage",
    ))
    regeln.append(Pruefung(
        "verlusttoepfe", "Verlusttöpfe", Bereich.STEUER,
        ist=f"Aktien {deutsch(topf_aktien)} EUR, sonstige {deutsch(topf_sonstige)} EUR",
        schwelle="Auskunft, keine Schwelle", bestanden=None,
    ))

    if stichtag is None:
        regeln.append(Pruefung("schnappschuss", "Aktuelle Bestandsdaten", Bereich.BETRIEB,
                               ist="kein Schnappschuss", schwelle=f"höchstens {SCHNAPPSCHUSS_TAGE} Tage alt",
                               bestanden=False))
    else:
        alter = (heute - stichtag).days
        regeln.append(Pruefung(
            "schnappschuss", "Aktuelle Bestandsdaten", Bereich.BETRIEB,
            ist=f"{alter} Tage alt (vom {stichtag.strftime('%d.%m.%Y')})",
            schwelle=f"höchstens {SCHNAPPSCHUSS_TAGE} Tage alt",
            bestanden=alter <= SCHNAPPSCHUSS_TAGE,
            wert=float(alter), grenze=float(SCHNAPPSCHUSS_TAGE), einheit="Tage",
        ))
    regeln.append(Pruefung(
        "bestandsquellen", "Jeder Fonds hat eine Bestandsquelle", Bereich.BETRIEB,
        ist=f"{fonds_gesamt - fonds_ohne_quelle} von {fonds_gesamt}",
        schwelle="alle", bestanden=fonds_ohne_quelle == 0,
        wert=float(fonds_ohne_quelle), grenze=0, einheit="",
    ))
    regeln.append(Pruefung(
        "prognosen", "Keine fälligen Prognosen", Bereich.BETRIEB,
        ist=f"{faellige_prognosen} fällig", schwelle="keine",
        bestanden=faellige_prognosen == 0,
        wert=float(faellige_prognosen), grenze=0, einheit="",
    ))
    regeln.append(Pruefung(
        "abruf", "Letzter Abruf ohne Fehler", Bereich.BETRIEB,
        ist=(letzter_fehler[:80] if letzter_fehler else "ohne Fehler"),
        schwelle="kein Fehler", bestanden=not letzter_fehler,
    ))
    return regeln


def strukturregeln(k: dict) -> list[Pruefung]:
    """Wie breit steht das Depot - nach Land, Sektor und Zahl der Namen.

    Getrennt von den Klumpenregeln, weil dort einzelne Firmen geprueft werden
    und hier Gruppen. Zwanzig Firmen, die alle in einem Land sitzen, bestehen
    jede Klumpenregel und sind trotzdem eine Wette.
    """
    regeln: list[Pruefung] = []
    spitzen = k.get("spitzen") or {}
    for achse, beschriftung, schwelle in (("land", "Land", LAND_SCHWELLE),
                                          ("sektor", "Sektor", SEKTOR_SCHWELLE)):
        eintrag = spitzen.get(achse)
        if not eintrag or eintrag.get("gewicht") is None:
            regeln.append(Pruefung(
                f"spitze_{achse}", f"Kein {beschriftung} ab {_prozent(schwelle, 0)}",
                Bereich.DEPOT, ist="nicht klassifiziert",
                schwelle=f"unter {_prozent(schwelle, 0)}", bestanden=None))
            continue
        anteil = Decimal(str(eintrag["gewicht"]))
        regeln.append(Pruefung(
            f"spitze_{achse}", f"Kein {beschriftung} ab {_prozent(schwelle, 0)}",
            Bereich.DEPOT,
            ist=f"{_prozent(anteil)} ({eintrag['name']}, {eintrag.get('firmen', 0)} Firmen)",
            schwelle=f"unter {_prozent(schwelle, 0)}",
            bestanden=anteil < schwelle,
            wert=_quote(anteil), grenze=_quote(schwelle),
        ))

    effektive = k.get("effektive_anzahl")
    if effektive is not None:
        wert = Decimal(str(effektive))
        regeln.append(Pruefung(
            "streuung", "Effektive Anzahl der Firmen", Bereich.DEPOT,
            ist=f"{deutsch(wert, 1)} von {k.get('firmen', 0)}",
            schwelle=f"mindestens {deutsch(STREUUNG_SCHWELLE, 0)}",
            bestanden=wert >= STREUUNG_SCHWELLE,
            wert=float(wert), grenze=float(STREUUNG_SCHWELLE),
            richtung="min", einheit="",
        ))
    return regeln


def risikoregeln(m: dict) -> list[Pruefung]:
    """Das Risikobudget: Thema, Beta, Gleichlauf, Verlustschreiber, Kasse."""
    regeln: list[Pruefung] = []
    thema = m.get("groesstes_thema")
    if m.get("themen_gepflegt") and thema:
        regeln.append(Pruefung(
            "thema", "Kein Thema ab 30 % des Depots", Bereich.DEPOT,
            ist=f"{_prozent(Decimal(str(thema['gewicht'])))} ({thema['name']})",
            schwelle=f"unter {_prozent(THEMA_SCHWELLE, 0)} je Thema",
            bestanden=Decimal(str(thema["gewicht"])) < THEMA_SCHWELLE,
            wert=_quote(Decimal(str(thema["gewicht"]))), grenze=_quote(THEMA_SCHWELLE),
        ))
    else:
        regeln.append(Pruefung("thema", "Kein Thema ab 30 % des Depots", Bereich.DEPOT,
                               ist="keine Themen gepflegt (skripte/themen.py)",
                               schwelle=f"unter {_prozent(THEMA_SCHWELLE, 0)} je Thema",
                               bestanden=None))
    beta = m.get("beta") or {}
    if beta.get("wert") is not None:
        wert = Decimal(str(beta["wert"]))
        regeln.append(Pruefung(
            "beta", "Gewichtetes Beta der Einzelwerte", Bereich.DEPOT,
            ist=f"{deutsch(wert, 2)} über {_prozent(Decimal(str(beta['abdeckung'])), 0)} der Einzelwerte",
            schwelle=f"höchstens {deutsch(BETA_SCHWELLE, 1)}",
            bestanden=wert <= BETA_SCHWELLE, wert=float(wert), grenze=float(BETA_SCHWELLE), einheit="",
        ))
    v = m.get("verlustschreiber") or {}
    if v.get("abdeckung"):
        anteil = Decimal(str(v["gewicht"]))
        regeln.append(Pruefung(
            "verlustschreiber", "Firmen mit Jahresverlust", Bereich.DEPOT,
            ist=f"{_prozent(anteil)} des Depots (Abschluss zu {_prozent(Decimal(str(v['abdeckung'])), 0)} bekannt)",
            schwelle=f"unter {_prozent(VERLUSTSCHREIBER_SCHWELLE, 0)} des Depots",
            bestanden=anteil < VERLUSTSCHREIBER_SCHWELLE,
            wert=_quote(anteil), grenze=_quote(VERLUSTSCHREIBER_SCHWELLE),
        ))
    reichweiten = m.get("reichweiten") or []
    if reichweiten:
        knapp = [(n, r) for n, r in reichweiten if r < REICHWEITE_MONATE]
        knappste = min(reichweiten, key=lambda x: x[1])
        regeln.append(Pruefung(
            "reichweite", "Kassenreichweite bei Mittelabfluss", Bereich.DEPOT,
            ist=(", ".join(f"{n} {r:.0f} Monate" for n, r in sorted(knapp, key=lambda x: x[1]))
                 if knapp else f"knappste {knappste[0]} mit {knappste[1]:.0f} Monaten"),
            schwelle=f"mindestens {REICHWEITE_MONATE} Monate je Firma",
            bestanden=not knapp, wert=float(knappste[1]), grenze=float(REICHWEITE_MONATE),
            richtung="min", einheit="Monate",
        ))
    korrelationen = m.get("korrelationen") or {}
    hoechste = (korrelationen.get("hoechste") or [])
    if hoechste:
        paar = hoechste[0]
        wert = Decimal(str(paar["r"]))
        regeln.append(Pruefung(
            "gleichlauf", "Engstes Paar im Gleichlauf", Bereich.DEPOT,
            ist=f"{deutsch(wert, 2)} ({paar['a']} / {paar['b']})",
            schwelle=f"unter {deutsch(KORRELATION_SCHWELLE, 2)}",
            bestanden=wert < KORRELATION_SCHWELLE,
            wert=float(wert), grenze=float(KORRELATION_SCHWELLE), einheit="",
        ))
    return regeln


#: Reihenfolge, in der Befunde angezeigt werden: Fristen zuerst, weil sie
#: ablaufen; Hinweise zuletzt, weil sie warten koennen.
_RANG = {Dringlichkeit.FRIST: 0, Dringlichkeit.BEACHTEN: 1, Dringlichkeit.HINWEIS: 2}


def sortiere(befunde: list[Befund]) -> list[Befund]:
    return sorted(befunde, key=lambda b: (_RANG[b.dringlichkeit], b.titel))
