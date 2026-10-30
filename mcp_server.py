"""MCP-server die allerlei lesgegevens omzet naar de lessen-CSV van de app.

Starten: python mcp_server.py (stdio). Vaste formaten leest de server zelf; bij iets anders,
zoals een PDF of foto, leest de AI-assistent de lessen en controleert converteer_rijen ze.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from src.conversie import (
    ALIASSEN,
    KOLOMMEN,
    SOORTEN_LOKAAL,
    Conversie,
    ConversieFout,
    converteer,
    herken_kolommen,
    lees_bestand,
    naar_csv,
    uit_rijen,
)

server = MCPServer(
    "schoolrooster-conversie",
    instructions=(
        "Zet lesgegevens om naar de CSV van de schoolrooster-app. Begin met bekijk_bestand. "
        "Herkent die niet alle kolommen, geef dan 'kolommen' mee aan converteer_bestand. Voor "
        "PDF, foto's of losse tekst: lees de lessen zelf en gebruik converteer_rijen. Verzin "
        "nooit uren, klassen of leraren: laat ze weg en meld wat ontbreekt."
    ),
)


def _uitkomst(conversie: Conversie, doel_pad: str | None, overschrijven: bool) -> dict[str, Any]:
    """Het resultaat voor de assistent; schrijft de CSV als er een doel is."""
    tekst = naar_csv(conversie.rijen)
    resultaat: dict[str, Any] = {
        "lessen": len(conversie.rijen),
        "lesuren_per_week": sum(r.uren_per_week for r in conversie.rijen),
        "meldingen": [{"ernst": m.ernst, "tekst": m.tekst} for m in conversie.meldingen],
        "csv": tekst,
    }
    if doel_pad:
        doel = Path(doel_pad).expanduser()
        if doel.exists() and not overschrijven:
            raise ConversieFout(f"{doel} bestaat al. Zet overschrijven aan of kies een andere naam.")
        doel.write_text(tekst, encoding="utf-8")
        resultaat["geschreven_naar"] = str(doel)
    return resultaat


def _veilig(actie) -> dict[str, Any]:
    """Geef een fout terug als gewone tekst, zodat de assistent kan bijsturen."""
    try:
        return actie()
    except (ConversieFout, OSError) as fout:
        return {"fout": str(fout)}


def _lees_pad(pad: str) -> tuple[str, bytes]:
    """De naam en inhoud van een bestand."""
    bestand = Path(pad).expanduser()
    return bestand.name, bestand.read_bytes()


@server.tool()
def formaat() -> dict[str, Any]:
    """Toon het doelformaat en de kolomnamen die vanzelf herkend worden."""
    return {
        "kolommen": list(KOLOMMEN),
        "soorten_lokaal": list(SOORTEN_LOKAAL),
        "herkende_namen": {veld: list(namen) for veld, namen in ALIASSEN.items()},
        "uren": "Verplicht. Geef uren_per_week, of start en einde per blok: die worden opgeteld.",
    }


@server.tool()
def bekijk_bestand(pad: str, voorbeeldrijen: int = 3) -> dict[str, Any]:
    """Bekijk een bestand: soort, kolommen, welke herkend zijn en enkele voorbeeldrijen."""

    def actie() -> dict[str, Any]:
        soort, gegevens = lees_bestand(*_lees_pad(pad))
        if soort == "webuntis":
            return {"soort": soort, "uitleg": "Wordt rechtstreeks omgezet met converteer_bestand."}
        koppen = list(dict.fromkeys(k for rij in gegevens for k in rij))
        return {
            "soort": soort,
            "rijen": len(gegevens),
            "kolommen": koppen,
            "herkend": herken_kolommen(koppen),
            "voorbeeld": [{k: str(v) for k, v in rij.items()} for rij in gegevens[:voorbeeldrijen]],
        }

    return _veilig(actie)


@server.tool()
def converteer_bestand(
    pad: str,
    doel_pad: str | None = None,
    kolommen: dict[str, str] | None = None,
    standaard_lokaal: str = "regulier",
    overschrijven: bool = False,
) -> dict[str, Any]:
    """Zet CSV, TSV, Excel, JSON of WebUntis om; 'kolommen' koppelt veld aan bronkolom."""
    return _veilig(
        lambda: _uitkomst(
            converteer(*_lees_pad(pad), kolommen, standaard_lokaal), doel_pad, overschrijven
        )
    )


@server.tool()
def converteer_rijen(
    rijen: list[dict[str, Any]],
    doel_pad: str | None = None,
    standaard_lokaal: str = "regulier",
    overschrijven: bool = False,
) -> dict[str, Any]:
    """Controleer rijen die de assistent zelf uit een PDF, foto of tekst heeft gehaald."""
    return _veilig(lambda: _uitkomst(uit_rijen(rijen, None, standaard_lokaal), doel_pad, overschrijven))


if __name__ == "__main__":
    server.run()
