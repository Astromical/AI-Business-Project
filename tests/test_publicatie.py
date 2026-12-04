"""Tests voor de publicatiestatus: concept en gepubliceerd."""

import sqlite3

import pytest

from src.db import (
    OpslaanFout,
    bewaar_rooster,
    laad_gepubliceerd_rooster,
    laad_rooster,
    leeg_database,
    lees_roosterstatus,
    maak_schema,
    maak_tijdslots,
    maak_tijdslots_opnieuw,
    publiceer,
    verbind,
)
from src.models import Lesuur, Toewijzing


@pytest.fixture
def con(tmp_path):
    """Database met één les van twee uur en twee tijdslots, nog zonder rooster."""
    con = verbind(tmp_path / "rooster.db")
    maak_schema(con)
    maak_tijdslots(con, {"maandag": 2})
    with con:
        con.execute("INSERT INTO leraar VALUES ('A', 'Anna', 4)")
        con.execute("INSERT INTO lokaal VALUES ('R1', 'Lokaal 1', 'regulier')")
        con.execute("INSERT INTO les VALUES ('1A-WIS', 'wiskunde', '1A', 'A', 2, 'regulier')")
    yield con
    con.close()


def _rooster(eerste_slot: int) -> tuple[Toewijzing, ...]:
    """Beide lesuren van 1A-WIS, het eerste op eerste_slot."""
    andere = 3 - eerste_slot
    return tuple(
        Toewijzing(Lesuur("1A-WIS", nr, "wiskunde", "1A", "A", "regulier"), slot, "R1")
        for nr, slot in ((1, eerste_slot), (2, andere))
    )


def _vol_traject(con, rooster):
    bewaar_rooster(con, rooster)
    publiceer(con)


def test_zonder_rooster_is_er_geen_status(con):
    assert lees_roosterstatus(con) is None
    assert laad_gepubliceerd_rooster(con) == ()


def test_opgeslagen_rooster_is_een_concept_dat_leraren_niet_zien(con):
    bewaar_rooster(con, _rooster(1))
    assert lees_roosterstatus(con) == "concept"
    assert laad_rooster(con)  # de roostermaker ziet het wel
    assert laad_gepubliceerd_rooster(con) == ()


def test_publiceren_maakt_het_zichtbaar(con):
    bewaar_rooster(con, _rooster(1))
    publiceer(con)
    assert lees_roosterstatus(con) == "gepubliceerd"
    assert laad_gepubliceerd_rooster(con) == _rooster(1)


def test_publiceren_kan_alleen_met_een_concept(con):
    with pytest.raises(OpslaanFout):  # nog niets opgeslagen
        publiceer(con)
    _vol_traject(con, _rooster(1))
    with pytest.raises(OpslaanFout, match="nieuw rooster"):  # al gepubliceerd
        publiceer(con)


def test_nieuw_concept_laat_de_gepubliceerde_versie_staan(con):
    _vol_traject(con, _rooster(1))
    bewaar_rooster(con, _rooster(2))  # nieuwe versie bewerken
    assert lees_roosterstatus(con) == "concept"
    assert laad_rooster(con) == _rooster(2)
    assert laad_gepubliceerd_rooster(con) == _rooster(1)  # leraren zien nog de vorige
    publiceer(con)
    assert laad_gepubliceerd_rooster(con) == _rooster(2)


def test_wissen_en_tijdslots_opnieuw_halen_ook_het_gepubliceerde_weg(con):
    _vol_traject(con, _rooster(1))
    maak_tijdslots_opnieuw(con, {"maandag": 2})
    assert laad_gepubliceerd_rooster(con) == () and lees_roosterstatus(con) is None
    leeg_database(con)
    assert laad_gepubliceerd_rooster(con) == ()


def test_lokaal_verwijderen_haalt_het_ook_uit_het_gepubliceerde_rooster(con):
    from src.db import sla_tabel_op

    _vol_traject(con, _rooster(1))
    sla_tabel_op(con, "lokaal", [], [("R1",)])
    assert laad_gepubliceerd_rooster(con) == ()


