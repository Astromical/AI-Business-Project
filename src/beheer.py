"""Gegevens beheren via tabellen (DataFrames); de SQL zelf staat in db.py."""

from __future__ import annotations

import sqlite3
from collections import Counter

import pandas as pd

from src import db
from src.db import OpslaanFout

TABBLADEN: tuple[str, ...] = ("leraar", "lokaal", "onbeschikbaar", "les")

# Kolommen zoals de gebruiker ze ziet; bij onbeschikbaar staan dag en uur in plaats van een tijdslot-id.
WEERGAVE_KOLOMMEN: dict[str, tuple[str, ...]] = {
    "leraar": ("id", "naam", "max_uren_per_dag"),
    "lokaal": ("id", "naam", "type"),
    "onbeschikbaar": ("leraar_id", "dag", "uur"),
    "les": ("id", "vak", "klas", "leraar_id", "aantal_per_week", "lokaaltype"),
}
WEERGAVE_SLEUTELS: dict[str, tuple[str, ...]] = {
    "leraar": ("id",),
    "lokaal": ("id",),
    "onbeschikbaar": ("leraar_id", "dag", "uur"),
    "les": ("id",),
}
GEHELE_GETALLEN = {"max_uren_per_dag", "aantal_per_week", "uur"}


def lees(con: sqlite3.Connection, tabel: str) -> pd.DataFrame:
    """De tabel zoals de gebruiker hem ziet."""
    rijen = db.lees_tabel(con, tabel)
    if tabel == "onbeschikbaar":
        slots = {r["id"]: r for r in db.lees_tabel(con, "tijdslot")}
        rijen = [
            {"leraar_id": r["leraar_id"], "dag": slots[r["tijdslot_id"]]["dag"], "uur": slots[r["tijdslot_id"]]["uur"]}
            for r in rijen
        ]
    return pd.DataFrame(rijen, columns=list(WEERGAVE_KOLOMMEN[tabel]))


def _schoon(waarde: object, kolom: str) -> object:
    """Zet een celwaarde om naar een gewone Python-waarde (of None als leeg)."""
    if waarde is None or pd.isna(waarde):
        return None
    if hasattr(waarde, "item"):
        waarde = waarde.item()
    if isinstance(waarde, str):
        waarde = waarde.strip()
        if not waarde:
            return None
    if kolom in GEHELE_GETALLEN:
        try:
            return int(waarde)
        except (TypeError, ValueError):
            raise OpslaanFout(f"'{waarde}' bij '{kolom}' is geen geheel getal.") from None
    return waarde


def _rijen(tabel: pd.DataFrame, kolommen: tuple[str, ...]) -> list[dict]:
    """De rijen van een DataFrame als schone dicts, zonder volledig lege rijen."""
    rijen = [
        {k: _schoon(rij.get(k), k) for k in kolommen}
        for rij in tabel.to_dict("records")
    ]
    return [r for r in rijen if any(v is not None for v in r.values())]


def bepaal_wijzigingen(
    oud: pd.DataFrame, nieuw: pd.DataFrame, kolommen: tuple[str, ...], sleutel: tuple[str, ...]
) -> tuple[list[dict], list[tuple]]:
    """Vergelijk oud en nieuw: geef de nieuwe of gewijzigde rijen en de verwijderde sleutels."""
    nieuwe = _rijen(nieuw, kolommen)
    for rij in nieuwe:
        if any(rij[k] is None for k in sleutel):
            raise OpslaanFout(f"Vul bij elke rij de velden in: {', '.join(sleutel)}.")
    sleutels = [tuple(rij[k] for k in sleutel) for rij in nieuwe]
    dubbel = [s for s, n in Counter(sleutels).items() if n > 1]
    if dubbel:
        raise OpslaanFout(f"Deze rij komt meer dan eens voor: {' / '.join(map(str, dubbel[0]))}.")
    oud_per_sleutel = {tuple(r[k] for k in sleutel): r for r in _rijen(oud, kolommen)}
    nieuw_per_sleutel = dict(zip(sleutels, nieuwe))
    verwijder = [s for s in oud_per_sleutel if s not in nieuw_per_sleutel]
    te_schrijven = [r for s, r in nieuw_per_sleutel.items() if oud_per_sleutel.get(s) != r]
    return te_schrijven, verwijder


def sla_op(con: sqlite3.Connection, tabel: str, nieuw: pd.DataFrame) -> int:
    """Sla de bewerkte tabel op; geef het aantal gewijzigde rijen terug.

    Bij een fout (OpslaanFout) blijft de database ongewijzigd.
    """
    if tabel not in WEERGAVE_KOLOMMEN:
        raise ValueError(f"Onbekende tabel: {tabel}")
    rijen, verwijder = bepaal_wijzigingen(
        lees(con, tabel), nieuw, WEERGAVE_KOLOMMEN[tabel], WEERGAVE_SLEUTELS[tabel]
    )
    if tabel == "onbeschikbaar":
        rijen, verwijder = _naar_tijdslot_ids(con, rijen, verwijder)
    db.sla_tabel_op(con, tabel, rijen, verwijder)
    return len(rijen) + len(verwijder)


def _naar_tijdslot_ids(
    con: sqlite3.Connection, rijen: list[dict], verwijder: list[tuple]
) -> tuple[list[dict], list[tuple]]:
    """Zet (dag, uur) om naar tijdslot-id voor de tabel onbeschikbaar."""
    ids = {(r["dag"], r["uur"]): r["id"] for r in db.lees_tabel(con, "tijdslot")}

    def id_van(dag: object, uur: object) -> int:
        if (dag, uur) not in ids:
            raise OpslaanFout(f"Het tijdslot {dag} uur {uur} bestaat niet.")
        return ids[dag, uur]

    return (
        [{"leraar_id": r["leraar_id"], "tijdslot_id": id_van(r["dag"], r["uur"])} for r in rijen],
        [(leraar_id, id_van(dag, uur)) for leraar_id, dag, uur in verwijder],
    )


def uren_per_dag(con: sqlite3.Connection) -> dict[str, int]:
    """Het aantal tijdslots per dag zoals het nu in de database staat."""
    return dict(Counter(r["dag"] for r in db.lees_tabel(con, "tijdslot")))


def maak_tijdslots(con: sqlite3.Connection, uren: dict[str, int]) -> None:
    """Maak tijdslots aan; bestaan ze al, dan worden ze vervangen (met gevolgen, zie db)."""
    if db.lees_tabel(con, "tijdslot"):
        db.maak_tijdslots_opnieuw(con, uren)
    else:
        db.maak_tijdslots(con, uren)
