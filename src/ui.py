"""Gedeelde Streamlit-onderdelen, zoals de zijbalk."""

from __future__ import annotations

import streamlit as st

from src import service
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
        st.caption(LABEL)
        st.divider()
        zeker = st.checkbox("Ik weet zeker dat ik alles wil wissen")
        if st.button("Database leegmaken", disabled=not zeker):
            service.maak_leeg(pad)
            _wis_berekening()
            st.success("Database leeggemaakt.")
    return pad
