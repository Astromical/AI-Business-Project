"""Tests voor de roosterweergave."""

from src.views import keuzes, rooster_stijl, rooster_tabel, vak_kleur


def test_tabel_per_klas_heeft_juiste_vorm(klein_probleem, klein_rooster):
    tabel = rooster_tabel(klein_probleem, klein_rooster, "klas", "1A")
    assert list(tabel.index) == [1, 2, 3]
    assert list(tabel.columns) == ["maandag", "dinsdag"]
    assert tabel.shape == (3, 2)


def test_tabel_per_klas_inhoud(klein_probleem, klein_rooster):
    tabel = rooster_tabel(klein_probleem, klein_rooster, "klas", "1A")
    assert tabel.loc[1, "maandag"] == "wiskunde\nJan\nLokaal 1"
    assert tabel.loc[3, "dinsdag"] == "biologie\nAn\nLab"
    assert tabel.loc[1, "dinsdag"] == ""


def test_tabel_per_leraar(klein_probleem, klein_rooster):
    tabel = rooster_tabel(klein_probleem, klein_rooster, "leraar", "JAN")
    assert tabel.loc[1, "dinsdag"] == "wiskunde\n1B\nLokaal 1"
    assert tabel.loc[3, "maandag"] == ""


def test_tabel_per_lokaal(klein_probleem, klein_rooster):
    tabel = rooster_tabel(klein_probleem, klein_rooster, "lokaal", "L1")
    assert tabel.loc[1, "maandag"] == "biologie\n1B\nAn"
    assert (tabel == "").sum().sum() == 3  # lab is op 3 van de 6 tijdslots bezet


def test_aantal_gevulde_cellen_komt_overeen_met_lesuren(klein_probleem, klein_rooster):
    totaal = sum(
        (rooster_tabel(klein_probleem, klein_rooster, "klas", klas) != "").sum().sum()
        for klas in klein_probleem.klassen
    )
    assert totaal == len(klein_probleem.lesuren)


def test_kleur_is_vast_per_vak():
    assert vak_kleur("wiskunde") == vak_kleur("wiskunde")
    assert vak_kleur("wiskunde") != vak_kleur("biologie")


def test_stijl_geeft_kleur_aan_gevulde_cellen(klein_probleem, klein_rooster):
    html = rooster_stijl(klein_probleem, klein_rooster, "klas", "1A").to_html()
    assert vak_kleur("wiskunde") in html
    assert "pre-line" in html


def test_keuzes(klein_probleem):
    assert keuzes(klein_probleem, "klas") == [("1A", "1A"), ("1B", "1B")]
    assert ("JAN", "Jan") in keuzes(klein_probleem, "leraar")
    assert ("L1", "Lab") in keuzes(klein_probleem, "lokaal")
