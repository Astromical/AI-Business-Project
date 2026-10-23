"""Uitleg bij een onoplosbaar rooster: welke versoepeling lost het probleem op?

Aanpak: los opnieuw op met regels versoepeld (de 'eenvoudiger alternatief' uit het
plan). Eerst alle versoepelbare regels tegelijk; lukt het dan, dan wordt de set
met een deletiefilter teruggebracht tot een minimale set die samen het probleem
veroorzaakt. Kent geen SQLite en geen Streamlit.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from src.models import Instellingen, Leraar, ProbleemData
from src.solver import solve

Versoepeling = tuple[str, str]  # (regel, sleutel): ("H6", leraar_id), ("H7", leraar_id), ("H5", type)

GEEN_ZACHTE_REGELS: dict[str, int] = {"Z1": 0}


@dataclass(frozen=True)
class Uitleg:
    """De gevonden oorzaken en een tekst voor de gebruiker."""

    oorzaken: tuple[Versoepeling, ...]
    teksten: tuple[str, ...]


def _kandidaten(data: ProbleemData) -> list[Versoepeling]:
    """Alle regels die je per leraar of lokaaltype kunt versoepelen, in vaste volgorde."""
    met_lessen = {uur.leraar_id for uur in data.lesuren}
    kandidaten: list[Versoepeling] = [("H5", soort) for soort in sorted({u.lokaaltype for u in data.lesuren})]
    kandidaten += [("H6", l.id) for l in data.leraren if l.id in met_lessen and l.onbeschikbaar]
    kandidaten += [("H7", l.id) for l in data.leraren if l.id in met_lessen]
    return sorted(kandidaten)


def _pas_toe(
    data: ProbleemData, versoepelingen: set[Versoepeling]
) -> tuple[ProbleemData, frozenset[str]]:
    """Maak data en uitgeschakelde regels waarin de versoepelingen zijn doorgevoerd."""
    maximum = len(data.tijdslots)
    leraren: list[Leraar] = []
    for leraar in data.leraren:
        if ("H6", leraar.id) in versoepelingen:
            leraar = replace(leraar, onbeschikbaar=frozenset())
        if ("H7", leraar.id) in versoepelingen:
            leraar = replace(leraar, max_uren_per_dag=maximum)
        leraren.append(leraar)
    uitgeschakeld = frozenset(f"H5:{sleutel}" for regel, sleutel in versoepelingen if regel == "H5")
    return replace(data, leraren=tuple(leraren)), uitgeschakeld


def _oplosbaar(data: ProbleemData, versoepelingen: set[Versoepeling], tijdslimiet_s: float) -> bool:
    """Is er een rooster als deze regels versoepeld zijn? (Geen tijd = niet bewezen.)"""
    versoepeld, uitgeschakeld = _pas_toe(data, versoepelingen)
    instellingen = Instellingen(tijdslimiet_s, GEEN_ZACHTE_REGELS, tijdslimiet_s)
    return solve(versoepeld, instellingen, uitgeschakeld).status in ("optimaal", "geldig")


def minimale_oorzaak(data: ProbleemData, tijdslimiet_s: float = 10) -> tuple[Versoepeling, ...] | None:
    """Een minimale set versoepelingen die het probleem oplost; None als geen set helpt."""
    huidig = set(_kandidaten(data))
    if not _oplosbaar(data, huidig, tijdslimiet_s):
        return None
    for kandidaat in _kandidaten(data):
        zonder = huidig - {kandidaat}
        if _oplosbaar(data, zonder, tijdslimiet_s):
            huidig = zonder
    return tuple(sorted(huidig))


def _slots_die_helpen(
    data: ProbleemData, leraar: Leraar, tijdslimiet_s: float
) -> list[int]:
    """De onbeschikbare tijdslots van een leraar die elk afzonderlijk het probleem oplossen."""
    helpt = []
    for slot_id in sorted(leraar.onbeschikbaar):
        aangepast = replace(leraar, onbeschikbaar=leraar.onbeschikbaar - {slot_id})
        leraren = tuple(aangepast if l.id == leraar.id else l for l in data.leraren)
        instellingen = Instellingen(tijdslimiet_s, GEEN_ZACHTE_REGELS, tijdslimiet_s)
        if solve(replace(data, leraren=leraren), instellingen).status in ("optimaal", "geldig"):
            helpt.append(slot_id)
    return helpt


def _tekst(data: ProbleemData, v: Versoepeling, enkel: bool, tijdslimiet_s: float) -> str:
    """De uitleg voor één versoepeling."""
    regel, sleutel = v
    if regel == "H5":
        return (
            f"Zonder de eis dat lessen van het type '{sleutel}' in een lokaal van dat type staan, "
            f"lukt het wel. Er zijn waarschijnlijk te weinig lokalen van het type '{sleutel}' "
            f"op de momenten dat ze nodig zijn: overweeg een extra lokaal."
        )
    leraar = data.leraar_per_id[sleutel]
    if regel == "H7":
        return (
            f"Zonder het maximum van {leraar.max_uren_per_dag} uur per dag voor {leraar.naam} lukt het wel. "
            f"Kijk of {leraar.naam} op sommige dagen meer uren mag geven."
        )
    tekst = f"Zonder de onbeschikbaarheid van {leraar.naam} lukt het wel."
    if enkel:  # alleen noemen wat uit de analyse blijkt
        slots = _slots_die_helpen(data, leraar, tijdslimiet_s)
        if slots:
            namen = ", ".join(
                f"{data.tijdslot_per_id[s].dag} uur {data.tijdslot_per_id[s].uur}" for s in slots[:3]
            )
            return tekst + f" Kijk of {leraar.naam} op {namen} toch kan."
    return tekst + f" Kijk of {leraar.naam} op meer momenten beschikbaar kan zijn."


def verklaar(data: ProbleemData, tijdslimiet_s: float = 10) -> Uitleg:
    """Leg uit waarom er geen rooster bestaat, in het Nederlands."""
    oorzaken = minimale_oorzaak(data, tijdslimiet_s)
    if oorzaken is None:
        return Uitleg(
            (),
            (
                "Ook zonder de onbeschikbaarheid, het maximum per dag en de lokaaltypes blijft er "
                "geen rooster mogelijk. Op sommige momenten zijn er te veel lessen tegelijk nodig "
                "voor dezelfde klas, leraar of hetzelfde lokaal. Controleer de lessen en het aantal lokalen.",
            ),
        )
    if len(oorzaken) > 1:
        kop = "Meerdere regels samen veroorzaken het probleem:"
        regels = tuple(_tekst(data, v, False, tijdslimiet_s) for v in oorzaken)
        return Uitleg(oorzaken, (kop, *regels))
    return Uitleg(oorzaken, (_tekst(data, oorzaken[0], True, tijdslimiet_s),))
