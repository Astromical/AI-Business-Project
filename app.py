"""Startpagina van de schoolrooster-solver."""

import streamlit as st

from src.ui import zijbalk

st.set_page_config(page_title="Schoolrooster-solver", layout="wide")
zijbalk()

st.title("Schoolrooster-solver")
st.write(
    "Dit prototype berekent een weekrooster voor een middelbare school met OR-Tools. "
    "Laad eerst gegevens in de zijbalk en ga dan naar de pagina **Rooster**."
)
