"""Startpunt van de schoolrooster-solver: inloggen en navigatie per rol."""

import streamlit as st

from src.auth import Recht, mag
from src.ui import huidige_gebruiker, inlogscherm, zijbalk

# recht -> (pagina, titel). De navigatie toont alleen wat de rol mag.
PAGINAS: dict[Recht, tuple[str, str]] = {
    "gegevens": ("pages/1_Gegevens.py", "Gegevens"),
    "importeren": ("pages/6_Importeren.py", "Importeren"),
    "rooster": ("pages/2_Rooster.py", "Rooster"),
    "eigen_rooster": ("pages/3_Mijn_rooster.py", "Mijn rooster"),
    "accounts": ("pages/4_Gebruikers.py", "Gebruikers"),
}


def startpagina() -> None:
    """Korte uitleg na het inloggen."""
    zijbalk()
    st.title("Schoolrooster-solver")
    st.write(
        "Dit prototype berekent een weekrooster voor een middelbare school met OR-Tools. "
        "Kies in de zijbalk een pagina."
    )


st.set_page_config(page_title="Schoolrooster-solver", layout="wide")
gebruiker = huidige_gebruiker()
if gebruiker is None:
    # ook nu st.navigation, anders toont Streamlit de map pages/ in de zijbalk
    st.navigation([st.Page(inlogscherm, title="Inloggen")]).run()
else:
    paginas = [st.Page(startpagina, title="Start", default=True)]
    paginas += [
        st.Page(bestand, title=titel)
        for recht, (bestand, titel) in PAGINAS.items()
        if mag(gebruiker.rol, recht)
    ]
    st.navigation(paginas).run()
