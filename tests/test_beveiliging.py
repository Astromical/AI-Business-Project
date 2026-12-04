"""Tests voor TODO beveiliging: eerste wachtwoord, blokkering, sessies, verwijderen, pad."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import log_in_op_pagina, maak_roostermaker
from streamlit.testing.v1 import AppTest

from src import auth, service
from src.db import OpslaanFout, bewaar_rooster, publiceer, verbind
from src.models import Gebruiker, Lesuur, Toewijzing
from src.views import rooster_html

ROOT = Path(__file__).resolve().parent.parent
WACHTWOORD = "geheim-wachtwoord"
EIGEN = "mijn-eigen-keuze"


@pytest.fixture
def pad(tmp_path):
    return str(tmp_path / "rooster.db")


class Klok:
    """Een klok die de test zelf vooruit zet."""

    def __init__(self, monkeypatch):
        self.nu = 1_000_000.0
        monkeypatch.setattr("src.service.time.time", lambda: self.nu)


def _pagina(naam):
    return AppTest.from_file(str(ROOT / "paginas" / naam), default_timeout=60)


def _app(pad):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["pad"] = pad
    return at


def _klik(at, knop):
    return next(b for b in at.button if b.label == knop).click().run()


def _inloggen(at, naam, wachtwoord):
    at.text_input[0].set_value(naam)
    at.text_input[1].set_value(wachtwoord)
    return _klik(at, "Inloggen")


def _kies(at, wachtwoord, herhaal=None):
    at.text_input[0].set_value(wachtwoord)
    at.text_input[1].set_value(wachtwoord if herhaal is None else herhaal)
    return _klik(at, "Wachtwoord opslaan")


def _fout_inloggen(pad, naam, keer):
    for _ in range(keer):
        assert service.log_in(pad, naam, "fout wachtwoord") is None


# --- 1.1 eerst een eigen wachtwoord ---


@pytest.mark.parametrize("eerste", [auth.OUD_STANDAARDWACHTWOORD, "k7mq2xhp4n"])
def test_leraar_kan_pas_verder_na_een_eigen_wachtwoord(pad, eerste):
    tijdelijk = eerste != auth.OUD_STANDAARDWACHTWOORD  # het oude wachtwoord: bestaand account
    service.maak_gebruiker(pad, "an", eerste, "leraar", tijdelijk=tijdelijk)
    at = _inloggen(_app(pad).run(), "an", eerste)
    assert not at.exception
    assert at.title[0].value == "Kies een eigen wachtwoord"
    with pytest.raises(ValueError, match="Could not find a navigation page"):
        at.switch_page("paginas/3_Mijn_rooster.py")
    at = _kies(at, eerste)  # hetzelfde wachtwoord telt niet
    assert any("ander wachtwoord" in e.value for e in at.error)
    at = _kies(at, EIGEN, herhaal="iets-anders-1")
    assert any("niet gelijk" in e.value for e in at.error)
    assert service.moet_wachtwoord_wijzigen(pad, "an")
    at = _kies(at, EIGEN)
    assert not at.exception
    assert at.title[0].value == "Schoolrooster-solver"
    assert not service.moet_wachtwoord_wijzigen(pad, "an")
    assert service.log_in(pad, "an", eerste) is None
    assert service.log_in(pad, "an", EIGEN) is not None


def test_losse_pagina_is_dicht_voor_het_eigen_wachtwoord(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar", tijdelijk=True)
    at = _pagina("3_Mijn_rooster.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "an"
    at.run()
    assert any("Kies eerst een eigen wachtwoord" in w.value for w in at.warning)
    assert not at.title and not at.get("html")


def test_standaardwachtwoord_staat_niet_in_app_of_documentatie():
    bestanden = [ROOT / "app.py", ROOT / "README.md", ROOT / "RondleidingVoorGebruikers.md",
                 ROOT / "docs" / "TESTEN.md", ROOT / "src" / "ui.py", *(ROOT / "paginas").glob("*.py")]
    for bestand in bestanden:
        assert auth.OUD_STANDAARDWACHTWOORD not in bestand.read_text(encoding="utf-8"), bestand.name


# --- 1.2 blokkering ---


def test_blokkering_na_de_limiet_en_vrij_na_de_wachttijd(pad, monkeypatch):
    klok = Klok(monkeypatch)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    _fout_inloggen(pad, "an", auth.MAX_INLOGPOGINGEN)
    with pytest.raises(service.AccountGeblokkeerd, match="15 minuten"):
        service.log_in(pad, " AN ", WACHTWOORD)  # ook het juiste wachtwoord
    klok.nu += auth.BLOKKADE_S - 1
    with pytest.raises(service.AccountGeblokkeerd, match="1 minuut "):
        service.log_in(pad, "an", WACHTWOORD)
    klok.nu += 2
    assert service.log_in(pad, "an", WACHTWOORD) is not None
    _fout_inloggen(pad, "an", auth.MAX_INLOGPOGINGEN - 1)  # de telling begon opnieuw
    assert service.log_in(pad, "an", WACHTWOORD) is not None


def test_geslaagde_login_wist_de_telling(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    for _ in range(3):
        _fout_inloggen(pad, "an", auth.MAX_INLOGPOGINGEN - 1)
        assert service.log_in(pad, "an", WACHTWOORD) is not None


def test_onbestaande_naam_wordt_net_zo_geblokkeerd(pad):
    _fout_inloggen(pad, "niemand", auth.MAX_INLOGPOGINGEN)
    with pytest.raises(service.AccountGeblokkeerd):
        service.log_in(pad, "niemand", WACHTWOORD)


def test_gelijktijdige_pogingen_omzeilen_de_grens_niet(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")

    def poging(_):
        try:
            service.log_in(pad, "an", "fout wachtwoord")
        except service.AccountGeblokkeerd:
            return "geblokkeerd"
        return "geprobeerd"

    with ThreadPoolExecutor(8) as groep:
        uitkomsten = list(groep.map(poging, range(20)))
    assert uitkomsten.count("geprobeerd") == auth.MAX_INLOGPOGINGEN


def test_nieuw_wachtwoord_heft_de_blokkering_op(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    _fout_inloggen(pad, "an", auth.MAX_INLOGPOGINGEN)
    wachtwoord = service.geef_tijdelijk_wachtwoord(pad, "an")
    assert service.log_in(pad, "an", wachtwoord) is not None


def test_inlogscherm_meldt_de_blokkering(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    _fout_inloggen(pad, "an", auth.MAX_INLOGPOGINGEN)
    at = _inloggen(_app(pad).run(), "an", WACHTWOORD)
    assert not at.exception
    assert any("Te veel mislukte" in e.value for e in at.error)
    assert "gebruiker" not in at.session_state


# --- 1.3 sessies intrekken ---


def test_oude_code_geweigerd_na_uitloggen_en_na_wachtwoordwijziging(pad):
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    service.maak_gebruiker(pad, "bo", WACHTWOORD, "leraar")
    van_bo = service.maak_sessiecode(pad, "bo")
    code = service.maak_sessiecode(pad, "an")
    assert service.naam_uit_sessiecode(pad, code) == "an"
    service.trek_sessies_in(pad, "an")  # uitloggen
    assert service.naam_uit_sessiecode(pad, code) is None
    code = service.maak_sessiecode(pad, "an")
    service.zet_wachtwoord(pad, "an", EIGEN)
    assert service.naam_uit_sessiecode(pad, code) is None
    service.maak_sessiecode(pad, "an")  # een nieuwe sessie maakt de oude code niet weer geldig
    assert service.naam_uit_sessiecode(pad, code) is None
    assert service.naam_uit_sessiecode(pad, van_bo) == "bo"  # anderen blijven ingelogd


def test_open_tabblad_wordt_uitgelogd_na_wachtwoordwijziging(pad):
    maak_roostermaker(pad, "an", WACHTWOORD)
    at = _inloggen(_app(pad).run(), "an", WACHTWOORD)
    service.zet_wachtwoord(pad, "an", EIGEN, door="an", bevestiging=WACHTWOORD)  # ander toestel
    at.run()
    assert not at.exception
    assert at.title[0].value == "Inloggen"


def test_eigen_wachtwoord_op_gebruikers_houdt_deze_sessie_ingelogd(pad):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    at = _pagina("4_Gebruikers.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "baas"
    at.run()
    oud = at.session_state["sessie"]
    at.text_input(key="wachtwoord_baas").set_value(EIGEN)
    at.text_input(key="bevestig_reset_baas").set_value(WACHTWOORD)
    at = _klik(at, "Wachtwoord instellen")
    assert not at.exception and not at.warning
    assert at.session_state["sessie"] != oud
    assert service.naam_uit_sessiecode(pad, oud) is None


# --- 1.4 roostermakers verwijderen ---


def _twee_roostermakers(pad):
    for naam in ("baas", "tweede"):
        maak_roostermaker(pad, naam, WACHTWOORD)


def test_roostermaker_verwijderen_vraagt_het_eigen_wachtwoord_en_wordt_gelogd(pad):
    _twee_roostermakers(pad)
    for fout in ("", "fout wachtwoord"):
        with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
            service.verwijder_gebruiker(pad, "tweede", "baas", fout)
    assert len(service.gebruikers(pad)) == 2 and service.logboek(pad) == []
    service.verwijder_gebruiker(pad, "tweede", "baas", WACHTWOORD)
    assert [g.naam for g in service.gebruikers(pad)] == ["baas"]
    regel = service.logboek(pad)[0]
    assert (regel["door"], regel["actie"], regel["doel"]) == (
        "baas", "account verwijderd (roostermaker)", "tweede")


def test_bevestigen_telt_mee_voor_de_blokkering(pad):
    _twee_roostermakers(pad)
    for _ in range(auth.MAX_INLOGPOGINGEN):
        with pytest.raises(OpslaanFout):
            service.verwijder_gebruiker(pad, "tweede", "baas", "fout wachtwoord")
    with pytest.raises(OpslaanFout, match="Te veel mislukte"):
        service.verwijder_gebruiker(pad, "tweede", "baas", WACHTWOORD)


def test_alleen_een_roostermaker_verwijdert_en_mislukken_wordt_niet_gelogd(pad):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    with pytest.raises(OpslaanFout, match="Alleen een roostermaker"):
        service.verwijder_gebruiker(pad, "baas", "an", WACHTWOORD)
    with pytest.raises(OpslaanFout, match="minstens één roostermaker"):
        service.verwijder_gebruiker(pad, "baas", "baas", WACHTWOORD)
    with pytest.raises(OpslaanFout, match="bestaat niet"):
        service.verwijder_gebruiker(pad, "niemand", "baas")
    assert service.logboek(pad) == []
    service.verwijder_gebruiker(pad, "an", "baas")  # een leraar: geen wachtwoord nodig
    assert [r["doel"] for r in service.logboek(pad)] == ["an"]


def test_pagina_verwijdert_een_roostermaker_alleen_met_wachtwoord(pad):
    _twee_roostermakers(pad)
    at = _pagina("4_Gebruikers.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "baas"
    at.run()
    at.selectbox(key="account_keuze").set_value(Gebruiker("tweede", "roostermaker")).run()
    at.checkbox(key="zeker_tweede").check().run()
    at = _klik(at, "Account verwijderen")
    assert any("wachtwoord klopt niet" in e.value for e in at.error)
    assert service.zoek_gebruiker(pad, "tweede") is not None
    at.text_input(key="bevestig_tweede").set_value(WACHTWOORD)
    at = _klik(at, "Account verwijderen")
    assert not at.exception
    assert service.zoek_gebruiker(pad, "tweede") is None


def _niets_veranderd(pad):
    assert service.zoek_gebruiker(pad, "tweede").rol == "roostermaker"
    assert service.log_in(pad, "tweede", WACHTWOORD) is not None
    assert service.logboek(pad) == []


@pytest.mark.parametrize("fout", ["", "fout wachtwoord"])
def test_roostermaker_degraderen_of_resetten_vraagt_het_eigen_wachtwoord(pad, fout):
    _twee_roostermakers(pad)
    with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
        service.wijzig_gebruiker(pad, Gebruiker("tweede", "leraar"), "baas", fout)
    with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
        service.zet_wachtwoord(pad, "tweede", EIGEN, door="baas", bevestiging=fout)
    _niets_veranderd(pad)


def test_roostermaker_aanpassen_zonder_uitvoerder_of_door_een_leraar_wordt_geweigerd(pad):
    _twee_roostermakers(pad)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    for door in ("", "an"):
        with pytest.raises(OpslaanFout, match="Alleen een roostermaker"):
            service.wijzig_gebruiker(pad, Gebruiker("tweede", "leraar"), door, WACHTWOORD)
        with pytest.raises(OpslaanFout, match="Alleen een roostermaker"):
            service.zet_wachtwoord(pad, "tweede", EIGEN, door=door, bevestiging=WACHTWOORD)
    _niets_veranderd(pad)


def test_eigen_wachtwoord_van_een_roostermaker_vraagt_het_huidige(pad):
    _twee_roostermakers(pad)
    with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
        service.zet_wachtwoord(pad, "baas", EIGEN, door="baas", bevestiging=EIGEN)
    assert service.log_in(pad, "baas", WACHTWOORD) is not None


def test_degraderen_en_resetten_met_wachtwoord_worden_gelogd(pad):
    _twee_roostermakers(pad)
    service.zet_wachtwoord(pad, "tweede", EIGEN, door="baas", bevestiging=WACHTWOORD)
    service.wijzig_gebruiker(pad, Gebruiker("tweede", "leraar"), "baas", WACHTWOORD)
    assert [(r["door"], r["actie"], r["doel"]) for r in service.logboek(pad)] == [
        ("baas", "rol gewijzigd (roostermaker naar leraar)", "tweede"),
        ("baas", "wachtwoord gewijzigd (roostermaker)", "tweede"),
    ]


def test_pagina_degradeert_en_reset_een_roostermaker_alleen_met_wachtwoord(pad):
    _twee_roostermakers(pad)
    at = _pagina("4_Gebruikers.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "baas"
    at.run()
    at.selectbox(key="account_keuze").set_value(Gebruiker("tweede", "roostermaker")).run()
    at.text_input(key="wachtwoord_tweede").set_value(EIGEN)
    at = _klik(at, "Wachtwoord instellen")
    assert any("wachtwoord klopt niet" in e.value for e in at.error)
    at.selectbox(key="rol_tweede").set_value("leraar").run()
    at = _klik(at, "Wijzigingen opslaan")
    assert any("wachtwoord klopt niet" in e.value for e in at.error)
    _niets_veranderd(pad)
    at.text_input(key="bevestig_rol_tweede").set_value(WACHTWOORD)
    at = _klik(at, "Wijzigingen opslaan")
    assert not at.exception
    assert service.zoek_gebruiker(pad, "tweede").rol == "leraar"


@pytest.mark.parametrize("fout", ["", "fout wachtwoord"])
def test_roostermaker_aanmaken_of_promoveren_vraagt_het_eigen_wachtwoord(pad, fout):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
        service.maak_gebruiker(pad, "nieuw", EIGEN, "roostermaker", door="baas", bevestiging=fout)
    with pytest.raises(OpslaanFout, match="wachtwoord klopt niet"):
        service.wijzig_gebruiker(pad, Gebruiker("an", "roostermaker"), "baas", fout)
    assert service.gebruikers(pad) == [Gebruiker("an", "leraar"), Gebruiker("baas", "roostermaker")]
    assert service.logboek(pad) == []


def test_leraar_of_niemand_kan_geen_roostermaker_maken(pad):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    for door in ("", "an"):
        with pytest.raises(OpslaanFout, match="Alleen een roostermaker"):
            service.maak_gebruiker(
                pad, "nieuw", EIGEN, "roostermaker", door=door, bevestiging=WACHTWOORD
            )
        with pytest.raises(OpslaanFout, match="Alleen een roostermaker"):
            service.wijzig_gebruiker(pad, Gebruiker("an", "roostermaker"), door, WACHTWOORD)
    assert len(service.gebruikers(pad)) == 2


def test_aanmaken_en_promoveren_met_wachtwoord_worden_gelogd(pad):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")  # een leraar: niets te bevestigen
    service.maak_gebruiker(pad, "nieuw", EIGEN, "roostermaker", door="baas", bevestiging=WACHTWOORD)
    service.wijzig_gebruiker(pad, Gebruiker("an", "roostermaker"), "baas", WACHTWOORD)
    assert [(r["actie"], r["doel"]) for r in service.logboek(pad)] == [
        ("rol gewijzigd (leraar naar roostermaker)", "an"),
        ("account aangemaakt (roostermaker)", "nieuw"),
    ]


def test_pagina_maakt_en_promoveert_een_roostermaker_alleen_met_wachtwoord(pad):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar")
    at = _pagina("4_Gebruikers.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "baas"
    at.run()

    def aanmaken(at, eigen):
        velden = {v.label: v for v in at.text_input}
        velden["Gebruikersnaam"].set_value("nieuw")
        velden["Wachtwoord"].set_value(EIGEN)
        next(s for s in at.selectbox if s.label == "Rol").set_value("roostermaker")
        at.text_input(key="bevestig_nieuw").set_value(eigen)
        return _klik(at, "Account aanmaken")

    at = aanmaken(at, "")
    assert any("wachtwoord klopt niet" in e.value for e in at.error)
    assert service.zoek_gebruiker(pad, "nieuw") is None
    at = aanmaken(at, WACHTWOORD)
    assert not at.exception
    assert service.zoek_gebruiker(pad, "nieuw").rol == "roostermaker"
    at.selectbox(key="account_keuze").set_value(Gebruiker("an", "leraar")).run()
    at.selectbox(key="rol_an").set_value("roostermaker").run()
    at = _klik(at, "Wijzigingen opslaan")
    assert any("wachtwoord klopt niet" in e.value for e in at.error)
    at.text_input(key="bevestig_rol_an").set_value(WACHTWOORD)
    at = _klik(at, "Wijzigingen opslaan")
    assert not at.exception
    assert service.zoek_gebruiker(pad, "an").rol == "roostermaker"


# --- 1.5 kleine punten ---


def test_databasepad_alleen_in_de_datamap(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert service.controleer_databasepad(" data/rooster.db ") == "data/rooster.db"
    assert service.controleer_databasepad("data/school/a.db") == "data/school/a.db"
    buiten = ["rooster.db", "data/../elders/rooster.db", str(tmp_path.parent / "x.db"),
              "data", "data/rooster.txt", "datax/rooster.db", "", "data/\0.db"]
    for pad_ in buiten:
        with pytest.raises(OpslaanFout, match="map data"):
            service.controleer_databasepad(pad_)


def test_invoerveld_weigert_een_pad_buiten_de_datamap(pad, tmp_path):
    maak_roostermaker(pad, "baas", WACHTWOORD)
    at = log_in_op_pagina(_pagina("2_Rooster.py"), pad, "roostermaker").run()
    doel = tmp_path / "nieuw" / "rooster.db"
    at.text_input(key="pad_invoer").set_value(str(doel)).run()
    assert not at.exception
    assert any("map data" in e.value for e in at.error)
    assert at.session_state["pad"] == pad
    assert not doel.parent.exists()  # geen map en geen .sessiesleutel aangemaakt


def test_wachtwoord_van_onbestaand_account_geeft_een_fout(pad):
    with pytest.raises(OpslaanFout, match="bestaat niet"):
        service.zet_wachtwoord(pad, "niemand", WACHTWOORD)


# --- tests uit de tabel ---


def _bewaar_lessen(pad, lessen):
    """Bewaar en publiceer van elke les één lesuur, elk in een eigen tijdslot."""
    data, _ = service.laad(pad)
    rooster = tuple(
        Toewijzing(Lesuur(les.id, 1, les.vak, les.klas, les.leraar_id, les.lokaaltype), slot.id, lokaal.id)
        for les, slot, lokaal in zip(lessen, data.tijdslots, data.lokalen)
    )
    con = verbind(pad)
    bewaar_rooster(con, rooster)
    publiceer(con)  # leraren zien alleen een gepubliceerd rooster
    con.close()
    return rooster


def test_leraar_krijgt_precies_het_eigen_rooster_en_niet_dat_van_een_ander(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    data, _ = service.laad(pad)
    eerste = data.lessen[0]
    ander = next(l for l in data.lessen if l.leraar_id != eerste.leraar_id and l.klas != eerste.klas)
    rooster = _bewaar_lessen(pad, (eerste, ander))
    data, _ = service.laad(pad)
    uitvoer = {}
    for naam, les in (("an", eerste), ("bo", ander)):
        service.maak_gebruiker(pad, naam, WACHTWOORD, "leraar", les.leraar_id)
        at = _pagina("3_Mijn_rooster.py")
        at.session_state["pad"] = pad
        at.session_state["gebruiker"] = naam
        at.query_params["leraar_id"] = ander.leraar_id  # meegestuurde invoer verandert niets
        at.run()
        assert not at.exception and not at.selectbox
        uitvoer[naam] = at.get("html")[0].proto.body
        assert uitvoer[naam] == rooster_html(data, rooster, "leraar", les.leraar_id).strip()
    assert uitvoer["an"] != uitvoer["bo"]
    assert ander.klas not in uitvoer["an"] and eerste.klas not in uitvoer["bo"]


def test_namen_in_een_bewaard_rooster_worden_ge_escaped(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    aanval = "<img src=x onerror=alert(1)>"
    les = service.laad(pad)[0].lessen[0]
    _bewaar_lessen(pad, (les,))
    con = verbind(pad)
    with con:
        con.execute("UPDATE les SET vak = ?, klas = ? WHERE id = ?", (aanval, aanval, les.id))
        con.execute("UPDATE lokaal SET naam = ?", (aanval,))
        con.execute("UPDATE leraar SET naam = ?", (aanval,))
    con.close()
    service.maak_gebruiker(pad, "an", WACHTWOORD, "leraar", les.leraar_id)
    at = _pagina("3_Mijn_rooster.py")
    at.session_state["pad"] = pad
    at.session_state["gebruiker"] = "an"
    at.run()
    assert not at.exception
    pagina = at.get("html")[0].proto.body
    data, _ = service.laad(pad)
    rooster = service.bewaard_rooster(pad, data).resultaat.toewijzingen
    per_klas = rooster_html(data, rooster, "klas", aanval)  # toont ook leraar en lokaal
    for html in (pagina, per_klas):
        assert "<img" not in html and "&lt;img" in html


@pytest.mark.parametrize("naam", ["' OR '1'='1", "an' --", "an'; DROP TABLE gebruiker; --"])
def test_sql_injectie_in_het_inlogformulier_wordt_geweigerd(pad, naam):
    maak_roostermaker(pad, "an", WACHTWOORD)
    at = _inloggen(_app(pad).run(), naam, "' OR '1'='1")
    assert not at.exception
    assert any("klopt niet" in e.value for e in at.error)
    assert "gebruiker" not in at.session_state
    con = sqlite3.connect(pad)
    assert con.execute("SELECT COUNT(*) FROM gebruiker").fetchone()[0] == 1
    con.close()
