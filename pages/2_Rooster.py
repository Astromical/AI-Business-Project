"""Rooster berekenen en bekijken."""

import streamlit as st

from src import service
from src.auth import mag
from src.ui import ZACHTE_REGEL_NAMEN, instellingen_zijbalk, link_naar, vereis_recht, zijbalk
from src.views import SOORTEN, keuzes, rooster_csv, rooster_stijl

st.set_page_config(page_title="Rooster", layout="wide")
gebruiker = vereis_recht("rooster")
pad = zijbalk()
instellingen = instellingen_zijbalk()

st.title("Rooster")

data, meldingen = service.laad(pad)

if not data.tijdslots and not data.lessen:
    uitleg = "Er zijn nog geen gegevens. Importeer een bestand of vul de gegevens zelf in."
    if mag(gebruiker.rol, "demodata"):
        uitleg += " Eerst proberen? Laad de voorbeelddata in de zijbalk."
    st.info(uitleg)
    link_naar("importeren", "Bestand importeren")
    link_naar("gegevens", "Gegevens zelf invullen")
    st.stop()

kolommen = st.columns(5)
for kolom, (naam, aantal) in zip(kolommen, service.aantallen(data).items()):
    kolom.metric(naam, aantal)

for melding in meldingen:
    if melding.ernst == "fout":
        st.error(melding.tekst)
    else:
        st.warning(melding.tekst)
if service.heeft_fouten(meldingen):
    st.caption("Los eerst de fouten hierboven op; daarna kun je het rooster berekenen.")
    link_naar("gegevens", "Gegevens aanpassen")

if st.button("Rooster berekenen", disabled=service.heeft_fouten(meldingen)):
    with st.spinner("Eerst een geldig rooster zoeken, daarna verbeteren..."):
        st.session_state["berekening"] = service.bereken(data, instellingen)

berekening = st.session_state.get("berekening")
if berekening is not None and not service.is_actueel(berekening, data):
    # de database is veranderd sinds het rekenen (bijvoorbeeld in een ander tabblad)
    st.session_state.pop("berekening", None)
    berekening = None
    st.info(
        "De gegevens zijn veranderd sinds de laatste berekening. Bereken het rooster opnieuw."
    )
berekening = berekening or service.bewaard_rooster(pad, data, instellingen.zware_vakken)
if berekening is not None:
    resultaat = berekening.resultaat
    kolommen = st.columns(4)
    kolommen[0].metric("Status", resultaat.status)
    kolommen[1].metric(
        "Oplostijd (s)", "-" if berekening.bewaard else f"{resultaat.oplostijd_s:.1f}"
    )
    heeft_rooster = bool(
        resultaat.toewijzingen
    )  # zonder rooster valt er niets te tellen
    kolommen[2].metric(
        "Schendingen", len(berekening.schendingen) if heeft_rooster else "-"
    )
    kolommen[3].metric("Strafscore", resultaat.strafscore if heeft_rooster else "-")
    kolommen = st.columns(len(ZACHTE_REGEL_NAMEN))
    for kolom, (regel, naam) in zip(kolommen, ZACHTE_REGEL_NAMEN.items()):
        kolom.metric(naam, berekening.tellingen.get(regel, 0) if heeft_rooster else "-")
    for schending in berekening.schendingen:
        st.error(f"{schending.regel}: {schending.tekst}")
    if resultaat.status == "onoplosbaar":
        st.error("Er bestaat geen rooster dat aan alle harde regels voldoet.")
        for regel in berekening.uitleg:
            st.info(regel)
    elif resultaat.status == "geen_oplossing_binnen_tijd":
        st.warning(
            f"Na {instellingen.max_tijd_zoeken_s:.0f} seconden zoeken is nog geen geldig rooster "
            "gevonden. Controleer of de gegevens niet te krap zijn, of verhoog max_tijd_zoeken_s "
            "in config.toml."
        )
    if berekening.bewaard:
        st.caption("Dit is het rooster dat eerder in de database is opgeslagen.")
    else:
        verbeteren = resultaat.oplostijd_s - resultaat.tijd_zoeken_s
        st.caption(
            f"Zoeken naar een geldig rooster: {resultaat.tijd_zoeken_s:.1f} s. "
            f"Verbeteren: {verbeteren:.1f} s."
        )
    if resultaat.toewijzingen:
        opslaan, download = st.columns(2)
        if opslaan.button("Opslaan in database"):
            service.bewaar(pad, resultaat.toewijzingen)
            st.success("Rooster opgeslagen.")
        download.download_button(
            "Download CSV",
            rooster_csv(data, resultaat.toewijzingen),
            file_name="rooster.csv",
            mime="text/csv",
        )
        tabs = st.tabs(["Per klas", "Per leraar", "Per lokaal"])
        for tab, soort in zip(tabs, SOORTEN):
            with tab:
                opties = keuzes(data, soort)
                id_ = st.selectbox(
                    f"Kies een {soort}",
                    [i for i, _ in opties],
                    format_func=dict(opties).get,
                    key=f"keuze_{soort}",
                )
                st.table(rooster_stijl(data, resultaat.toewijzingen, soort, id_))