def test_oude_database_houdt_het_bewaarde_rooster_zichtbaar(tmp_path):
    """Een database van vóór de publicatiestatus: het bewaarde rooster blijft zichtbaar."""
    pad = tmp_path / "oud.db"
    con = verbind(pad)
    maak_schema(con)
    maak_tijdslots(con, {"maandag": 2})
    with con:
        con.execute("INSERT INTO leraar VALUES ('A', 'Anna', 4)")
        con.execute("INSERT INTO lokaal VALUES ('R1', 'Lokaal 1', 'regulier')")
        con.execute("INSERT INTO les VALUES ('1A-WIS', 'wiskunde', '1A', 'A', 2, 'regulier')")
        con.executemany("INSERT INTO ingepland VALUES ('1A-WIS', ?, ?, 'R1')", [(1, 1), (2, 2)])
        con.execute("DROP TABLE rooster_status")  # zoals een database van vóór deze wijziging
        con.execute("DROP TABLE gepubliceerd")
    con.close()
    con = verbind(pad)
    maak_schema(con)
    assert lees_roosterstatus(con) == "gepubliceerd"
    assert laad_gepubliceerd_rooster(con) == _rooster(1)
    con.close()


def test_status_kan_alleen_geldige_waarden_hebben(con):
    with pytest.raises(sqlite3.IntegrityError):
        with con:
            con.execute("INSERT INTO rooster_status VALUES (1, 'goedgekeurd')")


def test_leraar_ziet_een_concept_niet_en_een_gepubliceerd_rooster_wel(tmp_path):
    pytest.importorskip("ortools")
    pytest.importorskip("streamlit")
    from pathlib import Path

    from conftest import log_in_op_pagina
    from streamlit.testing.v1 import AppTest

    from src import service

    pad = str(tmp_path / "rooster.db")
    service.vul_voorbeeld(pad, "voorbeeld")
    data, _ = service.laad(pad)
    les = data.lessen[0]
    rooster = (Toewijzing(Lesuur(les.id, 1, les.vak, les.klas, les.leraar_id, les.lokaaltype), data.tijdslots[0].id, data.lokalen[0].id),)
    service.bewaar(pad, rooster)
    pagina = str(Path(__file__).resolve().parent.parent / "paginas" / "3_Mijn_rooster.py")
    at = log_in_op_pagina(AppTest.from_file(pagina, default_timeout=60), pad, "leraar", les.leraar_id).run()
    assert not at.exception
    assert not at.get("html")  # concept: niet zichtbaar
    assert any("nog geen rooster gepubliceerd" in i.value for i in at.info)
    service.publiceer(pad)
    at.run()
    assert len(at.get("html")) == 1  # gepubliceerd: zichtbaar
    assert les.vak in at.get("html")[0].proto.body


def test_roostermaker_publiceert_op_de_pagina_rooster(tmp_path):
    pytest.importorskip("ortools")
    pytest.importorskip("streamlit")
    from pathlib import Path

    from conftest import log_in_op_pagina
    from streamlit.testing.v1 import AppTest

    from src import service
    from src.models import Instellingen
    from src.solver import solve

    pad = str(tmp_path / "rooster.db")
    service.vul_voorbeeld(pad, "voorbeeld")
    data, _ = service.laad(pad)
    service.bewaar(pad, solve(data, Instellingen(30, {"Z1": 0})).toewijzingen)
    pagina = str(Path(__file__).resolve().parent.parent / "paginas" / "2_Rooster.py")
    at = log_in_op_pagina(AppTest.from_file(pagina, default_timeout=90), pad).run()
    labels = [b.label for b in at.button]
    assert "Goedkeuren" not in labels and "Publiceren voor leraren" in labels
    at = next(b for b in at.button if b.label == "Publiceren voor leraren").click().run()
    assert not at.exception
    assert service.roosterstatus(pad) == "gepubliceerd"
    assert any("gepubliceerd" in t.value for t in at.toast)
    assert "Publiceren voor leraren" not in [b.label for b in at.button]  # geen grijze knop
