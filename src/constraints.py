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


def _reif_of(model: cp_model.CpModel, literals: list[cp_model.IntVar]) -> cp_model.IntVar:
    """Een variabele die 1 is precies dan als minstens één literal 1 is."""
    var = model.NewBoolVar("of")
    model.AddBoolOr(literals).OnlyEnforceIf(var)
    model.AddBoolAnd([lit.Not() for lit in literals]).OnlyEnforceIf(var.Not())
    return var


def z1_tussenuren_klassen(
    model: cp_model.CpModel, x: Variabelen, data: ProbleemData
) -> list[cp_model.IntVar]:
    """Z1: geef een strafvariabele per tussenuur van een klas."""
    return _tussenuren(model, x, data, lambda uur: uur.klas, data.klassen)


def z2_tussenuren_leraren(
    model: cp_model.CpModel, x: Variabelen, data: ProbleemData
) -> list[cp_model.IntVar]:
    """Z2: geef een strafvariabele per tussenuur van een leraar."""
    leraren = tuple(leraar.id for leraar in data.leraren)
    return _tussenuren(model, x, data, lambda uur: uur.leraar_id, leraren)


def z3_vak_een_keer_per_dag(
    model: cp_model.CpModel, x: Variabelen, data: ProbleemData
) -> list[cp_model.IntVar]:
    """Z3: per klas, vak en dag een straf van max(0, n - 1) voor n lesuren van dat vak.

    De straf is met AddMaxEquality exact gelijk aan max(0, n - 1), niet alleen een ondergrens.
    """
    vak = [(uur.klas, uur.vak) for uur in data.lesuren]
    totaal: dict[tuple[str, str], int] = defaultdict(int)
    for sleutel in vak:
        totaal[sleutel] += 1
    dag = {slot.id: slot.dag for slot in data.tijdslots}
    groepen = _groepeer(x, lambda l, s, r: (vak[l], dag[s]))
    straf: list[cp_model.IntVar] = []
    for ((klas, naam), d), vars_ in groepen.items():
        n_max = totaal[klas, naam]
        if n_max < 2:  # één lesuur per week kan nooit dubbel staan
            continue
        n = model.NewIntVar(0, n_max, f"n_{klas}_{naam}_{d}")
        model.Add(n == sum(vars_))
        dubbel = model.NewIntVar(0, n_max - 1, f"dubbel_{klas}_{naam}_{d}")
        model.AddMaxEquality(dubbel, [n - 1, 0])
        straf.append(dubbel)
    return straf


def z4_zware_vakken_laatste_uur(
    model: cp_model.CpModel,
    x: Variabelen,
    data: ProbleemData,
    zware_vakken: tuple[str, ...] = (),
) -> list[cp_model.IntVar]:
    """Z4: de x-variabelen van zware vakken in het laatste uur van een dag.

    Het laatste uur is per dag het hoogste uur in de tijdslots, zodat een kortere dag
    (bijvoorbeeld woensdag) meetelt met zijn eigen laatste uur.
    """
    zwaar = {vak.lower() for vak in zware_vakken}
    laatste: dict[str, int] = {}
    for slot in data.tijdslots:
        laatste[slot.dag] = max(laatste.get(slot.dag, 0), slot.uur)
    laatste_slots = {slot.id for slot in data.tijdslots if slot.uur == laatste[slot.dag]}
    return [
        var
        for (l, s, r), var in x.items()
        if s in laatste_slots and data.lesuren[l].vak.lower() in zwaar
    ]


def _tussenuren(
    model: cp_model.CpModel,
    x: Variabelen,
    data: ProbleemData,
    groep_van: Callable[[Lesuur], str],
    groepen: tuple[str, ...],
) -> list[cp_model.IntVar]:
    """Strafvariabelen voor de tussenuren per groep (klas of leraar) en dag.

    Een tussenuur is een vrij uur met eerder en later die dag nog een les. Alle
    hulpvariabelen zijn in beide richtingen gekoppeld, dus een strafvariabele is
    precies dan 1 als er echt een tussenuur is.
    """
    groep = [groep_van(uur) for uur in data.lesuren]
    per_groep_slot = _groepeer(x, lambda l, s, r: (groep[l], s))
    straf: list[cp_model.IntVar] = []
    for g in groepen:
        for dag in data.dagen:
            slots = sorted((s for s in data.tijdslots if s.dag == dag), key=lambda s: s.uur)
            bezet = []
            for slot in slots:
                b = model.NewBoolVar(f"bezet_{g}_{slot.id}")
                model.Add(sum(per_groep_slot.get((g, slot.id), [])) == b)
                bezet.append(b)
            straf += _tussenuren_van_dag(model, bezet)
    return straf


def _tussenuren_van_dag(
    model: cp_model.CpModel, bezet: list[cp_model.IntVar]
) -> list[cp_model.IntVar]:
    """Strafvariabelen voor de binnenste uren van één dag (eerste en laatste kunnen geen gat zijn)."""
    n = len(bezet)
    if n < 3:
        return []
    eerder = [None, bezet[0]]  # eerder[i]: er is een les op een uur voor uur i
    for i in range(1, n - 2):
        eerder.append(_reif_of(model, [eerder[i], bezet[i]]))
    later = [None] * n  # later[i]: er is een les op een uur na uur i
    later[n - 2] = bezet[n - 1]
    for i in range(n - 3, 0, -1):
        later[i] = _reif_of(model, [later[i + 1], bezet[i + 1]])
    straf = []
    for i in range(1, n - 1):
        t = model.NewBoolVar(f"tussen_{i}")
        model.AddBoolAnd([bezet[i].Not(), eerder[i], later[i]]).OnlyEnforceIf(t)
        model.AddBoolOr([bezet[i], eerder[i].Not(), later[i].Not()]).OnlyEnforceIf(t.Not())
        straf.append(t)
    return straf
