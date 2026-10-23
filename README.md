# Schoolrooster-solver

Prototype dat een weekrooster voor een middelbare school berekent met OR-Tools (CP-SAT), SQLite en Streamlit. Het plan staat in [docs/PLAN.md](docs/PLAN.md), de voortgang in [docs/STATUS.md](docs/STATUS.md) en een stappenplan voor de presentatie in [docs/DEMO.md](docs/DEMO.md).

De meegeleverde gegevens zijn **verzonnen voorbeelddata**, geen echte schooldata.

## Installatie

Vereist: Python 3.11 of hoger.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Opstarten

```bash
streamlit run app.py
```

De app opent in de browser. Kies in de zijbalk **Voorbeelddata laden** (of vul zelf gegevens in op de pagina Gegevens) en ga naar de pagina **Rooster**. De database staat standaard in `data/rooster.db`; die wordt aangemaakt en zit niet in git.

Zonder browser kan het ook in de terminal:

```bash
python -m src.cli seed                      # voorbeelddata in data/rooster.db (--variant onmogelijk of --variant groot)
python -m src.cli solve                     # rooster berekenen en per klas afdrukken
python -m src.cli check                     # berekenen en onafhankelijk controleren op H1-H7
```

## De twee pagina's

- **Gegevens**: dagen en uren per dag instellen, en leraren, lokalen, onbeschikbaarheid en lessen invullen of aanpassen. Bij het opslaan wordt alleen gewijzigd wat de gebruiker echt aanpast; foute invoer geeft een melding en laat de database ongewijzigd. Tijdslots opnieuw aanmaken wist de onbeschikbaarheid en het bewaarde rooster (de app waarschuwt eerst).
- **Rooster**: toont de aantallen en de meldingen van de validatie, berekent het rooster en toont status, oplostijd, schendingen, strafscore en tussenuren. Het rooster is te bekijken per klas, per leraar en per lokaal, op te slaan in de database en te downloaden als CSV. Is er geen rooster mogelijk, dan staat er een uitleg bij. De tijd om te verbeteren en het gewicht van de zachte regel stel je in de zijbalk in (standaardwaarden in `config.toml`).

## Regels

**Harde regels** worden nooit geschonden. Een onafhankelijke controle (`src/checker.py`, zonder OR-Tools) kijkt het rooster na.

| Nr | Regel |
| --- | --- |
| H1 | Elk lesuur staat precies één keer ingepland |
| H2 | Een lokaal heeft per tijdslot hoogstens één les |
| H3 | Een leraar geeft per tijdslot hoogstens één les |
| H4 | Een klas heeft per tijdslot hoogstens één les |
| H5 | Een les gebruikt alleen een lokaal van het gevraagde type (regulier, lab of gym) |
| H6 | Een leraar staat niet ingepland op een onbeschikbaar tijdslot |
| H7 | Een leraar geeft per dag niet meer dan zijn maximum |

**Zachte regel** (de solver minimaliseert de strafpunten):

| Nr | Regel | Standaardgewicht |
| --- | --- | --- |
| Z1 | Geen tussenuren voor klassen | 10 |

Gewicht 0 schakelt Z1 uit. Z2 tot en met Z4 uit het plan zijn niet gebouwd.

## Resultaat op de voorbeelddata

6 klassen, 10 leraren, 7 lokalen, 30 tijdslots en 144 lesuren, gemeten op een gewone laptop:

- oplostijd: ongeveer 7,5 seconden voor beide fases samen, status `optimaal` (het optimum is al gevonden voor de 30 seconden verbetertijd om zijn)
- strafscore: 0 (geen enkel tussenuur voor een klas); zonder Z1 telt een willekeurig geldig rooster ongeveer 20 tussenuren
- schendingen volgens de checker: 0

## Hoe de solver rekent: twee fases

1. **Fase 1 (zoeken)** zoekt alleen een rooster dat alle harde regels H1–H7 haalt, zonder naar tussenuren te kijken. Dat duurt zo lang als nodig, tot hoogstens `max_tijd_zoeken_s` (standaard 300 seconden, in `config.toml`).
2. **Fase 2 (verbeteren)** begint pas als er een geldig rooster is, vertrekt van dat rooster en vermindert de tussenuren (Z1). De tijdslimiet uit de zijbalk (`tijdslimiet_s`, standaard 30 seconden) geldt alleen voor deze fase.

Zo is er altijd een werkbaar rooster zodra fase 1 er één vindt; fase 2 kan het alleen beter maken. Krijgt fase 2 niets beters, dan blijft het rooster uit fase 1 staan (status `geldig`). Alleen als fase 1 binnen de zoekgrens niets vindt, is er geen rooster. De app toont hoe lang zoeken en verbeteren elk duurden. De totale rekentijd is dus zoeken plus verbeteren en kan langer zijn dan de tijdslimiet.

## Grote variant

`--variant groot` (in de app: **Groot voorbeeld laden (traag)**) maakt een veel krappere school: 16 klassen, 28 leraren, 16 lokalen, 40 tijdslots en 512 lesuren, met 84% bezetting van de gewone lokalen. Gemeten: zoeken naar een geldig rooster duurt ongeveer 15 seconden; daarna verbetert de solver 30 seconden, dus in totaal ongeveer 45 seconden. Het resultaat is een werkbaar rooster met status `geldig` en nog tussenuren (bijvoorbeeld strafscore 880, het verschilt per run). Met meer verbetertijd in de zijbalk worden dat er minder; in een eerdere meting met 90 seconden was het rooster na ongeveer 54 seconden optimaal (0 tussenuren). Handig om te laten zien wat de verbetertijd doet.

## Tests

```bash
pytest
```

De volledige testsuite duurt ongeveer anderhalve minuut, omdat een deel van de tests de solver op de voorbeelddata draait.

## Bekende beperkingen

- Een lesuur is altijd één uur; er zijn geen lessen van twee uur.
- Geen keuzevakken over meerdere klassen, geen lokaalcapaciteit en klasgrootte, geen herplannen na ziekte.
- Geen inloggen en geen serverdatabase: het is één SQLite-bestand voor één gebruiker.
- Alleen de zachte regel Z1 (tussenuren van klassen) is gebouwd.
- De uitleg bij een onoplosbaar rooster kan versoepeling van H5, H6 en H7 per leraar of lokaaltype aanwijzen; een oorzaak in H1 tot en met H4 (te veel lessen tegelijk) krijgt alleen een algemene tekst. Bij grote datasets kan die analyse enkele tientallen seconden duren.
- De gegevens in `src/seed.py` zijn verzonnen voorbeelddata.
