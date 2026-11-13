"""Roosteren met OR-Tools CP-SAT. Kent geen SQLite en geen Streamlit."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from typing import Callable

from ortools.sat.python import cp_model

from src import constraints
from src.models import (
    STANDAARD_GEWICHTEN,
    Instellingen,
    ProbleemData,
    Resultaat,
    Status,
    Toewijzing,
)

STATUS_VERTALING: dict[int, Status] = {
    cp_model.OPTIMAL: "optimaal",
    cp_model.FEASIBLE: "geldig",
    cp_model.INFEASIBLE: "onoplosbaar",
    cp_model.MODEL_INVALID: "onoplosbaar",
    cp_model.UNKNOWN: "geen_oplossing_binnen_tijd",
}

ZachteRegel = Callable[
    [cp_model.CpModel, constraints.Variabelen, ProbleemData], list[cp_model.IntVar]
]

# De gebouwde zachte regels: regelnaam -> functie die de strafvariabelen geeft.
ZACHTE_REGELS: dict[str, ZachteRegel] = {
    "Z1": constraints.z1_tussenuren_klassen,
    "Z2": constraints.z2_tussenuren_leraren,
    "Z3": constraints.z3_vak_een_keer_per_dag,
    "Z4": constraints.z4_zware_vakken_laatste_uur,  # bouw_model geeft de zware vakken mee
}

# Alle zachte regels uit (ook de nog niet gebouwde), bijvoorbeeld voor fase 1.
GEEN_ZACHTE_REGELS: dict[str, int] = dict.fromkeys(STANDAARD_GEWICHTEN, 0)


def actieve_regels(gewichten: dict[str, int]) -> list[str]:
    """De gebouwde zachte regels met een gewicht groter dan 0; een ontbrekende regel telt als 0."""
    return [regel for regel in ZACHTE_REGELS if gewichten.get(regel, 0) > 0]


def maak_variabelen(
    model: cp_model.CpModel, data: ProbleemData, uitgeschakeld: frozenset[str] = frozenset()
) -> constraints.Variabelen:
    """Maak x[l, s, r]; met H5 alleen voor lokalen van het gevraagde type."""
    alle_lokalen = tuple(lokaal.id for lokaal in data.lokalen)
    x: constraints.Variabelen = {}
    for l, lesuur in enumerate(data.lesuren):
        h5_uit = "H5" in uitgeschakeld or f"H5:{lesuur.lokaaltype}" in uitgeschakeld
        lokalen = alle_lokalen if h5_uit else constraints.toegelaten_lokalen(lesuur, data)
        for slot in data.tijdslots:
            for r in lokalen:
                x[l, slot.id, r] = model.NewBoolVar(f"x_{l}_{slot.id}_{r}")
    return x


def bouw_model(
    data: ProbleemData,
    uitgeschakeld: frozenset[str] = frozenset(),
    gewichten: dict[str, int] | None = None,
    zware_vakken: tuple[str, ...] = (),
) -> tuple[cp_model.CpModel, constraints.Variabelen, dict[str, cp_model.LinearExpr]]:
    """Bouw het CP-SAT-model.

    'uitgeschakeld' zet harde regels uit (bijvoorbeeld {"H6"}) voor tests. Zachte
    regels met gewicht 0 worden niet gebouwd. Geeft ook de strafsom per zachte regel.
    """
    model = cp_model.CpModel()
    x = maak_variabelen(model, data, uitgeschakeld)
    constraints.h1_elk_lesuur_een_keer(model, x, data)
    constraints.h2_lokaal_een_les(model, x, data)
    constraints.h3_leraar_een_les(model, x, data)
    constraints.h4_klas_een_les(model, x, data)
    if "H6" not in uitgeschakeld:
        constraints.h6_onbeschikbaarheid(model, x, data)
    if "H7" not in uitgeschakeld:
        constraints.h7_max_uren_per_dag(model, x, data)
    gewichten = Instellingen().gewichten if gewichten is None else gewichten
    regels = dict(ZACHTE_REGELS)
    regels["Z4"] = partial(constraints.z4_zware_vakken_laatste_uur, zware_vakken=zware_vakken)
    straffen: dict[str, cp_model.LinearExpr] = {
        regel: sum(regels[regel](model, x, data)) for regel in actieve_regels(gewichten)
    }
    model.Minimize(sum(gewichten[regel] * som for regel, som in straffen.items()))
    return model, x, straffen


MINIMUM_FASE_2_S = 1.0  # fase 2 krijgt minstens zoveel tijd om het startrooster te laden
Oplossing = dict[tuple[int, int, str], int]


def _los_op(model: cp_model.CpModel, tijdslimiet_s: float) -> tuple[cp_model.CpSolver, Status]:
    """Draai CP-SAT met een tijdslimiet en vertaal de status."""
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = tijdslimiet_s
    solver.parameters.num_workers = 8
    _lichte_presolve(solver)
    code = solver.Solve(model)
    return solver, STATUS_VERTALING.get(code, "geen_oplossing_binnen_tijd")


def _lichte_presolve(solver: cp_model.CpSolver) -> None:
    """Beperk de voorbereiding (presolve) van CP-SAT.

    Op de grote variant ging de volledige presolve met alle tijd van fase 2 lopen,
    zodat er nooit gezocht werd. Licht: fase 1 daar 8 s in plaats van 23 s, en fase 2
    vindt binnen 30 s weer betere roosters.
    """
    solver.parameters.max_presolve_iterations = 1
    solver.parameters.cp_model_probing_level = 0
    solver.parameters.symmetry_level = 0


def _toewijzingen(data: ProbleemData, oplossing: Oplossing) -> tuple[Toewijzing, ...]:
    """Zet een oplossing (waarde per x-variabele) om in toewijzingen."""
    return tuple(
        Toewijzing(data.lesuren[l], s, r) for (l, s, r), waarde in oplossing.items() if waarde
    )


def solve(
    data: ProbleemData,
    instellingen: Instellingen | None = None,
    uitgeschakeld: frozenset[str] = frozenset(),
) -> Resultaat:
    """Los het rooster op in twee fases en geef status, toewijzingen, tijden en strafpunten.

    Fase 1 zoekt alleen een rooster dat alle harde regels haalt, tot hoogstens
    max_tijd_zoeken_s. Lukt dat, dan begint de tijdslimiet te lopen: fase 2 verbetert
    dat rooster voor de zachte regels, met het rooster uit fase 1 als startpunt. Zo is
    er altijd een werkbaar rooster zodra er één gevonden is.
    """
    instellingen = instellingen or Instellingen()
    model, x, _ = bouw_model(data, uitgeschakeld, GEEN_ZACHTE_REGELS)
    solver, status = _los_op(model, instellingen.max_tijd_zoeken_s)
    tijd = solver.WallTime()
    if status not in ("optimaal", "geldig"):
        return Resultaat(status, (), tijd, tijd_zoeken_s=tijd)
    oplossing = {sleutel: solver.Value(var) for sleutel, var in x.items()}
    if not actieve_regels(instellingen.gewichten):  # niets te verbeteren
        return Resultaat(status, _toewijzingen(data, oplossing), tijd, tijd_zoeken_s=tijd)
    limiet = max(instellingen.tijdslimiet_s, MINIMUM_FASE_2_S)
    return _verbeter(data, uitgeschakeld, instellingen, oplossing, limiet, tijd)


def _verbeter(
    data: ProbleemData,
    uitgeschakeld: frozenset[str],
    instellingen: Instellingen,
    start: Oplossing,
    tijdslimiet_s: float,
    tijd_fase_1: float,
) -> Resultaat:
    """Fase 2: minimaliseer de strafpunten, vertrekkend van het rooster uit fase 1.

    Het startrooster gaat als volledige hint mee (ook de hulpvariabelen van de zachte
    regels), zodat CP-SAT het meteen als oplossing heeft en alleen nog moet verbeteren.
    """
    gewichten, zware_vakken = instellingen.gewichten, instellingen.zware_vakken
    waarden, straf, tijd_doorrekenen = _vast_rooster(
        data, uitgeschakeld, gewichten, start, zware_vakken
    )
    model, x, straffen = bouw_model(data, uitgeschakeld, gewichten, zware_vakken)
    if waarden is not None:  # niet doorgerekend: fase 2 zoekt dan zonder hint
        _zet_hint(model, waarden)
    solver, status = _los_op(model, tijdslimiet_s)
    tijd = tijd_fase_1 + tijd_doorrekenen + solver.WallTime()
    if status in ("optimaal", "geldig"):
        oplossing = {sleutel: solver.Value(var) for sleutel, var in x.items()}
        straf = {regel: gewichten[regel] * solver.Value(som) for regel, som in straffen.items()}
        return Resultaat(
            status, _toewijzingen(data, oplossing), tijd, sum(straf.values()), straf, tijd_fase_1
        )
    # Fase 2 kwam niet tot een rooster: houd het startrooster met zijn eigen straf
    # (None als die niet uit te rekenen was; het rooster zelf blijft geldig).
    strafscore = sum(straf.values()) if straf is not None else None
    return Resultaat(
        "geldig", _toewijzingen(data, start), tijd, strafscore, straf or {}, tijd_fase_1
    )


def verbeter_verder(
    data: ProbleemData,
    toewijzingen: tuple[Toewijzing, ...],
    instellingen: Instellingen | None = None,
    uitgeschakeld: frozenset[str] = frozenset(),
) -> Resultaat:
    """Reken verder vanaf een bestaand geldig rooster; het resultaat is nooit slechter.

    Het bestaande rooster is de veilige versie: de solver vertrekt ervan en krijgt de
    volledige tijdslimiet. Vindt hij niets beters, dan blijft het rooster ongewijzigd.
    """
    instellingen = instellingen or Instellingen()
    gewichten, zware_vakken = instellingen.gewichten, instellingen.zware_vakken
    start = _als_oplossing(data, toewijzingen, uitgeschakeld)
    straf = waardeer(data, uitgeschakeld, gewichten, start, zware_vakken)
    if straf is None:  # straf van het rooster onbekend: niets om mee te vergelijken
        veilig = Resultaat("geldig", tuple(toewijzingen), 0.0, None, {})
    else:
        veilig = Resultaat("geldig", tuple(toewijzingen), 0.0, sum(straf.values()), straf)
    if veilig.strafscore == 0:  # niets meer te verbeteren
        return replace(veilig, status="optimaal")
    limiet = max(instellingen.tijdslimiet_s, MINIMUM_FASE_2_S)
    nieuw = _verbeter(data, uitgeschakeld, instellingen, start, limiet, 0.0)
    if _slechter(nieuw.strafscore, veilig.strafscore):  # vangnet: nooit slechter teruggeven
        return replace(veilig, oplostijd_s=nieuw.oplostijd_s)
    return nieuw


def _slechter(nieuw: int | None, veilig: int | None) -> bool:
    """Is de nieuwe strafscore slechter dan de veilige? Onbekend (None) telt als slechter."""
    if veilig is None:
        return False
    return nieuw is None or nieuw > veilig


def _als_oplossing(
    data: ProbleemData, toewijzingen: tuple[Toewijzing, ...], uitgeschakeld: frozenset[str]
) -> Oplossing:
    """Zet toewijzingen om in een waarde per x-variabele; fout als het rooster niet past."""
    sleutels = maak_variabelen(cp_model.CpModel(), data, uitgeschakeld).keys()
    index = {(uur.les_id, uur.volgnummer): l for l, uur in enumerate(data.lesuren)}
    oplossing = dict.fromkeys(sleutels, 0)
    for t in toewijzingen:
        l = index.get((t.lesuur.les_id, t.lesuur.volgnummer), -1)
        sleutel = (l, t.tijdslot_id, t.lokaal_id)
        if sleutel not in oplossing:
            raise ValueError("Het rooster past niet bij de huidige gegevens.")
        oplossing[sleutel] = 1
    if sum(oplossing.values()) != len(data.lesuren):
        raise ValueError("Het rooster plant niet elk lesuur precies één keer in.")
    return oplossing


WAARDEER_LIMIET_S = 30.0  # een volledig vastgezet rooster is normaal in milliseconden doorgerekend


def waardeer(
    data: ProbleemData,
    uitgeschakeld: frozenset[str],
    gewichten: dict[str, int],
    oplossing: Oplossing,
    zware_vakken: tuple[str, ...] = (),
) -> dict[str, int] | None:
    """De strafpunten per zachte regel van een vast rooster (alle x vastgezet).

    Geeft None als de strafpunten niet uit te rekenen zijn; het rooster blijft dan bruikbaar.
    """
    return _vast_rooster(data, uitgeschakeld, gewichten, oplossing, zware_vakken)[1]


def _vast_rooster(
    data: ProbleemData,
    uitgeschakeld: frozenset[str],
    gewichten: dict[str, int],
    oplossing: Oplossing,
    zware_vakken: tuple[str, ...],
) -> tuple[list[int] | None, dict[str, int] | None, float]:
    """Reken een vast rooster door: waarde van elke modelvariabele, straf per regel en tijd.

    Omdat bouw_model altijd dezelfde variabelen in dezelfde volgorde maakt, passen de
    waarden als volledige hint op een nieuw model met dezelfde gewichten. Lukt het
    doorrekenen niet binnen WAARDEER_LIMIET_S, dan zijn waarden en straf None.
    """
    model, x, straffen = bouw_model(data, uitgeschakeld, gewichten, zware_vakken)
    for sleutel, var in x.items():
        model.Add(var == oplossing[sleutel])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = WAARDEER_LIMIET_S
    solver.parameters.num_workers = 8
    _lichte_presolve(solver)
    if solver.Solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None, solver.WallTime()
    straf = {regel: gewichten[regel] * solver.Value(som) for regel, som in straffen.items()}
    return list(solver.ResponseProto().solution), straf, solver.WallTime()


def _zet_hint(model: cp_model.CpModel, waarden: list[int]) -> None:
    """Geef elke variabele van het model een startwaarde (een volledige hint)."""
    proto = model.Proto()
    if len(waarden) != len(proto.variables):
        raise RuntimeError("De hint past niet op het model.")
    proto.solution_hint.vars.extend(range(len(waarden)))
    proto.solution_hint.values.extend(waarden)
