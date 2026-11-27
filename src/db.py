"""SQLite-verbinding, schema en tijdslots."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Literal

from src.models import DAGEN, Gebruiker, Lesuur, Toewijzing

SCHEMA_PAD = Path(__file__).resolve().parent.parent / "data" / "schema.sql"

# Vaste tabelnamen, in een volgorde die foreign keys respecteert bij wissen.
TABELLEN_WISVOLGORDE: tuple[str, ...] = (
    "rooster_status",
    "gepubliceerd",
    "ingepland",
    "afwezig",
    "les_eigenschap",
    "lokaal_capaciteit",
    "onbeschikbaar",
    "les",
    "leraar",
    "lokaal",
    "tijdslot",
)


def verbind(pad: str | Path) -> sqlite3.Connection:
    """Open een verbinding met foreign keys aan."""
    con = sqlite3.connect(pad)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _heeft_tabel(con: sqlite3.Connection, naam: str) -> bool:
    """Bestaat deze tabel al in de database?"""
    sql = "SELECT EXISTS (SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?)"
    return con.execute(sql, (naam,)).fetchone()[0] == 1


def maak_schema(con: sqlite3.Connection) -> None:
    """Maak de tabellen uit data/schema.sql (bestaande tabellen blijven staan)."""
    oude_database = _heeft_tabel(con, "ingepland") and not _heeft_tabel(con, "rooster_status")
    con.executescript(SCHEMA_PAD.read_text(encoding="utf-8"))
    with con:  # de rol beheerder bestaat niet meer: oude accounts worden roostermaker
        con.execute("UPDATE gebruiker SET rol = 'roostermaker' WHERE rol = 'beheerder'")
    if oude_database and laad_rooster(con):
        publiceer(con)  # vóór de publicatiestatus zagen leraren elk bewaard rooster: dat blijft zo


def _tijdslot_rijen(uren_per_dag: dict[str, int]) -> list[tuple[str, int]]:
    """De (dag, uur)-paren voor maak_tijdslots; weigert onbekende dagen."""
    onbekend = set(uren_per_dag) - set(DAGEN)
    if onbekend:
        raise ValueError(f"Onbekende dag(en): {', '.join(sorted(onbekend))}")
    return [(dag, uur) for dag in DAGEN for uur in range(1, uren_per_dag.get(dag, 0) + 1)]


def maak_tijdslots(con: sqlite3.Connection, uren_per_dag: dict[str, int]) -> None:
    """Maak tijdslots per dag, bijvoorbeeld {"maandag": 6, "woensdag": 4}."""
    rijen = _tijdslot_rijen(uren_per_dag)
    with con:
        con.executemany("INSERT INTO tijdslot (dag, uur) VALUES (?, ?)", rijen)


def maak_tijdslots_opnieuw(con: sqlite3.Connection, uren_per_dag: dict[str, int]) -> None:
    """Vervang alle tijdslots; dit wist ook de onbeschikbaarheid en het bewaarde rooster."""
    rijen = _tijdslot_rijen(uren_per_dag)
    with con:  # één transactie
        for tabel in ("rooster_status", "gepubliceerd", "ingepland"):  # geen cascade op tijdslot
            con.execute(f"DELETE FROM {tabel}")  # vaste namen, geen invoer
        con.execute("DELETE FROM tijdslot")  # onbeschikbaar verdwijnt via ON DELETE CASCADE
        con.executemany("INSERT INTO tijdslot (dag, uur) VALUES (?, ?)", rijen)


def leeg_database(con: sqlite3.Connection) -> None:
    """Verwijder alle rijen uit alle tabellen; het schema blijft bestaan."""
    with con:
        for tabel in TABELLEN_WISVOLGORDE:
            con.execute(f"DELETE FROM {tabel}")  # vaste namen, geen invoer


RoosterStatus = Literal["concept", "gepubliceerd"]


def bewaar_rooster(con: sqlite3.Connection, toewijzingen: tuple[Toewijzing, ...]) -> None:
    """Vervang het bewaarde rooster (tabel ingepland) door deze toewijzingen, als concept.

    Het gepubliceerde rooster, dat leraren zien, blijft ongewijzigd.
    """
    rijen = [
        (t.lesuur.les_id, t.lesuur.volgnummer, t.tijdslot_id, t.lokaal_id)
        for t in toewijzingen
    ]
    with con:  # één transactie: bij een fout blijft het oude rooster staan
        con.execute("DELETE FROM ingepland")
        con.executemany("INSERT INTO ingepland VALUES (?, ?, ?, ?)", rijen)
        _zet_status(con, "concept")


def _laad(con: sqlite3.Connection, tabel: Literal["ingepland", "gepubliceerd"]) -> tuple[Toewijzing, ...]:
    """Lees een rooster uit een van de twee vaste roostertabellen."""
    rijen = con.execute(
        f"""SELECT i.les_id, i.volgnummer, l.vak, l.klas, l.leraar_id, l.lokaaltype,
                  i.tijdslot_id, i.lokaal_id
           FROM {tabel} i JOIN les l ON l.id = i.les_id
           ORDER BY i.les_id, i.volgnummer"""  # vaste tabelnaam, geen invoer
    )
    return tuple(Toewijzing(Lesuur(*rij[:6]), rij[6], rij[7]) for rij in rijen)


def laad_rooster(con: sqlite3.Connection) -> tuple[Toewijzing, ...]:
    """Lees het bewaarde rooster van de roostermaker; leeg als er geen is."""
    return _laad(con, "ingepland")


def laad_gepubliceerd_rooster(con: sqlite3.Connection) -> tuple[Toewijzing, ...]:
    """Lees het gepubliceerde rooster, dat leraren zien; leeg als er geen is."""
    return _laad(con, "gepubliceerd")


def _zet_status(con: sqlite3.Connection, status: RoosterStatus) -> None:
    """Zet de status van het bewaarde rooster (binnen een lopende transactie)."""
    con.execute(
        "INSERT INTO rooster_status (id, status) VALUES (1, ?) "
        "ON CONFLICT (id) DO UPDATE SET status = excluded.status",
        (status,),
    )


def lees_roosterstatus(con: sqlite3.Connection) -> RoosterStatus | None:
    """De status van het bewaarde rooster, of None als er geen rooster bewaard is."""
    if not con.execute("SELECT EXISTS (SELECT 1 FROM ingepland)").fetchone()[0]:
        return None
    rij = con.execute("SELECT status FROM rooster_status WHERE id = 1").fetchone()
    return "gepubliceerd" if rij and rij[0] == "gepubliceerd" else "concept"


def publiceer(con: sqlite3.Connection) -> None:
    """Maak het concept zichtbaar voor leraren; het vorige gepubliceerde rooster verdwijnt."""
    if lees_roosterstatus(con) != "concept":
        raise OpslaanFout("Sla eerst een nieuw rooster op; alleen een concept kan gepubliceerd worden.")
    with con:  # één transactie: leraren zien nooit een half rooster
        con.execute("DELETE FROM gepubliceerd")
        con.execute("INSERT INTO gepubliceerd SELECT * FROM ingepland")
        _zet_status(con, "gepubliceerd")


ZWARE_VAKKEN = "zware_vakken"  # sleutel in de tabel instelling


def lees_zware_vakken(con: sqlite3.Connection) -> tuple[str, ...] | None:
    """De zware vakken uit de app, of None als ze daar nog nooit ingesteld zijn."""
    rij = con.execute("SELECT waarde FROM instelling WHERE sleutel = ?", (ZWARE_VAKKEN,)).fetchone()
    return tuple(json.loads(rij[0])) if rij else None


def bewaar_zware_vakken(con: sqlite3.Connection, vakken: list[str] | tuple[str, ...]) -> None:
    """Bewaar de zware vakken: zonder lege namen en dubbels (hoofdletters tellen niet)."""
    uniek: dict[str, str] = {}
    for vak in vakken:
        vak = vak.strip()
        if vak:
            uniek.setdefault(vak.lower(), vak)
    with con:
        con.execute(
            "INSERT INTO instelling (sleutel, waarde) VALUES (?, ?) "
            "ON CONFLICT (sleutel) DO UPDATE SET waarde = excluded.waarde",
            (ZWARE_VAKKEN, json.dumps(list(uniek.values()))),
        )


class OpslaanFout(Exception):
    """Opslaan is mislukt; de tekst is bedoeld voor de gebruiker."""


# tabel -> (kolommen, sleutelkolommen). Alleen deze vaste namen komen in SQL.
TABEL_CONFIG: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "leraar": (("id", "naam", "max_uren_per_dag"), ("id",)),
    "lokaal": (("id", "naam", "type"), ("id",)),
    "onbeschikbaar": (("leraar_id", "tijdslot_id"), ("leraar_id", "tijdslot_id")),
    "les": (
        ("id", "vak", "klas", "leraar_id", "aantal_per_week", "lokaaltype"),
        ("id",),
    ),
    "lokaal_capaciteit": (("lokaal_id", "capaciteit"), ("lokaal_id",)),
    "les_eigenschap": (("les_id", "blokuur", "aantal_leerlingen"), ("les_id",)),
}
LEESBARE_TABELLEN: dict[str, tuple[str, ...]] = {
    **{naam: kolommen for naam, (kolommen, _) in TABEL_CONFIG.items()},
    "tijdslot": ("id", "dag", "uur"),
}


def lees_tabel(con: sqlite3.Connection, tabel: str) -> list[dict]:
    """Alle rijen van een tabel uit de vaste lijst, als lijst van dicts."""
    if tabel not in LEESBARE_TABELLEN:
        raise ValueError(f"Onbekende tabel: {tabel}")
    kolommen = LEESBARE_TABELLEN[tabel]
    sql = f"SELECT {', '.join(kolommen)} FROM {tabel} ORDER BY {', '.join(kolommen)}"
    return [dict(zip(kolommen, rij)) for rij in con.execute(sql)]


def _vertaal(fout: sqlite3.IntegrityError) -> str:
    """Zet een SQLite-fout om in een begrijpelijke Nederlandse melding."""
    tekst = str(fout)
    if "FOREIGN KEY" in tekst:
        return (
            "Een verwijzing klopt niet: kies een bestaande leraar of een bestaand tijdslot, "
            "of verwijder eerst de lessen die nog naar dit item verwijzen."
        )
    if "CHECK" in tekst:
        return "Een waarde is niet toegestaan: controleer het type, de aantallen en het maximum per dag."
    if "NOT NULL" in tekst:
        return "Vul alle verplichte velden in."
    if "UNIQUE" in tekst or "PRIMARY KEY" in tekst:
        return "Deze waarde bestaat al."
    return f"De wijziging is niet toegestaan: {tekst}"


def _upsert_sql(tabel: str) -> str:
    """De upsert voor een tabel uit de vaste lijst."""
    kolommen, sleutel = TABEL_CONFIG[tabel]
    overig = [k for k in kolommen if k not in sleutel]
    actie = (
        "DO UPDATE SET " + ", ".join(f"{k} = excluded.{k}" for k in overig)
        if overig
        else "DO NOTHING"
    )
    return (
        f"INSERT INTO {tabel} ({', '.join(kolommen)}) VALUES ({', '.join('?' * len(kolommen))}) "
        f"ON CONFLICT ({', '.join(sleutel)}) {actie}"
    )


def _waarden(tabel: str, rijen: list[dict]) -> list[tuple]:
    """De rijen als tuples in de kolomvolgorde van de tabel."""
    return [tuple(rij[k] for k in TABEL_CONFIG[tabel][0]) for rij in rijen]


def sla_tabel_op(
    con: sqlite3.Connection,
    tabel: str,
    rijen: list[dict],
    verwijder: list[tuple],
) -> None:
    """Schrijf wijzigingen van één tabel weg in één transactie.

    Verwijdert alleen de opgegeven sleutels en schrijft de rijen met een upsert; de
    hele tabel wordt nooit gewist, zodat ON DELETE CASCADE niets ongemerkt meeneemt.
    Een verwijderd lokaal verdwijnt ook uit het bewaarde rooster; die lesuren staan dan
    niet meer ingepland en de app meldt dat het rooster niet meer past.
    Bij een fout wordt niets opgeslagen.
    """
    sla_tabellen_op(con, [(tabel, rijen, verwijder)])


def sla_tabellen_op(
    con: sqlite3.Connection, wijzigingen: list[tuple[str, list[dict], list[tuple]]]
) -> None:
    """Zoals sla_tabel_op, voor meerdere tabellen samen in één transactie (alles of niets)."""
    for tabel, _, _ in wijzigingen:
        if tabel not in TABEL_CONFIG:
            raise ValueError(f"Onbekende tabel: {tabel}")
    try:
        with con:
            for tabel, rijen, verwijder in wijzigingen:
                sleutel = TABEL_CONFIG[tabel][1]
                wis = f"DELETE FROM {tabel} WHERE " + " AND ".join(f"{k} = ?" for k in sleutel)
                if tabel == "lokaal":  # ingepland en gepubliceerd hebben geen cascade op lokaal
                    con.executemany("DELETE FROM ingepland WHERE lokaal_id = ?", verwijder)
                    con.executemany("DELETE FROM gepubliceerd WHERE lokaal_id = ?", verwijder)
                con.executemany(wis, verwijder)
                con.executemany(_upsert_sql(tabel), _waarden(tabel, rijen))
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout


def voeg_basis_toe(
    con: sqlite3.Connection, tijdslots: list[tuple[str, int]], lokalen: list[dict]
) -> None:
    """Voeg ontbrekende tijdslots en lokalen toe; bestaande rijen blijven ongemoeid."""
    with con:
        con.executemany("INSERT OR IGNORE INTO tijdslot (dag, uur) VALUES (?, ?)", tijdslots)
        con.executemany(_upsert_sql("lokaal"), _waarden("lokaal", lokalen))


def importeer_lessen(
    con: sqlite3.Connection, leraren: list[dict], lessen: list[dict]
) -> None:
    """Schrijf nieuwe leraren en lessen in één transactie: alles of niets."""
    try:
        with con:
            con.executemany(_upsert_sql("leraar"), _waarden("leraar", leraren))
            con.executemany(_upsert_sql("les"), _waarden("les", lessen))
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout


def heeft_gebruikers(con: sqlite3.Connection) -> bool:
    """Bestaat er minstens één account?"""
    return con.execute("SELECT EXISTS (SELECT 1 FROM gebruiker)").fetchone()[0] == 1


def lees_gebruiker(con: sqlite3.Connection, naam: str) -> Gebruiker | None:
    """Het account met deze naam, zonder wachtwoord."""
    rij = con.execute(
        "SELECT naam, rol, leraar_id FROM gebruiker WHERE naam = ?", (naam,)
    ).fetchone()
    return Gebruiker(*rij) if rij else None


def lees_gebruikers(con: sqlite3.Connection) -> list[Gebruiker]:
    """Alle accounts, zonder wachtwoorden."""
    rijen = con.execute("SELECT naam, rol, leraar_id FROM gebruiker ORDER BY naam")
    return [Gebruiker(*rij) for rij in rijen]


def lees_wachtwoord_hash(con: sqlite3.Connection, naam: str) -> str | None:
    """De opgeslagen wachtwoordhash, of None als het account niet bestaat."""
    rij = con.execute("SELECT wachtwoord_hash FROM gebruiker WHERE naam = ?", (naam,)).fetchone()
    return rij[0] if rij else None


_EIS_WIJZIGING = "INSERT OR IGNORE INTO wachtwoord_wijzigen (naam) VALUES (?)"
_LOG = "INSERT INTO logboek (door, actie, doel) VALUES (?, ?, ?)"


def voeg_gebruiker_toe(
    con: sqlite3.Connection, gebruiker: Gebruiker, wachtwoord_hash: str, tijdelijk: bool = False,
    logregel: tuple[str, str] | None = None,
) -> None:
    """Maak een account aan; bij tijdelijk moet het wachtwoord eerst gewijzigd worden."""
    try:
        with con:
            con.execute(
                "INSERT INTO gebruiker (naam, wachtwoord_hash, rol, leraar_id) VALUES (?, ?, ?, ?)",
                (gebruiker.naam, wachtwoord_hash, gebruiker.rol, gebruiker.leraar_id),
            )
            if tijdelijk:
                con.execute(_EIS_WIJZIGING, (gebruiker.naam,))
            if logregel:
                con.execute(_LOG, (*logregel, gebruiker.naam))
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout


def voeg_gebruikers_toe(con: sqlite3.Connection, nieuw: list[tuple[Gebruiker, str]]) -> None:
    """Maak accounts met een tijdelijk wachtwoord, in één transactie: allemaal of geen."""
    try:
        with con:
            con.executemany(
                "INSERT INTO gebruiker (naam, wachtwoord_hash, rol, leraar_id) VALUES (?, ?, ?, ?)",
                [(g.naam, wachtwoord_hash, g.rol, g.leraar_id) for g, wachtwoord_hash in nieuw],
            )
            con.executemany(_EIS_WIJZIGING, [(g.naam,) for g, _ in nieuw])
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout


def voeg_eerste_roostermaker_toe(con: sqlite3.Connection, naam: str, wachtwoord_hash: str) -> bool:
    """Maak in één opdracht de roostermaker aan, alleen als er nog geen enkel account is."""
    with con:
        cursor = con.execute(
            """INSERT INTO gebruiker (naam, wachtwoord_hash, rol)
               SELECT ?, ?, 'roostermaker' WHERE NOT EXISTS (SELECT 1 FROM gebruiker)""",
            (naam, wachtwoord_hash),
        )
    return cursor.rowcount == 1


_NOG_EEN_ROOSTERMAKER = "EXISTS (SELECT 1 FROM gebruiker AS g WHERE g.rol = 'roostermaker' AND g.naam <> ?)"


def wijzig_gebruiker(
    con: sqlite3.Connection, gebruiker: Gebruiker, logregel: tuple[str, str] | None = None
) -> None:
    """Wijzig rol en leraar; de laatste roostermaker blijft roostermaker.

    logregel is (door, actie) en komt in dezelfde transactie in het logboek.
    """
    try:
        with con:
            cursor = con.execute(
                f"""UPDATE gebruiker SET rol = ?, leraar_id = ?
                    WHERE naam = ? AND (rol <> 'roostermaker' OR ? = 'roostermaker' OR {_NOG_EEN_ROOSTERMAKER})""",
                (gebruiker.rol, gebruiker.leraar_id, gebruiker.naam, gebruiker.rol, gebruiker.naam),
            )
            if logregel and cursor.rowcount:
                con.execute(_LOG, (*logregel, gebruiker.naam))
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout
    if cursor.rowcount == 0:
        raise OpslaanFout("Er moet minstens één roostermaker overblijven.")


def wijzig_wachtwoord(
    con: sqlite3.Connection, naam: str, wachtwoord_hash: str, tijdelijk: bool = False,
    logregel: tuple[str, str] | None = None,
) -> None:
    """Vervang een wachtwoord; trekt ook de sessies in en heft een blokkade op."""
    with con:  # één transactie: nooit een nieuw wachtwoord met nog geldige oude sessies
        cursor = con.execute(
            "UPDATE gebruiker SET wachtwoord_hash = ? WHERE naam = ?", (wachtwoord_hash, naam)
        )
        if cursor.rowcount == 0:
            raise OpslaanFout(f"Het account '{naam}' bestaat niet.")
        if logregel:
            con.execute(_LOG, (*logregel, naam))
        con.execute("DELETE FROM sessie WHERE naam = ?", (naam,))
        con.execute("DELETE FROM inlogpoging WHERE naam = ?", (naam,))
        if tijdelijk:
            con.execute(_EIS_WIJZIGING, (naam,))
        else:
            con.execute("DELETE FROM wachtwoord_wijzigen WHERE naam = ?", (naam,))


def eis_wijziging(con: sqlite3.Connection, naam: str) -> None:
    """Dit account moet eerst een eigen wachtwoord kiezen."""
    with con:
        con.execute(_EIS_WIJZIGING, (naam,))


def moet_wijzigen(con: sqlite3.Connection, naam: str) -> bool:
    """Moet dit account eerst een eigen wachtwoord kiezen?"""
    rij = con.execute("SELECT 1 FROM wachtwoord_wijzigen WHERE naam = ?", (naam,)).fetchone()
    return rij is not None


def lees_sessiemerk(con: sqlite3.Connection, naam: str) -> str | None:
    """Het merk waarmee de sessiecodes van dit account ondertekend zijn, of None."""
    rij = con.execute("SELECT merk FROM sessie WHERE naam = ?", (naam,)).fetchone()
    return rij[0] if rij else None


def bewaar_sessiemerk(con: sqlite3.Connection, naam: str, voorstel: str) -> str:
    """Bewaar het voorstel als er nog geen merk is; geef het merk dat nu geldt."""
    with con:
        con.execute("INSERT OR IGNORE INTO sessie (naam, merk) VALUES (?, ?)", (naam, voorstel))
        return lees_sessiemerk(con, naam)


def wis_sessiemerk(con: sqlite3.Connection, naam: str) -> None:
    """Trek alle sessiecodes van dit account in."""
    with con:
        con.execute("DELETE FROM sessie WHERE naam = ?", (naam,))


def reserveer_inlogpoging(
    con: sqlite3.Connection, naam: str, nu: float, maximum: int, blokkade_s: float
) -> float:
    """Tel een poging vooraf, zodat gelijktijdige pogingen de grens niet omzeilen.

    Geeft 0 als de poging mag, anders het tijdstip tot wanneer de naam geblokkeerd is.
    Een geslaagde poging wist de telling daarna met wis_inlogpogingen.
    """
    with con:  # de eerste opdracht schrijft, dus de rest gebeurt onder het schrijfslot
        con.execute("INSERT OR IGNORE INTO inlogpoging VALUES (?, 0, 0)", (naam,))
        aantal, tot = con.execute(
            "SELECT aantal, geblokkeerd_tot FROM inlogpoging WHERE naam = ?", (naam,)
        ).fetchone()
        if tot > nu:
            return tot
        aantal = 1 if tot else aantal + 1  # na een afgelopen blokkade opnieuw tellen
        tot = nu + blokkade_s if aantal >= maximum else 0
        con.execute(
            "UPDATE inlogpoging SET aantal = ?, geblokkeerd_tot = ? WHERE naam = ?",
            (aantal, tot, naam),
        )
    return 0


def wis_inlogpogingen(con: sqlite3.Connection, naam: str) -> None:
    """Vergeet de mislukte pogingen voor deze naam."""
    with con:
        con.execute("DELETE FROM inlogpoging WHERE naam = ?", (naam,))


def verwijder_gebruiker(con: sqlite3.Connection, naam: str, door: str) -> None:
    """Verwijder en log in één transactie; de laatste roostermaker blijft staan."""
    with con:
        con.execute(
            """INSERT INTO logboek (door, actie, doel)
               SELECT ?, 'account verwijderd (' || rol || ')', naam FROM gebruiker WHERE naam = ?""",
            (door, naam),
        )
        cursor = con.execute(
            f"DELETE FROM gebruiker WHERE naam = ? AND (rol <> 'roostermaker' OR {_NOG_EEN_ROOSTERMAKER})",
            (naam, naam),
        )
        if cursor.rowcount == 0:  # de fout draait ook de logregel terug
            raise OpslaanFout("Er moet minstens één roostermaker overblijven.")


def lees_logboek(con: sqlite3.Connection) -> list[dict]:
    """Het logboek, nieuwste eerst."""
    rijen = con.execute("SELECT tijd, door, actie, doel FROM logboek ORDER BY id DESC")
    return [dict(zip(("tijd", "door", "actie", "doel"), rij)) for rij in rijen]


def lees_afwezig(con: sqlite3.Connection) -> frozenset[tuple[str, int]]:
    """De afwezigheid als (leraar_id, tijdslot_id)-paren."""
    return frozenset(con.execute("SELECT leraar_id, tijdslot_id FROM afwezig"))


def zet_afwezig(con: sqlite3.Connection, afwezig: frozenset[tuple[str, int]]) -> None:
    """Vervang de afwezigheid door deze paren, in één transactie."""
    try:
        with con:
            con.execute("DELETE FROM afwezig")
            con.executemany("INSERT INTO afwezig (leraar_id, tijdslot_id) VALUES (?, ?)", sorted(afwezig))
    except sqlite3.IntegrityError as fout:
        raise OpslaanFout(_vertaal(fout)) from fout
