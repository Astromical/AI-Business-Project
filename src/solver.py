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


def maak_variabelen(model: cp_model.CpModel, data: ProbleemData) -> constraints.Variabelen:
    """Maak x[l, s, r] voor elk lesuur, tijdslot en lokaal."""
    return {
        (l, slot.id, lokaal.id): model.NewBoolVar(f"x_{l}_{slot.id}_{lokaal.id}")
        for l in range(len(data.lesuren))
        for slot in data.tijdslots
        for lokaal in data.lokalen
    }


def bouw_model(data: ProbleemData) -> tuple[cp_model.CpModel, constraints.Variabelen]:
    """Bouw het CP-SAT-model met alle regels."""
    model = cp_model.CpModel()
    x = maak_variabelen(model, data)
    constraints.h1_elk_lesuur_een_keer(model, x, data)
    constraints.h2_lokaal_een_les(model, x, data)
    constraints.h3_leraar_een_les(model, x, data)
    constraints.h4_klas_een_les(model, x, data)
    return model, x


def solve(data: ProbleemData, tijdslimiet_s: float = 30) -> Resultaat:
    """Los het rooster op en geef status, toewijzingen en oplostijd terug."""
    model, x = bouw_model(data)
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
