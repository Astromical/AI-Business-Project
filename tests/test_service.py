"""Tests voor de app-logica en de Streamlit-pagina's (met AppTest)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import service

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def pad(tmp_path):
    return str(tmp_path / "rooster.db")


def test_laad_nieuwe_database_is_leeg_met_fouten(pad):
    data, meldingen = service.laad(pad)
    assert len(data.lesuren) == 0
    assert service.heeft_fouten(meldingen)


def test_voorbeeld_laden_en_berekenen(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    data, meldingen = service.laad(pad)
    assert not service.heeft_fouten(meldingen)
    assert service.aantallen(data)["Lesuren"] == 144
    berekening = service.bereken(data)
    assert berekening.resultaat.status in ("optimaal", "geldig")
    assert berekening.schendingen == ()


def test_onmogelijk_voorbeeld_geeft_fout(pad):
    service.vul_voorbeeld(pad, "onmogelijk")
    _, meldingen = service.laad(pad)
    assert service.heeft_fouten(meldingen)


def test_leeg_maken(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    service.maak_leeg(pad)
    data, _ = service.laad(pad)
    assert len(data.lesuren) == 0


def _pagina(pad):
    at = AppTest.from_file(str(ROOT / "pages" / "2_Rooster.py"), default_timeout=90)
    at.session_state["pad"] = pad
    return at.run()


def test_pagina_zonder_database_toont_uitleg(tmp_path):
    at = _pagina(str(tmp_path / "niet_aanwezig.db"))
    assert not at.exception
    assert any("Laad de voorbeelddata" in i.value for i in at.info)


def test_pagina_knop_uit_bij_fout(pad):
    service.vul_voorbeeld(pad, "onmogelijk")
    at = _pagina(pad)
    assert not at.exception
    assert at.error
    knop = next(b for b in at.button if b.label == "Rooster berekenen")
    assert knop.disabled


def test_pagina_berekent_rooster(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    at = _pagina(pad)
    knop = next(b for b in at.button if b.label == "Rooster berekenen")
    assert not knop.disabled
    at = knop.click().run()
    assert not at.exception
    waarden = {m.label: m.value for m in at.metric}
    assert waarden["Schendingen"] == "0"
    assert waarden["Status"] in ("optimaal", "geldig")
    # de drie weergaven staan er, elk met een keuzelijst en een tabel
    assert len(at.tabs) == 3
    assert len(at.selectbox) == 3
    assert len(at.table) == 3


def test_startpagina_start():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception


def test_zijbalk_gewicht_verandert_resultaat(pad):
    service.vul_voorbeeld(pad, "voorbeeld")
    at = _pagina(pad)
    assert at.slider(key="gewicht_z1").value == 10
    at = next(b for b in at.button if b.label == "Rooster berekenen").click().run()
    met = {m.label: m.value for m in at.metric}
    assert met["Tussenuren klassen"] == "0"
    at.slider(key="gewicht_z1").set_value(0)
    at = next(b for b in at.run().button if b.label == "Rooster berekenen").click().run()
    zonder = {m.label: m.value for m in at.metric}
    assert int(zonder["Tussenuren klassen"]) > 0
    assert zonder["Strafscore"] == "0"
