"""Accounts beheren: aanmaken, rol en leraar wijzigen, wachtwoord zetten en verwijderen."""

import pandas as pd
import streamlit as st

from src import service
from src.db import OpslaanFout
from src.models import ROLLEN, Gebruiker
from src.ui import vereis_recht, zijbalk

st.set_page_config(page_title="Gebruikers", layout="wide")
vereis_recht("accounts")
pad = zijbalk()

st.title("Gebruikers")
if "gebruikers_melding" in st.session_state:
    st.success(st.session_state.pop("gebruikers_melding"))

leraren = {leraar.id: leraar.naam for leraar in service.laad(pad)[0].leraren}
leraar_keuzes = [None, *leraren]


def toon_leraar(leraar_id: str | None) -> str:
    """De naam voor de keuzelijst; None betekent geen koppeling."""
    return "Geen leraar" if leraar_id is None else leraren.get(leraar_id, leraar_id)


def voer_uit(actie, melding: str, *argumenten) -> None:
    """Voer een wijziging uit en toon de uitkomst."""
    try:
        actie(pad, *argumenten)
    except OpslaanFout as fout:
        st.error(f"Niet gelukt: {fout}")
    else:
        st.session_state["gebruikers_melding"] = melding
        st.rerun()


accounts = service.gebruikers(pad)
st.dataframe(
    pd.DataFrame(
        [{"Gebruikersnaam": g.naam, "Rol": g.rol, "Leraar": toon_leraar(g.leraar_id)} for g in accounts]
    ),
    hide_index=True,
)

def toon_nieuwe_accounts(nieuwe: list[service.NieuwAccount]) -> None:
    """Toon de net aangemaakte accounts eenmalig, met een download."""
    st.success(f"{len(nieuwe)} accounts aangemaakt.")
    st.warning("Bewaar of download deze lijst nu: de wachtwoorden worden maar één keer getoond.")
    tabel = pd.DataFrame(
        [{"Leraar": a.leraar, "Gebruikersnaam": a.gebruikersnaam, "Wachtwoord": a.wachtwoord} for a in nieuwe]
    )
    st.dataframe(tabel, hide_index=True)
    st.download_button(
        "Download als CSV", tabel.to_csv(index=False), file_name="leraaraccounts.csv", mime="text/csv"
    )
    if st.button("Klaar, lijst verbergen"):
        st.session_state.pop("nieuwe_accounts", None)
        st.rerun()


st.subheader("Accounts voor leraren")
if "nieuwe_accounts" in st.session_state:
    toon_nieuwe_accounts(st.session_state["nieuwe_accounts"])
elif (zonder := service.leraren_zonder_account(pad)) == 0:
    st.caption("Elke leraar heeft al een account.")
else:
    st.write(
        f"{zonder} leraren hebben nog geen account. Met één klik krijgt elk van hen een account met "
        "de leraarcode als gebruikersnaam en een tijdelijk wachtwoord. Bestaande accounts blijven zoals ze zijn."
    )
    if st.button("Accounts maken voor alle leraren", type="primary"):
        try:
            st.session_state["nieuwe_accounts"] = service.maak_leraaraccounts(pad)
        except OpslaanFout as fout:
            st.error(f"Niet gelukt: {fout}")
        else:
            st.rerun()

st.subheader("Nieuw account")
with st.form("nieuw_account", clear_on_submit=True):
    naam = st.text_input("Gebruikersnaam")
    wachtwoord = st.text_input("Wachtwoord", type="password")
    rol = st.selectbox("Rol", ROLLEN, index=ROLLEN.index("leraar"))
    leraar_id = st.selectbox("Leraar", leraar_keuzes, format_func=toon_leraar)
    if st.form_submit_button("Account aanmaken"):
        voer_uit(service.maak_gebruiker, "Account aangemaakt.", naam, wachtwoord, rol, leraar_id)

st.subheader("Account aanpassen")
keuze = st.selectbox("Account", accounts, format_func=lambda g: g.naam)
rol = st.selectbox("Rol", ROLLEN, index=ROLLEN.index(keuze.rol), key=f"rol_{keuze.naam}")
koppeling = keuze.leraar_id if keuze.leraar_id in leraar_keuzes else None
leraar_id = st.selectbox(
    "Leraar",
    leraar_keuzes,
    index=leraar_keuzes.index(koppeling),
    format_func=toon_leraar,
    key=f"leraar_{keuze.naam}",
)
if st.button("Wijzigingen opslaan"):
    voer_uit(service.wijzig_gebruiker, "Account gewijzigd.", Gebruiker(keuze.naam, rol, leraar_id))

nieuw = st.text_input("Nieuw wachtwoord", type="password", key=f"wachtwoord_{keuze.naam}")
if st.button("Wachtwoord instellen"):
    voer_uit(service.zet_wachtwoord, "Wachtwoord ingesteld.", keuze.naam, nieuw)

zeker = st.checkbox("Ik weet zeker dat ik dit account wil verwijderen", key=f"zeker_{keuze.naam}")
if st.button("Account verwijderen", disabled=not zeker):
    voer_uit(service.verwijder_gebruiker, "Account verwijderd.", keuze.naam)
