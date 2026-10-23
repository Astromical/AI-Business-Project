"""Opdrachtregel: python -m src.cli seed|solve|check."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.db import maak_schema, verbind
from src.seed import LABEL, VARIANTEN, seed

STANDAARD_PAD = "data/rooster.db"


def _seed(pad: str, variant: str) -> None:
    """Maak de database met schema en voorbeelddata."""
    Path(pad).parent.mkdir(parents=True, exist_ok=True)
    con = verbind(pad)
    try:
        maak_schema(con)
        seed(con, variant)
        (lesuren,) = con.execute("SELECT SUM(aantal_per_week) FROM les").fetchone()
    finally:
        con.close()
    print(f"Database '{pad}' gemaakt (variant '{variant}', {lesuren} lesuren).")
    print(LABEL)


def main(argv: list[str] | None = None) -> None:
    """Verwerk de opdrachtregel."""
    parser = argparse.ArgumentParser(prog="python -m src.cli")
    sub = parser.add_subparsers(dest="opdracht", required=True)
    p_seed = sub.add_parser("seed", help="maak de database met voorbeelddata")
    p_seed.add_argument("--pad", default=STANDAARD_PAD)
    p_seed.add_argument("--variant", choices=VARIANTEN, default="voorbeeld")
    args = parser.parse_args(argv)
    if args.opdracht == "seed":
        _seed(args.pad, args.variant)


if __name__ == "__main__":
    main()
