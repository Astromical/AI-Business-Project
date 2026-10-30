"""Logica voor de app, zonder Streamlit: database openen, laden en berekenen."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from src.checker import controleer, tel_per_regel, tel_straf, tel_tussenuren
from src.db import bewaar_rooster, laad_rooster, leeg_database, maak_schema, verbind
from src.loader import laad_probleem, valideer
from src.models import (
    Instellingen,
    Melding,
    ProbleemData,
    Resultaat,
    Schending,
    Toewijzing,
)
from src.seed import seed
from src.solver import solve, verbeter_verder
from src.uitleg import verklaar


@dataclass(frozen=True)
class Berekening:
    """Een berekend rooster met de uitkomst van de onafhankelijke controle."""

    resultaat: Resultaat
    schendingen: tuple[Schending, ...]
    tussenuren: int = 0
    bewaard: bool = False  # True als het rooster uit de database komt
    uitleg: tuple[str, ...] = ()  # waarom er geen rooster is (alleen bij 'onoplosbaar')
    data: ProbleemData | None = None  # de gegevens waarop het rooster berekend is
    tellingen: dict[str, int] = field(default_factory=dict)  # aantal per zachte regel
    vorige_strafscore: int | None = None  # strafscore van het rooster vóór 'verder rekenen'


def is_actueel(berekening: Berekening, data: ProbleemData) -> bool:
    """Hoort deze berekening nog bij de gegevens zoals ze nu in de database staan?"""
    return berekening.data == data


def open_database(pad: str | Path) -> sqlite3.Connection:
    """Open de database en zorg dat het schema bestaat."""
    Path(pad).parent.mkdir(parents=True, exist_ok=True)
    con = verbind(pad)
    maak_schema(con)
    return con


def vul_voorbeeld(pad: str | Path, variant: str) -> None:
    """Wis de database en vul hem met voorbeelddata (variant 'voorbeeld' of 'onmogelijk')."""
    con = open_database(pad)
    try:
        seed(con, variant)
    finally:
        con.close()


def maak_leeg(pad: str | Path) -> None:
    """Verwijder alle gegevens uit de database."""
    con = open_database(pad)
    try:
        leeg_database(con)
    finally:
        con.close()


def laad(pad: str | Path) -> tuple[ProbleemData, list[Melding]]:
    """Laad de gegevens en geef ze samen met de meldingen van de validatie."""
    con = open_database(pad)
    try:
        data = laad_probleem(con)
    finally:
        con.close()
    return data, valideer(data)


def heeft_fouten(meldingen: list[Melding]) -> bool:
    """Is er minstens één melding met ernst 'fout'?"""
    return any(m.ernst == "fout" for m in meldingen)


def aantallen(data: ProbleemData) -> dict[str, int]:
    """De aantallen die de app bovenaan toont."""
    return {
        "Klassen": len(data.klassen),
        "Leraren": len(data.leraren),
        "Lokalen": len(data.lokalen),
        "Tijdslots": len(data.tijdslots),
        "Lesuren": len(data.lesuren),
    }


def bereken(data: ProbleemData, instellingen: Instellingen | None = None) -> Berekening:
    """Los het rooster op en controleer het onafhankelijk."""
    resultaat = solve(data, instellingen)
    schendingen = tuple(controleer(data, resultaat.toewijzingen)) if resultaat.toewijzingen else ()
    tussenuren = sum(tel_tussenuren(data, resultaat.toewijzingen).values())
    uitleg: tuple[str, ...] = ()
    if resultaat.status == "onoplosbaar":
        tijdslimiet = min(10.0, (instellingen or Instellingen()).tijdslimiet_s)
        uitleg = verklaar(data, tijdslimiet).teksten
    zware_vakken = (instellingen or Instellingen()).zware_vakken
    tellingen = tel_per_regel(data, resultaat.toewijzingen, zware_vakken)
    return Berekening(
        resultaat, schendingen, tussenuren, uitleg=uitleg, data=data, tellingen=tellingen
    )


def kan_verder(berekening: Berekening) -> bool:
    """Is er een geldig rooster dat nog niet bewezen optimaal is?"""
    resultaat = berekening.resultaat
    geldig = bool(resultaat.toewijzingen) and not berekening.schendingen
    return geldig and resultaat.status != "optimaal"


def reken_verder(
    data: ProbleemData, berekening: Berekening, instellingen: Instellingen | None = None
) -> Berekening:
    """Reken verder vanaf het rooster van een berekening; dat rooster blijft de veilige versie."""
    instellingen = instellingen or Instellingen()
    oud = berekening.resultaat.toewijzingen
    vorige = tel_straf(data, oud, instellingen.gewichten, instellingen.zware_vakken)
    resultaat = verbeter_verder(data, oud, instellingen)
    nieuw = resultaat.toewijzingen
    return Berekening(
        resultaat,
        tuple(controleer(data, nieuw)),
        sum(tel_tussenuren(data, nieuw).values()),
        data=data,
        tellingen=tel_per_regel(data, nieuw, instellingen.zware_vakken),
        vorige_strafscore=sum(vorige.values()),
    )


def bewaar(pad: str | Path, toewijzingen: tuple[Toewijzing, ...]) -> None:
    """Sla het rooster op in de database."""
    con = open_database(pad)
    try:
        bewaar_rooster(con, toewijzingen)
    finally:
        con.close()


def bewaard_rooster(
    pad: str | Path, data: ProbleemData, zware_vakken: tuple[str, ...] = ()
) -> Berekening | None:
    """Het bewaarde rooster met controle, of None als er geen is."""
    con = open_database(pad)
    try:
        toewijzingen = laad_rooster(con)
    finally:
        con.close()
    if not toewijzingen:
        return None
    schendingen = tuple(controleer(data, toewijzingen))
    tussenuren = sum(tel_tussenuren(data, toewijzingen).values())
    return Berekening(
        Resultaat("geldig", toewijzingen, 0.0),
        schendingen,
        tussenuren,
        True,
        data=data,
        tellingen=tel_per_regel(data, toewijzingen, zware_vakken),
    )
