# SPDX-License-Identifier: GPL-3.0-only
"""Numbered cable records kept in one JSON file."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("CABLE_LABELLER_DATA", ROOT / "data"))


def load():
    try:
        return json.loads((DATA / "cables.json").read_text())
    except FileNotFoundError:
        return {}


def save(cables):
    DATA.mkdir(parents=True, exist_ok=True)
    temporary = DATA / "cables.json.tmp"
    temporary.write_text(json.dumps(cables, indent=2) + "\n")
    temporary.replace(DATA / "cables.json")


def get(number):
    try:
        return load()[str(number)]
    except KeyError:
        raise KeyError(f"no cable #{number}") from None


def put(record, number=None):
    """Store a record under `number`, or the next free one. Returns the number."""
    cables = load()
    if number is None:
        number = max((int(key) for key in cables), default=0) + 1
    elif str(number) not in cables:
        raise KeyError(f"no cable #{number}")
    cables[str(number)] = record
    save(cables)
    return number
