"""Tests voor de zware vakken (Z4) die de roostermaker in de app instelt."""

import pytest

from src.db import bewaar_zware_vakken, lees_zware_vakken, maak_schema, verbind


@pytest.fixture
def con(tmp_path):
    con = verbind(tmp_path / "rooster.db")
    maak_schema(con)
    yield con
    con.close()


def test_nog_niet_ingesteld_geeft_none(con):
    assert lees_zware_vakken(con) is None  # dan geldt config.toml


def test_zware_vakken_worden_bewaard_zonder_dubbels_of_lege_namen(con):
    bewaar_zware_vakken(con, ["Wiskunde", " frans ", "wiskunde", ""])
    assert lees_zware_vakken(con) == ("Wiskunde", "frans")


def test_lege_lijst_zet_z4_voor_alle_vakken_uit(con):
    bewaar_zware_vakken(con, ["wiskunde"])
    bewaar_zware_vakken(con, [])
    assert lees_zware_vakken(con) == ()  # bewust leeg, niet terug naar config.toml


def test_gegevenspagina_bewaart_de_zware_vakken_voor_de_volgende_run(tmp_path):
    pytest.importorskip("ortools")
    pytest.importorskip("streamlit")
    from pathlib import Path

    from conftest import log_in_op_pagina
    from streamlit.testing.v1 import AppTest

    from src import service
    from src.models import Instellingen

    pad = str(tmp_path / "rooster.db")
    service.vul_voorbeeld(pad, "voorbeeld")
    pagina = str(Path(__file__).resolve().parent.parent / "paginas" / "1_Gegevens.py")
    at = log_in_op_pagina(AppTest.from_file(pagina, default_timeout=60), pad).run()
    assert not at.exception
    keuze = at.multiselect(key="zware_vakken")
    assert [v.lower() for v in keuze.value] == ["wiskunde"]  # standaard uit config.toml
    keuze.set_value(["frans"]).run()
    at = at.button(key="opslaan_zware_vakken").click().run()
    assert not at.exception
    assert service.zware_vakken(pad) == ("frans",)
    # de pagina Rooster en de solver krijgen ze via de instellingen mee
    assert service.met_zware_vakken(pad, Instellingen()).zware_vakken == ("frans",)
