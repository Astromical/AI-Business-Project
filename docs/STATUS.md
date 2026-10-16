# Status

Per afgewerkte sessie: datum, wat er gebouwd is, testresultaat en open punten.

## Sprint 1

### S1.1 · Projectopzet (16 oktober 2026)

**Bestanden:**

- nieuw: `requirements.txt`, `.gitignore`, `CLAUDE.md`, `docs/STATUS.md`, `src/__init__.py`, `tests/test_smoke.py`, `data/.gitkeep`, `pages/.gitkeep`
- verplaatst: `plan.md` → `docs/PLAN.md` (met `git mv`)
- gewijzigd: `README.md` (installatie en tests)

**Testresultaat:**

- `pip install -r requirements.txt` werkt in een nieuwe `.venv` (Python 3.12.3; ortools 9.15.6755, pandas 3.0.6, streamlit 1.66.0)
- `pytest`: 1 geslaagd, 0 overgeslagen

**Open punten:**

- `data/` en `pages/` hebben een lege `.gitkeep`, zodat de mappen in git staan zolang ze nog leeg zijn.
- De "Open keuzes voor het team" onderaan `docs/PLAN.md` zijn nog niet afgevinkt; vooral de demo-schaal en de vrije woensdagnamiddag bepalen de voorbeelddata in S1.3.

### S1.2 · Domeinmodel en testopzet (16 oktober 2026)

**Bestanden:**

- nieuw: `src/models.py`, `tests/conftest.py`, `tests/test_models.py`, `pytest.ini`

**Testresultaat:**

- `pytest`: 10 geslaagd, 0 overgeslagen (ook via `python -m pytest`)
- `klein_probleem` en `onmogelijk_probleem` staan in `tests/conftest.py` en zijn zo bruikbaar vanuit elke testmodule

**Open punten:**

- `pytest.ini` (`pythonpath = .`) is toegevoegd zodat `import src...` ook werkt met gewoon `pytest`; dit bestand stond niet in de projectstructuur.
- `ProbleemData` heeft de opzoekingen `klassen`, `dagen`, `uren_per_dag` (aantal tijdslots per dag), `tijdslot_per_id`, `lokaal_per_id`, `leraar_per_id` en `les_per_id`, als `cached_property`.
- `Instellingen` heeft standaardwaarden: tijdslimiet 30 s en gewichten Z1=10, Z2=5, Z3=5, Z4=2 (uit de tabel in PLAN.md).
- De omzetting les → lesuren staat voorlopig als hulpfunctie `maak_lesuren` in `tests/conftest.py`; de echte omzetting hoort in `loader.py` (S1.4).
- `klein_probleem` heeft 1 regulier lokaal en 1 lab (5 regulier- en 3 lablesuren), zodat het ook met H5–H7 oplosbaar blijft. `onmogelijk_probleem` heeft als enige oorzaak dat klas 1A 7 lesuren heeft voor 6 tijdslots.

## Sprint 2

## Sprint 3

## Geblokkeerd

Niets.
