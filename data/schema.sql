PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tijdslot (
    id   INTEGER PRIMARY KEY,
    dag  TEXT    NOT NULL CHECK (dag IN ('maandag','dinsdag','woensdag','donderdag','vrijdag')),
    uur  INTEGER NOT NULL CHECK (uur BETWEEN 1 AND 8),
    UNIQUE (dag, uur)
);

CREATE TABLE IF NOT EXISTS lokaal (
    id    TEXT  PRIMARY KEY,
    naam  TEXT  NOT NULL,
    type  TEXT  NOT NULL CHECK (type IN ('regulier','lab','gym'))
);

CREATE TABLE IF NOT EXISTS leraar (
    id                TEXT    PRIMARY KEY,
    naam              TEXT    NOT NULL,
    max_uren_per_dag  INTEGER NOT NULL CHECK (max_uren_per_dag BETWEEN 1 AND 8)
);

CREATE TABLE IF NOT EXISTS onbeschikbaar (
    leraar_id    TEXT    NOT NULL REFERENCES leraar(id) ON DELETE CASCADE,
    tijdslot_id  INTEGER NOT NULL REFERENCES tijdslot(id) ON DELETE CASCADE,
    PRIMARY KEY (leraar_id, tijdslot_id)
);

CREATE TABLE IF NOT EXISTS les (
    id               TEXT    PRIMARY KEY,
    vak              TEXT    NOT NULL,
    klas             TEXT    NOT NULL,
    leraar_id        TEXT    NOT NULL REFERENCES leraar(id),
    aantal_per_week  INTEGER NOT NULL CHECK (aantal_per_week > 0),
    lokaaltype       TEXT    NOT NULL CHECK (lokaaltype IN ('regulier','lab','gym'))
);

-- Extra gegevens van een lokaal: hoeveel leerlingen erin passen (H8). Geen rij: geen grens.
CREATE TABLE IF NOT EXISTS lokaal_capaciteit (
    lokaal_id   TEXT    PRIMARY KEY REFERENCES lokaal(id) ON DELETE CASCADE,
    capaciteit  INTEGER NOT NULL CHECK (capaciteit > 0)
);

-- Extra gegevens van een les: blokuur (H9) en aantal leerlingen (H8). Geen rij: geen blokuur, onbekend.
CREATE TABLE IF NOT EXISTS les_eigenschap (
    les_id             TEXT    PRIMARY KEY REFERENCES les(id) ON DELETE CASCADE,
    blokuur            INTEGER NOT NULL DEFAULT 0 CHECK (blokuur IN (0, 1)),
    aantal_leerlingen  INTEGER CHECK (aantal_leerlingen IS NULL OR aantal_leerlingen > 0)
);

-- Tijdelijke afwezigheid (bijvoorbeeld ziekte), alleen gebruikt bij herplannen.
CREATE TABLE IF NOT EXISTS afwezig (
    leraar_id    TEXT    NOT NULL REFERENCES leraar(id) ON DELETE CASCADE,
    tijdslot_id  INTEGER NOT NULL REFERENCES tijdslot(id) ON DELETE CASCADE,
    PRIMARY KEY (leraar_id, tijdslot_id)
);

CREATE TABLE IF NOT EXISTS ingepland (
    les_id       TEXT    NOT NULL REFERENCES les(id) ON DELETE CASCADE,
    volgnummer   INTEGER NOT NULL,
    tijdslot_id  INTEGER NOT NULL REFERENCES tijdslot(id),
    lokaal_id    TEXT    NOT NULL REFERENCES lokaal(id),
    PRIMARY KEY (les_id, volgnummer)
);

CREATE TABLE IF NOT EXISTS gebruiker (
    naam             TEXT  PRIMARY KEY,
    wachtwoord_hash  TEXT  NOT NULL,
    rol              TEXT  NOT NULL CHECK (rol IN ('roostermaker','leraar')),
    leraar_id        TEXT  UNIQUE REFERENCES leraar(id) ON DELETE SET NULL
);

-- Het gepubliceerde rooster: wat leraren zien. ingepland is de versie waaraan de
-- roostermaker werkt; publiceren kopieert ingepland hierheen.
CREATE TABLE IF NOT EXISTS gepubliceerd (
    les_id       TEXT    NOT NULL REFERENCES les(id) ON DELETE CASCADE,
    volgnummer   INTEGER NOT NULL,
    tijdslot_id  INTEGER NOT NULL REFERENCES tijdslot(id),
    lokaal_id    TEXT    NOT NULL REFERENCES lokaal(id),
    PRIMARY KEY (les_id, volgnummer)
);

-- Status van het rooster in ingepland: één rij, of geen als er niets opgeslagen is.
CREATE TABLE IF NOT EXISTS rooster_status (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    status  TEXT    NOT NULL CHECK (status IN ('concept','gepubliceerd'))
);

-- Instellingen die de roostermaker in de app wijzigt (bijvoorbeeld de zware vakken).
CREATE TABLE IF NOT EXISTS instelling (
    sleutel  TEXT  PRIMARY KEY,
    waarde   TEXT  NOT NULL
);

-- Beveiliging. Aparte tabellen, zodat bestaande databases ze vanzelf krijgen.
-- Zonder rij in sessie is geen enkele oude sessiecode van dat account nog geldig.
CREATE TABLE IF NOT EXISTS sessie (
    naam  TEXT  PRIMARY KEY REFERENCES gebruiker(naam) ON DELETE CASCADE,
    merk  TEXT  NOT NULL
);

-- Accounts die eerst een eigen wachtwoord moeten kiezen.
CREATE TABLE IF NOT EXISTS wachtwoord_wijzigen (
    naam  TEXT  PRIMARY KEY REFERENCES gebruiker(naam) ON DELETE CASCADE
);

-- Geen verwijzing naar gebruiker: onbestaande namen worden net zo geblokkeerd.
CREATE TABLE IF NOT EXISTS inlogpoging (
    naam             TEXT     PRIMARY KEY,
    aantal           INTEGER  NOT NULL,
    geblokkeerd_tot  REAL     NOT NULL
);

CREATE TABLE IF NOT EXISTS logboek (
    id     INTEGER  PRIMARY KEY,
    tijd   TEXT     NOT NULL DEFAULT (datetime('now', 'localtime')),
    door   TEXT     NOT NULL,
    actie  TEXT     NOT NULL,
    doel   TEXT     NOT NULL
);
