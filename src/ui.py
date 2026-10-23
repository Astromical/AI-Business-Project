"""Gedeelde Streamlit-onderdelen, zoals de zijbalk."""

from __future__ import annotations

import streamlit as st

from src import service
from src.config import laad_instellingen
from src.models import Instellingen
from src.seed import LABEL

STANDAARD_PAD = "data/rooster.db"


def _wis_berekening() -> None:
    """Vergeet het berekende rooster als de gegevens veranderen."""
    st.session_state.pop("berekening", None)


def zijbalk() -> str:
    """Toon de zijbalk met databasepad en knoppen; geef het pad terug."""
    st.session_state.setdefault("pad", STANDAARD_PAD)
    with st.sidebar:
        st.header("Database")
        pad = st.text_input("Databasepad", key="pad")
        if st.button("Voorbeelddata laden"):
            service.vul_voorbeeld(pad, "voorbeeld")
            _wis_berekening()
            st.success("Voorbeelddata geladen.")
        if st.button("Onmogelijk voorbeeld laden"):
            service.vul_voorbeeld(pad, "onmogelijk")
            _wis_berekening()
            st.success("Onmogelijk voorbeeld geladen.")
        if st.button("Groot voorbeeld laden (traag)"):
            service.vul_voorbeeld(pad, "groot")
            _wis_berekening()
            st.success("Groot voorbeeld geladen: rekenen duurt langer dan 30 seconden.")
        st.caption(LABEL)
        st.divider()
        zeker = st.checkbox("Ik weet zeker dat ik alles wil wissen")
        if st.button("Database leegmaken", disabled=not zeker):
            service.maak_leeg(pad)
            _wis_berekening()
            st.success("Database leeggemaakt.")
    return pad


def instellingen_zijbalk() -> Instellingen:
    """Toon schuifregelaars voor verbetertijd en gewicht van Z1; start vanuit config.toml."""
    standaard = laad_instellingen()
    with st.sidebar:
        st.header("Instellingen")
        tijdslimiet = st.slider(
            "Tijd om te verbeteren (seconden)",
            1,
            120,
            int(standaard.tijdslimiet_s),
            key="tijdslimiet_s",
            help="Loopt pas zodra er een geldig rooster is gevonden.",
        )
        z1 = st.slider(
            "Gewicht tussenuren klassen (Z1)", 0, 20, standaard.gewichten["Z1"], key="gewicht_z1"
        )
        st.caption(
            f"Zoeken naar een eerste geldig rooster duurt hoogstens "
            f"{standaard.max_tijd_zoeken_s:.0f} seconden (instelbaar in config.toml)."
        )
    return Instellingen(
        float(tijdslimiet), {**standaard.gewichten, "Z1": z1}, standaard.max_tijd_zoeken_s
    )
