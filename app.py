"""Startpunt van de schoolrooster-solver: inloggen en navigatie per rol."""

import streamlit as st

from src import service
from src.auth import mag
from src.ui import (
    PAGINAS,
    huidige_gebruiker,
    inlogscherm,
    lege_start,
    link_naar,
    moet_wachtwoord_wijzigen,
    schrijf_sessiecookie,
    wachtwoordscherm,
    zijbalk,
)


def _stap_gegevens(pad: str, demodata: bool) -> None:
    """Stap 1: toon wat er al ingevoerd is en waar je gegevens toevoegt."""
    st.subheader("1. Gegevens invoeren")
    data, meldingen = service.laad(pad)
    if not data.lesuren:
        lege_start(demodata)
        return
    tellers = service.aantallen(data)
    st.success(
        f"Ingevoerd: {tellers['Klassen']} klassen, {tellers['Leraren']} leraren "
        f"en {tellers['Lesuren']} lesuren per week."
    )
    fouten = [m.tekst for m in meldingen if m.ernst == "fout"]
    if fouten:
        st.error("Los dit eerst op, daarna kun je het rooster berekenen:\n\n" + "\n".join(f"- {t}" for t in fouten))
    link_naar("importeren", "Bestand importeren")
    link_naar("gegevens", "Gegevens zelf invullen of aanpassen")


def _uitleg_leraar() -> None:
    """Startpagina voor een leraar: wat je kunt zien en waar je terechtkunt."""
    st.write("Welkom! Hier vind je je eigen weekrooster.")
    st.markdown(
        "- Op **Mijn rooster** zie je al je lessen van de week: welk vak, welke klas en in welk lokaal.\n"
        "- Je ziet alleen het rooster dat de roostermaker gepubliceerd heeft. "
        "Een nieuwe versie verschijnt pas als die gepubliceerd is.\n"
        "- Je kunt het rooster alleen bekijken. Klopt er iets niet, laat het dan weten aan de roostermaker."
    )
    st.markdown(
        "**Wachtwoord wijzigen:** vraag de roostermaker om een nieuw wachtwoord. "
        "Bij de volgende keer inloggen kies je dan zelf een wachtwoord."
    )
    link_naar("eigen_rooster", "Mijn rooster bekijken")


def startpagina() -> None:
    """Uitleg na het inloggen: welke stappen er zijn en waar je ze vindt."""
    pad = zijbalk()
    gebruiker = huidige_gebruiker()
    st.title("Schoolrooster-solver")
    if gebruiker is None or not mag(gebruiker.rol, "rooster"):
        _uitleg_leraar()
        return
    st.write("Een weekrooster maken gaat in drie stappen.")
    _stap_gegevens(pad, mag(gebruiker.rol, "demodata"))
    st.subheader("2. Rooster berekenen")
    st.write("Bereken het rooster, controleer het en sla het op.")
    link_naar("rooster", "Rooster berekenen")
    st.subheader("3. Rooster delen")
    st.write(
        "Een opgeslagen rooster is eerst een concept. Keur het goed en publiceer het op de pagina "
        "Rooster; pas dan zien leraren met een account het op de pagina Mijn rooster."
    )
    link_naar("accounts", "Accounts voor leraren beheren")


st.set_page_config(page_title="Schoolrooster-solver", layout="wide")
gebruiker = huidige_gebruiker()
schrijf_sessiecookie()
if gebruiker is None:
    # ook nu st.navigation; de map heet paginas/ en niet pages/, anders toont Streamlit
    # bij het laden eerst even een eigen menu met alle pagina's
    st.navigation([st.Page(inlogscherm, title="Inloggen")]).run()
elif moet_wachtwoord_wijzigen(gebruiker):
    st.navigation([st.Page(wachtwoordscherm, title="Nieuw wachtwoord")]).run()
else:
    paginas = [st.Page(startpagina, title="Start", default=True)]
    paginas += [
        st.Page(bestand, title=titel)
        for recht, (bestand, titel) in PAGINAS.items()
        if mag(gebruiker.rol, recht)
    ]
    st.navigation(paginas).run()
