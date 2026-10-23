"""Voorbeelddata. Dit is verzonnen testdata, geen echte schooldata."""

from __future__ import annotations

import sqlite3

from src.db import leeg_database, maak_tijdslots
from src.models import DAGEN

LABEL = "Voorbeelddata: verzonnen gegevens, geen echte schooldata."
VARIANTEN = ("voorbeeld", "onmogelijk")

KLASSEN = ("1A", "1B", "2A", "2B", "3A", "3B")
UREN_PER_DAG = {dag: 6 for dag in DAGEN}

LOKALEN = [
    ("R1", "Lokaal 1 (voorbeeld)", "regulier"),
    ("R2", "Lokaal 2 (voorbeeld)", "regulier"),
    ("R3", "Lokaal 3 (voorbeeld)", "regulier"),
    ("R4", "Lokaal 4 (voorbeeld)", "regulier"),
    ("R5", "Lokaal 5 (voorbeeld)", "regulier"),
    ("LAB", "Laboratorium (voorbeeld)", "lab"),
    ("GYM", "Sporthal (voorbeeld)", "gym"),
]

# (id, naam, max_uren_per_dag)
LERAREN = [
    ("PEE", "Peeters (voorbeeld)", 5),
    ("MAE", "Maes (voorbeeld)", 5),
    ("CLA", "Claes (voorbeeld)", 5),
    ("WIL", "Willems (voorbeeld)", 5),
    ("JAN", "Janssens (voorbeeld)", 5),
    ("DUB", "Dubois (voorbeeld)", 6),
    ("GOO", "Goossens (voorbeeld)", 5),
    ("HER", "Hermans (voorbeeld)", 5),
    ("MER", "Mertens (voorbeeld)", 5),
    ("VER", "Vermeulen (voorbeeld)", 5),
]

# (dag, uur) waarop een leraar niet kan.
ONBESCHIKBAAR = {
    "DUB": [("donderdag", 5), ("donderdag", 6)],
    "VER": [("woensdag", 5), ("woensdag", 6), ("vrijdag", 6)],
}

_WIS = {"1A": "PEE", "1B": "PEE", "2A": "PEE", "2B": "MAE", "3A": "MAE", "3B": "MAE"}
_NED = {"1A": "CLA", "1B": "CLA", "2A": "CLA", "2B": "WIL", "3A": "WIL", "3B": "WIL"}

# (code, vak, lokaaltype, uren per week, leraar per klas)
VAKKEN = [
    ("WIS", "wiskunde", "regulier", 4, _WIS),
    ("NED", "nederlands", "regulier", 4, _NED),
    ("ENG", "engels", "regulier", 3, dict.fromkeys(KLASSEN, "JAN")),
    ("FRA", "frans", "regulier", 2, dict.fromkeys(KLASSEN, "DUB")),
    ("GES", "geschiedenis", "regulier", 2, dict.fromkeys(KLASSEN, "DUB")),
    ("AAR", "aardrijkskunde", "regulier", 2, dict.fromkeys(KLASSEN, "GOO")),
    ("BIO", "biologie", "lab", 2, dict.fromkeys(KLASSEN, "HER")),
    ("NAT", "natuurkunde", "lab", 2, dict.fromkeys(KLASSEN, "MER")),
    ("LO", "lichamelijke opvoeding", "gym", 3, dict.fromkeys(KLASSEN, "VER")),
]

# Variant "onmogelijk": klas 1A krijgt 12 uur wiskunde, dus 32 lesuren op 30 tijdslots.
ONMOGELIJK_EXTRA = {("1A", "WIS"): 12}


def _lessen(variant: str) -> list[tuple[str, str, str, str, int, str]]:
    """Alle lessen als rijen voor de tabel les."""
    rijen = []
    for code, vak, type_, uren, leraar_per_klas in VAKKEN:
        for klas in KLASSEN:
            aantal = uren
            if variant == "onmogelijk":
                aantal = ONMOGELIJK_EXTRA.get((klas, code), uren)
            rijen.append(
                (f"{klas}-{code}", vak, klas, leraar_per_klas[klas], aantal, type_)
            )
    return rijen


def seed(con: sqlite3.Connection, variant: str = "voorbeeld") -> None:
    """Wis de database en vul hem met voorbeelddata (variant 'voorbeeld' of 'onmogelijk')."""
    if variant not in VARIANTEN:
        raise ValueError(
            f"Onbekende variant '{variant}'; kies uit: {', '.join(VARIANTEN)}"
        )
    leeg_database(con)
    maak_tijdslots(con, UREN_PER_DAG)
    with con:
        con.executemany("INSERT INTO lokaal VALUES (?, ?, ?)", LOKALEN)
        con.executemany("INSERT INTO leraar VALUES (?, ?, ?)", LERAREN)
        con.executemany("INSERT INTO les VALUES (?, ?, ?, ?, ?, ?)", _lessen(variant))
        for leraar_id, momenten in ONBESCHIKBAAR.items():
            for dag, uur in momenten:
                con.execute(
                    "INSERT INTO onbeschikbaar "
                    "SELECT ?, id FROM tijdslot WHERE dag = ? AND uur = ?",
                    (leraar_id, dag, uur),
                )
