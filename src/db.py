"""SQLite-verbinding, schema en tijdslots."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.models import DAGEN, Lesuur, Toewijzing

SCHEMA_PAD = Path(__file__).resolve().parent.parent / "data" / "schema.sql"

# Vaste tabelnamen, in een volgorde die foreign keys respecteert bij wissen.
TABELLEN_WISVOLGORDE: tuple[str, ...] = (
    "ingepland",
    "onbeschikbaar",
    "les",
    "leraar",
    "lokaal",
    "tijdslot",
)


def verbind(pad: str | Path) -> sqlite3.Connection:
    """Open een verbinding met foreign keys aan."""
    con = sqlite3.connect(pad)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def maak_schema(con: sqlite3.Connection) -> None:
    """Maak de tabellen uit data/schema.sql (bestaande tabellen blijven staan)."""
    con.executescript(SCHEMA_PAD.read_text(encoding="utf-8"))


def maak_tijdslots(con: sqlite3.Connection, uren_per_dag: dict[str, int]) -> None:
    """Maak tijdslots per dag, bijvoorbeeld {"maandag": 6, "woensdag": 4}."""
    onbekend = set(uren_per_dag) - set(DAGEN)
    if onbekend:
        raise ValueError(f"Onbekende dag(en): {', '.join(sorted(onbekend))}")
    rijen = [
        (dag, uur)
        for dag in DAGEN
        for uur in range(1, uren_per_dag.get(dag, 0) + 1)
    ]
    with con:
        con.executemany("INSERT INTO tijdslot (dag, uur) VALUES (?, ?)", rijen)


def leeg_database(con: sqlite3.Connection) -> None:
    """Verwijder alle rijen uit alle tabellen; het schema blijft bestaan."""
    with con:
        for tabel in TABELLEN_WISVOLGORDE:
            con.execute(f"DELETE FROM {tabel}")  # vaste namen, geen invoer


def bewaar_rooster(con: sqlite3.Connection, toewijzingen: tuple[Toewijzing, ...]) -> None:
    """Vervang het bewaarde rooster (tabel ingepland) door deze toewijzingen."""
    rijen = [
        (t.lesuur.les_id, t.lesuur.volgnummer, t.tijdslot_id, t.lokaal_id)
        for t in toewijzingen
    ]
    with con:  # één transactie: bij een fout blijft het oude rooster staan
        con.execute("DELETE FROM ingepland")
        con.executemany("INSERT INTO ingepland VALUES (?, ?, ?, ?)", rijen)


def laad_rooster(con: sqlite3.Connection) -> tuple[Toewijzing, ...]:
    """Lees het bewaarde rooster; leeg als er geen is."""
    rijen = con.execute(
        """SELECT i.les_id, i.volgnummer, l.vak, l.klas, l.leraar_id, l.lokaaltype,
                  i.tijdslot_id, i.lokaal_id
           FROM ingepland i JOIN les l ON l.id = i.les_id
           ORDER BY i.les_id, i.volgnummer"""
    )
    return tuple(Toewijzing(Lesuur(*rij[:6]), rij[6], rij[7]) for rij in rijen)
