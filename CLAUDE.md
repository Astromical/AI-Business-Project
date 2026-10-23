# Schoolrooster-solver: werkafspraken

## Eén sessie, één stap
- Elke sessie voert precies één stap uit docs/PLAN.md uit (S1.1, S1.2, ...).
- Lees bij de start: dit bestand, je eigen stap in docs/PLAN.md en docs/STATUS.md.
- Controleer eerst dat de vorige stap klaar is (pytest slaagt, staat in STATUS.md). Zo niet: meld het en stop. Bij S1.1 vervalt deze controle.
- Begin nooit aan een volgende stap, ook niet als er tijd over is.
- Volg de stap letterlijk: doe wat onder "Doen" staat, niets uit "Niet doen".

## Afsluiten
1. Draai pytest en de controles uit "Klaar als".
2. Voeg een blok toe aan docs/STATUS.md: stap, datum, bestanden, testresultaat, open punten.
3. Zet de status van de stap in het sessieoverzicht van docs/PLAN.md op "Klaar". Verander verder niets aan PLAN.md.
4. Eén commit met als boodschap: "<stap>: <korte omschrijving>".
5. Meld kort wat klaar is en wat de volgende stap is. Stop dan.

## Als iets niet lukt
- Commit niets dat tests breekt.
- Schrijf het probleem onder "Geblokkeerd" in docs/STATUS.md en stop.
- Vraag het team om een keuze als de stap het datamodel of de scope zou veranderen.

## Code
- Python 3.11, type hints, korte docstrings, functies onder ongeveer 40 regels.
- solver.py en checker.py kennen geen SQLite en geen Streamlit.
- Alleen db.py, seed.py en loader.py spreken de database aan.
- checker.py gebruikt geen OR-Tools en geen code uit solver.py of constraints.py.
- Nooit gebruikersinvoer in SQL-strings plakken; gebruik parameters en vaste tabelnamen.
- Geen nieuwe pakketten zonder ze te melden en in requirements.txt te zetten.
- Meldingen voor de gebruiker in het Nederlands.

## Data
- Voorbeelddata staat alleen in src/seed.py en is als voorbeeld gelabeld.
- data/rooster.db hoort niet in git.
