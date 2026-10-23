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


def _tijdslot_rijen(uren_per_dag: dict[str, int]) -> list[tuple[str, int]]:
    """De (dag, uur)-paren voor maak_tijdslots; weigert onbekende dagen."""
    onbekend = set(uren_per_dag) - set(DAGEN)
    if onbekend:
        raise ValueError(f"Onbekende dag(en): {', '.join(sorted(onbekend))}")
    return [(dag, uur) for dag in DAGEN for uur in range(1, uren_per_dag.get(dag, 0) + 1)]


def maak_tijdslots(con: sqlite3.Connection, uren_per_dag: dict[str, int]) -> None:
    """Maak tijdslots per dag, bijvoorbeeld {"maandag": 6, "woensdag": 4}."""
    rijen = _tijdslot_rijen(uren_per_dag)
    with con:
        con.executemany("INSERT INTO tijdslot (dag, uur) VALUES (?, ?)", rijen)


def maak_tijdslots_opnieuw(con: sqlite3.Connection, uren_per_dag: dict[str, int]) -> None:
    """Vervang alle tijdslots; dit wist ook de onbeschikbaarheid en het bewaarde rooster."""
    rijen = _tijdslot_rijen(uren_per_dag)
    with con:  # één transactie
        con.execute("DELETE FROM ingepland")  # geen cascade op tijdslot, dus eerst leegmaken
        con.execute("DELETE FROM tijdslot")  # onbeschikbaar verdwijnt via ON DELETE CASCADE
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


class OpslaanFout(Exception):
    """Opslaan is mislukt; de tekst is bedoeld voor de gebruiker."""


# tabel -> (kolommen, sleutelkolommen). Alleen deze vaste namen komen in SQL.
TABEL_CONFIG: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "leraar": (("id", "naam", "max_uren_per_dag"), ("id",)),
    "lokaal": (("id", "naam", "type"), ("id",)),
    "onbeschikbaar": (("leraar_id", "tijdslot_id"), ("leraar_id", "tijdslot_id")),
    "les": (
        ("id", "vak", "klas", "leraar_id", "aantal_per_week", "lokaaltype"),
        ("id",),
    ),
}
LEESBARE_TABELLEN: dict[str, tuple[str, ...]] = {
    **{naam: kolommen for naam, (kolommen, _) in TABEL_CONFIG.items()},
    "tijdslot": ("id", "dag", "uur"),
}


def lees_tabel(con: sqlite3.Connection, tabel: str) -> list[dict]:
    """Alle rijen van een tabel uit de vaste lijst, als lijst van dicts."""
    if tabel not in LEESBARE_TABELLEN:
        raise ValueError(f"Onbekende tabel: {tabel}")
    kolommen = LEESBARE_TABELLEN[tabel]
    sql = f"SELECT {', '.join(kolommen)} FROM {tabel} ORDER BY {', '.join(kolommen)}"
    return [dict(zip(kolommen, rij)) for rij in con.execute(sql)]


def _vertaal(fout: sqlite3.IntegrityError) -> str:
    """Zet een SQLite-fout om in een begrijpelijke Nederlandse melding."""
    tekst = str(fout)
    if "FOREIGN KEY" in tekst:
        return (
            "Een verwijzing klopt niet: kies een bestaande leraar of een bestaand tijdslot, "
            "of verwijder eerst de lessen die nog naar dit item verwijzen."
        )
    if "CHECK" in tekst:
        return "Een waarde is niet toegestaan: controleer het type, de aantallen en het maximum per dag."
    if "NOT NULL" in tekst:
        return "Vul alle verplichte velden in."
    if "UNIQUE" in tekst or "PRIMARY KEY" in tekst:
        return "Deze waarde bestaat al."
    return f"De wijziging is niet toegestaan: {tekst}"


def sla_tabel_op(
    con: sqlite3.Connection,
    tabel: str,
    rijen: list[dict],
    verwijder: list[tuple],
) -> None:
    """Schrijf wijzigingen van één tabel weg in één transactie.

    Verwijdert alleen de opgegeven sleutels en schrijft de rijen met een upsert; de
    hele tabel wordt nooit gewist, zodat ON DELETE CASCADE niets ongemerkt meeneemt.
    Bij een fout wordt niets opgeslagen.
    """
    if tabel not in TABEL_CONFIG:
        raise ValueError(f"Onbekende tabel: {tabel}")
    kolommen, sleutel = TABEL_CONFIG[tabel]
    overig = [k for k in kolommen if k not in sleutel]
    actie = (
        "DO UPDATE SET " + ", ".join(f"{k} = excluded.{k}" for k in overig)
        if overig
        else "DO NOTHING"
    )
    upsert = (
        f"INSERT INTO {tabel} ({', '.join(kolommen)}) VALUES ({', '.join('?' * len(kolommen))}) "
        f"ON CONFLICT ({', '.join(sleutel)}) {actie}"
    )
    wis = f"DELETE FROM {tabel} WHERE " + " AND ".join(f"{k} = ?" for k in sleutel)
    try:
        with con:
            con.executemany(wis, verwijder)
            con.executemany(upsert, [tuple(rij[k] for k in kolommen) for rij in rijen])
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout
