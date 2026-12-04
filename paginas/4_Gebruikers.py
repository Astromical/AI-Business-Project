"""Accounts beheren: aanmaken, rol en leraar wijzigen, wachtwoord zetten en verwijderen."""

import pandas as pd
import streamlit as st

from src import service
from src.db import OpslaanFout
from src.models import ROLLEN, Gebruiker
from src.ui import ROL_NAMEN, vereis_recht, vernieuw_sessie, zijbalk

st.set_page_config(page_title="Gebruikers", layout="wide")
ik = vereis_recht("accounts")
pad = zijbalk()

st.title("Gebruikers")
if "gebruikers_melding" in st.session_state:
    st.success(st.session_state.pop("gebruikers_melding"))
if "gebruikers_toast" in st.session_state:
    st.toast(st.session_state.pop("gebruikers_toast"), icon=":material/check:")

leraren = {leraar.id: leraar.naam for leraar in service.laad(pad)[0].leraren}
leraar_keuzes = [None, *leraren]


def toon_leraar(leraar_id: str | None) -> str:
    """De naam voor de keuzelijst; None betekent geen koppeling."""
    return "Geen leraar" if leraar_id is None else leraren.get(leraar_id, leraar_id)


def voer_uit(actie, melding: str, *argumenten, toast: bool = False) -> None:
    """Voer een wijziging uit en toon de uitkomst (als toast of als melding op de pagina)."""
    try:
        actie(pad, *argumenten)
    except OpslaanFout as fout:
        st.error(f"Niet gelukt: {fout}")
    else:
        st.session_state["gebruikers_toast" if toast else "gebruikers_melding"] = melding
        st.rerun()


def toon_nieuwe_wachtwoorden() -> None:
    """De zojuist gemaakte tijdelijke wachtwoorden, tot de roostermaker op Klaar klikt."""
    lijst = st.session_state.get("nieuwe_wachtwoorden")
    if not lijst:
        return
    tabel = pd.DataFrame(lijst, columns=["Gebruikersnaam", "Tijdelijk wachtwoord"])
    with st.container(border=True):
        st.warning(
            "Deze wachtwoorden zijn na Klaar of uitloggen niet meer op te vragen. "
            "Download of noteer ze en geef elke leraar alleen het eigen wachtwoord."
        )
        st.dataframe(tabel, hide_index=True)
        st.download_button(
            "Downloaden als CSV", tabel.to_csv(index=False), "tijdelijke_wachtwoorden.csv", "text/csv"
        )
        if st.button("Klaar, lijst verbergen"):
            del st.session_state["nieuwe_wachtwoorden"]
            st.rerun()


def onthoud_wachtwoorden(nieuw: list[tuple[str, str]], melding: str) -> None:
    """Zet nieuwe tijdelijke wachtwoorden in de lijst; een nieuwer wachtwoord vervangt het oude."""
    namen = {naam for naam, _ in nieuw}
    oud = [rij for rij in st.session_state.get("nieuwe_wachtwoorden", []) if rij[0] not in namen]
    st.session_state["nieuwe_wachtwoorden"] = [*oud, *nieuw]
    st.session_state["gebruikers_melding"] = melding
    st.rerun()


def maak_voor_alle_leraren() -> None:
    """Maak de ontbrekende leraaraccounts en toon hun wachtwoorden."""
    try:
        nieuw = service.maak_leraaraccounts(pad)
    except OpslaanFout as fout:
        st.error(f"Niet gelukt: {fout}")
        return
    onthoud_wachtwoorden(nieuw, "Accounts aangemaakt.")


def nieuw_tijdelijk(naam: str) -> None:
    """Geef een leraar een nieuw tijdelijk wachtwoord en toon het."""
    try:
        wachtwoord = service.geef_tijdelijk_wachtwoord(pad, naam)
    except OpslaanFout as fout:
        st.error(f"Niet gelukt: {fout}")
        return
    onthoud_wachtwoorden([(naam, wachtwoord)], f"{naam} heeft een nieuw tijdelijk wachtwoord.")


def stel_wachtwoord_in(account: Gebruiker, nieuw: str, bevestiging: str) -> None:
    """Zet een zelfgekozen wachtwoord; een leraar moet het daarna zelf vervangen."""

    def actie(pad_: str) -> None:
        service.zet_wachtwoord(
            pad_, account.naam, nieuw, account.rol == "leraar", ik.naam, bevestiging
        )
        if account.naam == ik.naam:
            vernieuw_sessie()  # zelf ingelogd blijven; andere sessies vervallen

    voer_uit(actie, "Wachtwoord ingesteld.")


toon_nieuwe_wachtwoorden()

accounts = service.gebruikers(pad)
st.dataframe(
    pd.DataFrame(
        [{"Gebruikersnaam": g.naam, "Rol": ROL_NAMEN.get(g.rol, g.rol), "Leraar": toon_leraar(g.leraar_id)} for g in accounts]
    ),
    hide_index=True,
)

st.subheader("Accounts voor leraren")
zonder = service.leraren_zonder_account(pad)
if zonder == 0:
    st.caption("Elke leraar heeft een account.")
else:
    st.write(
        f"{zonder} leraren hebben nog geen account. Met één klik krijgt elk van hen een account: "
        "de leraarcode als gebruikersnaam (bijvoorbeeld casw) en een eigen tijdelijk wachtwoord. "
        "Bij de eerste keer inloggen kiest de leraar zelf een nieuw wachtwoord."
    )
    if st.button("Accounts maken voor alle leraren", type="primary"):
        maak_voor_alle_leraren()

st.subheader("Nieuw account")
with st.form("nieuw_account", clear_on_submit=True):
    naam = st.text_input("Gebruikersnaam")
    wachtwoord = st.text_input(
        "Wachtwoord", type="password", help="Een leraar vervangt dit bij de eerste keer inloggen."
    )
    rol = st.selectbox("Rol", ROLLEN, index=ROLLEN.index("leraar"), format_func=ROL_NAMEN.get)
    leraar_id = st.selectbox("Leraar", leraar_keuzes, format_func=toon_leraar)
    # in een formulier verschijnt niets bij een andere keuze, dus dit veld staat er altijd
    eigen = st.text_input(
        "Je eigen wachtwoord (alleen nodig voor een nieuwe roostermaker)",
        type="password", key="bevestig_nieuw",
    )
    if st.form_submit_button("Account aanmaken"):
        voer_uit(
            service.maak_gebruiker, "Account aangemaakt.",
            naam, wachtwoord, rol, leraar_id, rol == "leraar", ik.naam, eigen,
        )

st.subheader("Account aanpassen")
keuze = st.selectbox("Kies een account", accounts, format_func=lambda g: f"{g.naam} ({ROL_NAMEN.get(g.rol, g.rol).lower()})", key="account_keuze")

with st.container(border=True):
    st.markdown("**Wachtwoord**")
    if keuze.rol == "leraar" and st.button("Nieuw tijdelijk wachtwoord", type="primary"):
        nieuw_tijdelijk(keuze.naam)
    nieuw = st.text_input("Of kies zelf een wachtwoord", type="password", key=f"wachtwoord_{keuze.naam}")
    huidig = ""
    if keuze.rol == "roostermaker":
        huidig = st.text_input(
            "Typ je eigen huidige wachtwoord om het wachtwoord van een roostermaker te wijzigen",
            type="password", key=f"bevestig_reset_{keuze.naam}",
        )
    if st.button("Wachtwoord instellen", key=f"instellen_{keuze.naam}"):
        stel_wachtwoord_in(keuze, nieuw, huidig)

with st.container(border=True):
    st.markdown("**Rol en leraar**")
    rol = st.selectbox("Rol", ROLLEN, index=ROLLEN.index(keuze.rol), format_func=ROL_NAMEN.get, key=f"rol_{keuze.naam}")
    koppeling = keuze.leraar_id if keuze.leraar_id in leraar_keuzes else None
    leraar_id = st.selectbox(
        "Leraar",
        leraar_keuzes,
        index=leraar_keuzes.index(koppeling),
        format_func=toon_leraar,
        key=f"leraar_{keuze.naam}",
    )
    rolbevestiging = ""
    if rol != keuze.rol and "roostermaker" in (rol, keuze.rol) and keuze.naam != ik.naam:
        rolbevestiging = st.text_input(
            "Typ je eigen wachtwoord om iemand roostermaker te maken of die rol af te nemen",
            type="password", key=f"bevestig_rol_{keuze.naam}",
        )
    if st.button("Wijzigingen opslaan"):
        voer_uit(
            service.wijzig_gebruiker, "Account gewijzigd.",
            Gebruiker(keuze.naam, rol, leraar_id), ik.naam, rolbevestiging, toast=True,
        )

with st.container(border=True):
    st.markdown("**Account verwijderen**")
    zeker = st.checkbox("Ik weet zeker dat ik dit account wil verwijderen", key=f"zeker_{keuze.naam}")
    bevestiging = ""
    if keuze.rol == "roostermaker":
        bevestiging = st.text_input(
            "Typ je eigen wachtwoord om een roostermaker te verwijderen",
            type="password", key=f"bevestig_{keuze.naam}",
        )
    if st.button("Account verwijderen", disabled=not zeker):
        voer_uit(service.verwijder_gebruiker, "Account verwijderd.", keuze.naam, ik.naam, bevestiging)

with st.expander("Logboek"):
    regels = service.logboek(pad)
    if regels:
        st.dataframe(pd.DataFrame(regels).rename(columns=str.capitalize), hide_index=True)
    else:
        st.caption("Nog niets: hier komen verwijderde accounts en wijzigingen aan roostermakers.")
