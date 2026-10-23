"""Harde en zachte regels voor het CP-SAT-model, elk als aparte functie.

De variabele x[l, s, r] is 1 als lesuur l (index in data.lesuren) in tijdslot s
(id) en lokaal r (id) staat.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Callable, Hashable

from ortools.sat.python import cp_model

from src.models import Lesuur, ProbleemData

Variabelen = dict[tuple[int, int, str], cp_model.IntVar]


def _groepeer(
    x: Variabelen, sleutel: Callable[[int, int, str], Hashable]
) -> dict[Hashable, list[cp_model.IntVar]]:
    """Verzamel de variabelen per groep, bepaald door sleutel(l, s, r)."""
    groepen: dict[Hashable, list[cp_model.IntVar]] = defaultdict(list)
    for (l, s, r), var in x.items():
        groepen[sleutel(l, s, r)].append(var)
    return groepen


def h1_elk_lesuur_een_keer(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H1: elk lesuur staat precies één keer ingepland."""
    per_lesuur = _groepeer(x, lambda l, s, r: l)
    for l in range(len(data.lesuren)):
        if l in per_lesuur:
            model.AddExactlyOne(per_lesuur[l])
        else:  # een lesuur zonder enige plaats kan niet ingepland worden
            model.AddBoolOr([])


def toegelaten_lokalen(lesuur: Lesuur, data: ProbleemData) -> tuple[str, ...]:
    """H5: de ids van de lokalen met het type dat het lesuur vraagt."""
    return tuple(lokaal.id for lokaal in data.lokalen if lokaal.type == lesuur.lokaaltype)


def h6_onbeschikbaarheid(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H6: een leraar staat niet ingepland op een onbeschikbaar tijdslot."""
    onbeschikbaar = {leraar.id: leraar.onbeschikbaar for leraar in data.leraren}
    for (l, s, r), var in x.items():
        if s in onbeschikbaar.get(data.lesuren[l].leraar_id, ()):
            model.Add(var == 0)


def h7_max_uren_per_dag(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H7: een leraar geeft per dag niet meer dan zijn maximum."""
    leraar = [uur.leraar_id for uur in data.lesuren]
    dag = {slot.id: slot.dag for slot in data.tijdslots}
    maximum = {l.id: l.max_uren_per_dag for l in data.leraren}
    groepen = _groepeer(x, lambda l, s, r: (leraar[l], dag[s]))
    for (leraar_id, _), vars_ in groepen.items():
        model.Add(sum(vars_) <= maximum[leraar_id])


def h2_lokaal_een_les(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H2: een lokaal heeft per tijdslot hoogstens één les."""
    for vars_ in _groepeer(x, lambda l, s, r: (s, r)).values():
        model.AddAtMostOne(vars_)


def h3_leraar_een_les(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H3: een leraar geeft per tijdslot hoogstens één les."""
    leraar = [uur.leraar_id for uur in data.lesuren]
    for vars_ in _groepeer(x, lambda l, s, r: (leraar[l], s)).values():
        model.AddAtMostOne(vars_)


def h4_klas_een_les(model: cp_model.CpModel, x: Variabelen, data: ProbleemData) -> None:
    """H4: een klas heeft per tijdslot hoogstens één les."""
    klas = [uur.klas for uur in data.lesuren]
    for vars_ in _groepeer(x, lambda l, s, r: (klas[l], s)).values():
        model.AddAtMostOne(vars_)
