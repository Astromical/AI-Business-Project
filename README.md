# Schoolrooster-solver

Prototype dat een weekrooster voor een middelbare school berekent met OR-Tools (CP-SAT), SQLite en Streamlit. Het plan staat in [docs/PLAN.md](docs/PLAN.md), de voortgang in [docs/STATUS.md](docs/STATUS.md).

## Installatie

Vereist: Python 3.11 of hoger.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Tests draaien

```bash
pytest
```
