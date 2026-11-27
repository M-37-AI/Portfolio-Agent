"""Vom Veraeusserungsgewinn zur Steuer.

Die Reihenfolge ist nicht beliebig, und sie ist der eigentliche Inhalt dieses
Moduls:

1. Veraeusserungsgewinn nach FIFO.
2. Abzug bereits versteuerter Vorabpauschalen - sonst wird zweimal auf
   dieselbe Wertsteigerung Steuer gezahlt (§ 20 Abs. 1 Nr. 3 Satz 5 EStG).
3. Teilfreistellung bei Fonds. Sie mindert Gewinne UND Verluste.
4. Verrechnung mit den Verlusttoepfen - und zwar asymmetrisch: Verluste aus
   Aktienverkaeufen duerfen nur mit Gewinnen aus Aktienverkaeufen verrechnet
   werden (§ 20 Abs. 6 Satz 4 EStG), alle anderen Verluste mit allem.
5. Sparerpauschbetrag, soweit im Jahr noch nicht ausgeschoepft.
6. Abgeltungsteuer auf den Rest.

Das Modul rechnet auf uebergebenen Werten und kennt keine Datenbank.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .abgeltung import Steuerbetrag, rechne_abgeltungsteuer
from .saetze import Steuersaetze

_CENT = Decimal("0.01")


def _cent(wert: Decimal) -> Decimal:
    return wert.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Topfstand:
    """Stand der Verlustverrechnungstoepfe. Positive Zahlen sind Verluste."""

    aktien: Decimal = Decimal(0)
    sonstige: Decimal = Decimal(0)
    quellensteuer: Decimal = Decimal(0)


@dataclass
class Veranlagung:
    """Der Weg vom Rohgewinn zur Steuer, Schritt fuer Schritt nachvollziehbar."""

    roher_gewinn: Decimal
    ist_aktie: bool
    angerechnete_vorabpauschalen: Decimal
    teilfreistellungssatz: Decimal
    teilfreistellung_eur: Decimal
    steuerpflichtiger_ertrag: Decimal
    verrechnet_aus_aktientopf: Decimal
    verrechnet_aus_sonstigem_topf: Decimal
    genutzter_freibetrag: Decimal
    bemessungsgrundlage: Decimal
    steuer: Steuerbetrag
    neuer_topfstand: Topfstand
    verbleibender_freibetrag: Decimal
    schritte: list[str] = field(default_factory=list)

    @property
    def steuer_gesamt(self) -> Decimal:
        return self.steuer.gesamt


def veranlage(
    roher_gewinn: Decimal,
    saetze: Steuersaetze,
    *,
    ist_aktie: bool,
    teilfreistellung_art: str | None = None,
    angerechnete_vorabpauschalen: Decimal = Decimal(0),
    topfstand: Topfstand | None = None,
    freibetrag_offen: Decimal | None = None,
    anrechenbare_quellensteuer: Decimal = Decimal(0),
) -> Veranlagung:
    """Rechnet einen Veraeusserungsgewinn bis zur Steuer durch."""
    toepfe = topfstand or Topfstand()
    freibetrag = (
        saetze.sparerpauschbetrag if freibetrag_offen is None else freibetrag_offen
    )
    schritte: list[str] = []

    # 1./2. Bereits versteuerte Vorabpauschalen mindern den Gewinn.
    gewinn = roher_gewinn - angerechnete_vorabpauschalen
    schritte.append(f"Veräußerungsgewinn nach FIFO: {_cent(roher_gewinn)} EUR")
    if angerechnete_vorabpauschalen:
        schritte.append(
            f"abzüglich bereits versteuerter Vorabpauschalen: "
            f"-{_cent(angerechnete_vorabpauschalen)} EUR -> {_cent(gewinn)} EUR"
        )

    # 3. Teilfreistellung. Sie mindert Gewinne und Verluste gleichermassen.
    satz = Decimal(0) if ist_aktie else saetze.teilfreistellungssatz(teilfreistellung_art)
    freigestellt = _cent(gewinn * satz)
    ertrag = _cent(gewinn - freigestellt)
    if satz:
        schritte.append(
            f"Teilfreistellung {satz:.0%} ({teilfreistellung_art}): "
            f"-{freigestellt} EUR -> {ertrag} EUR"
        )

    aus_aktientopf = Decimal(0)
    aus_sonstigem = Decimal(0)
    neu_aktien, neu_sonstige = toepfe.aktien, toepfe.sonstige

    if ertrag < 0:
        # 4a. Ein Verlust wandert in den zustaendigen Topf.
        verlust = -ertrag
        if ist_aktie:
            neu_aktien += verlust
            schritte.append(f"Verlust {verlust} EUR in den Aktientopf")
        else:
            neu_sonstige += verlust
            schritte.append(f"Verlust {verlust} EUR in den sonstigen Topf")
        bemessung = Decimal(0)
    else:
        # 4b. Gewinnverrechnung. Aktiengewinne duerfen aus beiden Toepfen
        # zehren, sonstige Gewinne nur aus dem sonstigen: Aktienverluste sind
        # in ihrer Verwendung beschraenkt, sonstige nicht.
        rest = ertrag
        if ist_aktie and neu_aktien > 0:
            aus_aktientopf = min(neu_aktien, rest)
            neu_aktien -= aus_aktientopf
            rest -= aus_aktientopf
            schritte.append(
                f"verrechnet mit Aktienverlusttopf: -{aus_aktientopf} EUR"
            )
        if neu_sonstige > 0 and rest > 0:
            aus_sonstigem = min(neu_sonstige, rest)
            neu_sonstige -= aus_sonstigem
            rest -= aus_sonstigem
            schritte.append(
                f"verrechnet mit sonstigem Verlusttopf: -{aus_sonstigem} EUR"
            )
        bemessung = rest

    # 5. Sparerpauschbetrag.
    genutzt = min(freibetrag, bemessung) if bemessung > 0 else Decimal(0)
    bemessung -= genutzt
    if genutzt:
        schritte.append(
            f"Sparerpauschbetrag genutzt: -{genutzt} EUR "
            f"(danach offen: {_cent(freibetrag - genutzt)} EUR)"
        )

    # 6. Steuer.
    steuer = rechne_abgeltungsteuer(bemessung, saetze, anrechenbare_quellensteuer)
    schritte.append(
        f"steuerpflichtig: {_cent(bemessung)} EUR, Steuer gesamt: "
        f"{steuer.gesamt} EUR"
    )

    return Veranlagung(
        roher_gewinn=_cent(roher_gewinn),
        ist_aktie=ist_aktie,
        angerechnete_vorabpauschalen=_cent(angerechnete_vorabpauschalen),
        teilfreistellungssatz=satz,
        teilfreistellung_eur=freigestellt,
        steuerpflichtiger_ertrag=ertrag,
        verrechnet_aus_aktientopf=aus_aktientopf,
        verrechnet_aus_sonstigem_topf=aus_sonstigem,
        genutzter_freibetrag=genutzt,
        bemessungsgrundlage=_cent(bemessung),
        steuer=steuer,
        neuer_topfstand=Topfstand(
            aktien=_cent(neu_aktien),
            sonstige=_cent(neu_sonstige),
            quellensteuer=toepfe.quellensteuer,
        ),
        verbleibender_freibetrag=_cent(freibetrag - genutzt),
        schritte=schritte,
    )
