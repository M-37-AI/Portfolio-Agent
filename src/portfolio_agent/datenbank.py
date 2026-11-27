"""Zugriff auf Postgres und die Migrationen.

Migrationen laufen beim Start: ein Programmstand, der eine neue Spalte braucht,
holt sie sich selbst. Das erspart den Handgriff auf dem Mac mini, den nach
einem Systemupdate ohnehin niemand macht.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .konfiguration import konfiguration

MIGRATIONSVERZEICHNIS = Path(__file__).resolve().parents[2] / "migrationen"
_DATEINAME = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")


@contextmanager
def verbindung(autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Verbindung mit Wörterbuch-Zeilen, damit Ergebnisse selbsterklaerend sind."""
    with psycopg.connect(
        konfiguration().datenbank_url, row_factory=dict_row, autocommit=autocommit
    ) as verb:
        yield verb


def abfrage(sql: str, parameter: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute(sql, parameter or {})
        return zeiger.fetchall() if zeiger.description else []


def eine_zeile(sql: str, parameter: dict[str, Any] | None = None) -> dict[str, Any] | None:
    treffer = abfrage(sql, parameter)
    return treffer[0] if treffer else None


def ausfuehren(sql: str, parameter: dict[str, Any] | None = None) -> int:
    with verbindung() as verb, verb.cursor() as zeiger:
        zeiger.execute(sql, parameter or {})
        return zeiger.rowcount


def _migrationsdateien() -> list[tuple[int, str, Path]]:
    dateien = []
    for pfad in sorted(MIGRATIONSVERZEICHNIS.glob("*.sql")):
        treffer = _DATEINAME.match(pfad.name)
        if not treffer:
            raise RuntimeError(
                f"{pfad.name} passt nicht auf das Schema NNN_name.sql"
            )
        dateien.append((int(treffer.group(1)), treffer.group(2), pfad))
    return dateien


def migriere(still: bool = False) -> list[str]:
    """Wendet alle noch nicht angewendeten Migrationen an.

    Jede Migration laeuft in einer eigenen Transaktion: bricht eine ab, bleibt
    der Stand davor unversehrt statt halb angewendet.
    """
    angewendet: list[str] = []
    with psycopg.connect(konfiguration().datenbank_url, row_factory=dict_row) as verb:
        with verb.cursor() as zeiger:
            zeiger.execute(
                """
                create table if not exists migration (
                    nummer        integer     primary key,
                    name          text        not null,
                    pruefsumme    text        not null,
                    angewendet_am timestamptz not null default now()
                )
                """
            )
            verb.commit()
            zeiger.execute("select nummer, name, pruefsumme from migration")
            bekannt = {z["nummer"]: z for z in zeiger.fetchall()}

    for nummer, name, pfad in _migrationsdateien():
        inhalt = pfad.read_text(encoding="utf-8")
        pruefsumme = hashlib.sha256(inhalt.encode("utf-8")).hexdigest()[:16]

        if nummer in bekannt:
            # Eine nachtraeglich geaenderte Migration ist ein stiller
            # Schemaunterschied zwischen Entwicklung und Betrieb. Lieber laut.
            if bekannt[nummer]["pruefsumme"] != pruefsumme:
                raise RuntimeError(
                    f"Migration {nummer:03d}_{name}.sql wurde nach dem Anwenden "
                    f"geaendert. Neue Migration anlegen statt alte aendern."
                )
            continue

        with psycopg.connect(konfiguration().datenbank_url) as verb:
            with verb.cursor() as zeiger:
                zeiger.execute(inhalt)
                zeiger.execute(
                    "insert into migration (nummer, name, pruefsumme) "
                    "values (%s, %s, %s)",
                    (nummer, name, pruefsumme),
                )
            verb.commit()
        angewendet.append(f"{nummer:03d}_{name}")
        if not still:
            print(f"  angewendet: {nummer:03d}_{name}.sql")

    return angewendet
