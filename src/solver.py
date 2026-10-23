"""Roosteren met OR-Tools CP-SAT. Kent geen SQLite en geen Streamlit."""

from __future__ import annotations

from ortools.sat.python import cp_model

from src import constraints
from src.models import Instellingen, ProbleemData, Resultaat, Status, Toewijzing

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
    straffen: dict[str, cp_model.LinearExpr] = {}
    if gewichten.get("Z1", 0) > 0:
        straffen["Z1"] = sum(constraints.z1_tussenuren_klassen(model, x, data))
    model.Minimize(sum(gewichten[regel] * som for regel, som in straffen.items()))
    return model, x, straffen


def solve(
    data: ProbleemData,
    instellingen: Instellingen | None = None,
    uitgeschakeld: frozenset[str] = frozenset(),
) -> Resultaat:
    """Los het rooster op en geef status, toewijzingen, oplostijd en strafpunten terug.

    Zonder 'instellingen' gelden de standaardwaarden (30 s, Z1 = 10).
    """
    instellingen = instellingen or Instellingen()
    gewichten = instellingen.gewichten
    model, x, straffen = bouw_model(data, uitgeschakeld, gewichten)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = instellingen.tijdslimiet_s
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
    straf_per_regel: dict[str, int] = {}
    if toewijzingen:
        straf_per_regel = {
            regel: gewichten[regel] * solver.Value(som) for regel, som in straffen.items()
        }
    return Resultaat(
        status, toewijzingen, solver.WallTime(), sum(straf_per_regel.values()), straf_per_regel
    )
