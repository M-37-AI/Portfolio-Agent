"""Kanonische Zuordnung von Bestandszeilen zu Firmen - ohne Datenbank."""

from .index import Firma, FirmenIndex, ist_isin
from .normalisierung import normalisiere, praefixe, stammform, tokenisiere
from .toepfe import Topf, erkenne_topf
from .zuordner import Zuordnung, Zuordnungsart, ordne_zu

__all__ = [
    "Firma",
    "FirmenIndex",
    "Topf",
    "Zuordnung",
    "Zuordnungsart",
    "erkenne_topf",
    "ist_isin",
    "normalisiere",
    "ordne_zu",
    "praefixe",
    "stammform",
    "tokenisiere",
]
