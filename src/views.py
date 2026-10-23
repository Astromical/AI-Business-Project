"""Het rooster als tabellen per klas, leraar of lokaal. Kent geen Streamlit."""

from __future__ import annotations

import hashlib
from typing import Literal

import pandas as pd
from pandas.io.formats.style import Styler

from src.models import ProbleemData, Toewijzing

Soort = Literal["klas", "leraar", "lokaal"]
SOORTEN: tuple[Soort, ...] = ("klas", "leraar", "lokaal")


def keuzes(data: ProbleemData, soort: Soort) -> list[tuple[str, str]]:
    """De te kiezen (id, naam)-paren voor een soort weergave."""
    if soort == "klas":
        return [(klas, klas) for klas in data.klassen]
    if soort == "leraar":
        return [(leraar.id, leraar.naam) for leraar in data.leraren]
    return [(lokaal.id, lokaal.naam) for lokaal in data.lokalen]


def _hoort_bij(t: Toewijzing, soort: Soort, id: str) -> bool:
    """Hoort deze toewijzing bij de gekozen klas, leraar of lokaal?"""
    if soort == "klas":
        return t.lesuur.klas == id
    if soort == "leraar":
        return t.lesuur.leraar_id == id
    return t.lokaal_id == id


def _tekst(t: Toewijzing, soort: Soort, data: ProbleemData) -> str:
    """De celtekst: vak plus de twee andere gegevens."""
    lokaal = data.lokaal_per_id[t.lokaal_id].naam
    leraar = data.leraar_per_id[t.lesuur.leraar_id].naam
    if soort == "klas":
        return f"{t.lesuur.vak}\n{leraar}\n{lokaal}"
    if soort == "leraar":
        return f"{t.lesuur.vak}\n{t.lesuur.klas}\n{lokaal}"
    return f"{t.lesuur.vak}\n{t.lesuur.klas}\n{leraar}"


def _lege_tabel(data: ProbleemData) -> pd.DataFrame:
    """Lege tabel met uren als rijen en dagen als kolommen."""
    uren = sorted({slot.uur for slot in data.tijdslots})
    tabel = pd.DataFrame("", index=uren, columns=list(data.dagen))
    tabel.index.name = "uur"
    return tabel


def _vul(data, toewijzingen, soort, id, tekst) -> pd.DataFrame:
    """Vul een tabel met tekst(t) voor elke toewijzing die bij id hoort."""
    tabel = _lege_tabel(data)
    for t in toewijzingen:
        if _hoort_bij(t, soort, id):
            slot = data.tijdslot_per_id[t.tijdslot_id]
            tabel.loc[slot.uur, slot.dag] = tekst(t)
    return tabel


def rooster_tabel(
    data: ProbleemData, toewijzingen: tuple[Toewijzing, ...], soort: Soort, id: str
) -> pd.DataFrame:
    """Het rooster voor één klas, leraar of lokaal: rijen zijn uren, kolommen dagen."""
    return _vul(data, toewijzingen, soort, id, lambda t: _tekst(t, soort, data))


def vak_kleur(vak: str) -> str:
    """Een vaste, lichte achtergrondkleur voor een vak."""
    tint = int(hashlib.md5(vak.encode("utf-8")).hexdigest(), 16) % 360
    return f"hsl({tint}, 70%, 85%)"


def rooster_stijl(
    data: ProbleemData, toewijzingen: tuple[Toewijzing, ...], soort: Soort, id: str
) -> Styler:
    """Het rooster met per vak een vaste kleur en donkere tekst."""
    tabel = rooster_tabel(data, toewijzingen, soort, id)
    vakken = _vul(data, toewijzingen, soort, id, lambda t: t.lesuur.vak)
    kleuren = vakken.map(
        lambda vak: f"background-color: {vak_kleur(vak)}; color: #1a1a1a" if vak else ""
    )
    return tabel.style.apply(lambda _: kleuren, axis=None).set_properties(
        **{"white-space": "pre-line", "text-align": "left"}
    )


def rooster_csv(data: ProbleemData, toewijzingen: tuple[Toewijzing, ...]) -> str:
    """Het hele rooster als CSV met de kolommen klas, dag, uur, vak, leraar, lokaal."""
    dag_volgorde = {dag: i for i, dag in enumerate(data.dagen)}
    rijen = []
    for t in toewijzingen:
        slot = data.tijdslot_per_id[t.tijdslot_id]
        rijen.append(
            {
                "klas": t.lesuur.klas,
                "dag": slot.dag,
                "uur": slot.uur,
                "vak": t.lesuur.vak,
                "leraar": data.leraar_per_id[t.lesuur.leraar_id].naam,
                "lokaal": data.lokaal_per_id[t.lokaal_id].naam,
            }
        )
    tabel = pd.DataFrame(rijen, columns=["klas", "dag", "uur", "vak", "leraar", "lokaal"])
    tabel["_dag"] = tabel["dag"].map(dag_volgorde)
    tabel = tabel.sort_values(["klas", "_dag", "uur"]).drop(columns="_dag")
    return tabel.to_csv(index=False, lineterminator="\n")
