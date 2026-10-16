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

## Sprint 2

## Sprint 3

## Geblokkeerd

Niets.
