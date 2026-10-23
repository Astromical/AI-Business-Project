"""Roosteren met OR-Tools CP-SAT. Kent geen SQLite en geen Streamlit."""

from __future__ import annotations

from ortools.sat.python import cp_model

from src import constraints
from src.models import ProbleemData, Resultaat, Status, Toewijzing

STATUS_VERTALING: dict[int, Status] = {
    cp_model.OPTIMAL: "optimaal",
    cp_model.FEASIBLE: "geldig",
    cp_model.INFEASIBLE: "onoplosbaar",
    cp_model.MODEL_INVALID: "onoplosbaar",
    cp_model.UNKNOWN: "geen_oplossing_binnen_tijd",
}


def maak_variabelen(
    model: cp_model.CpModel, data: ProbleemData, uitgeschakeld: frozenset[str] = frozenset()
) -> constraints.Variabelen:
    """Maak x[l, s, r]; met H5 alleen voor lokalen van het gevraagde type."""
    alle_lokalen = tuple(lokaal.id for lokaal in data.lokalen)
    x: constraints.Variabelen = {}
    for l, lesuur in enumerate(data.lesuren):
        lokalen = alle_lokalen if "H5" in uitgeschakeld else constraints.toegelaten_lokalen(lesuur, data)
        for slot in data.tijdslots:
            for r in lokalen:
                x[l, slot.id, r] = model.NewBoolVar(f"x_{l}_{slot.id}_{r}")
    return x


def bouw_model(
    data: ProbleemData, uitgeschakeld: frozenset[str] = frozenset()
) -> tuple[cp_model.CpModel, constraints.Variabelen]:
    """Bouw het CP-SAT-model; 'uitgeschakeld' zet regels uit (bijvoorbeeld {"H6"}) voor tests."""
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
    return model, x


def solve(
    data: ProbleemData,
    tijdslimiet_s: float = 30,
    uitgeschakeld: frozenset[str] = frozenset(),
) -> Resultaat:
    """Los het rooster op en geef status, toewijzingen en oplostijd terug."""
    model, x = bouw_model(data, uitgeschakeld)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = tijdslimiet_s
    solver.parameters.num_workers = 8
    code = solver.Solve(model)
    status = STATUS_VERTALING.get(code, "geen_oplossing_binnen_tijd")
    toewijzingen: tuple[Toewijzing, ...] = ()
    if status in ("optimaal", "geldig"):
        toewijzingen = tuple(
            Toewijzing(data.lesuren[l], s, r)
            for (l, s, r), var in x.items()
            if solver.Value(var)
        )
    return Resultaat(status, toewijzingen, solver.WallTime())
