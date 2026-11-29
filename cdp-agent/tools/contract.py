# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Ergebnis-Kontrakt: die eine Rueckgabeform fuer alle Tools.

Additiv um den Bestand herum definiert, nicht neu erfunden:
    - `ok` (bool) und `status` (str) bleiben Kontraktschluessel aus dem Bestand --
      kein Umbenennen in `success`.
    - `warnings`, `side_effects` und `data` sind neu.

Bestandstools (`system_get_health`, `system_launch_browser`) bekommen ueber
`with_contract_fields()` nur die drei neuen Felder dazu; ihre Fachdaten
(`checks`, `browser`, `port`, `sources`, `detail`) bleiben, wo sie heute sind,
und wandern NICHT nach `data` -- das waere ein Bruch mit den bestehenden
Tests, ohne dass das hier daran etwas aendern soll. Neue Tools (Stufe B)
legen ihre Nutzdaten stattdessen ueber `build_result()` in `data` ab.

Ein Fehlschlag meldet `ok: false` mit einem verwertbaren Grund statt eine
Ausnahme durchzureichen -- Vorbild `data_get_market_depth`.
"""

from __future__ import annotations

from typing import Optional

CONTRACT_KEYS = ("ok", "status", "warnings", "side_effects", "data")


def with_contract_fields(
    result: dict,
    *,
    warnings: Optional[list] = None,
    side_effects: Optional[list] = None,
    data: Optional[dict] = None,
) -> dict:
    """Ergaenzt ein bestehendes Ergebnis-Dict um die drei neuen Kontraktfelder.

    Fuer Bestandstools: `result` traegt `ok`/`status` und seine Fachdaten schon
    an ihrer heutigen Stelle -- hier kommen nur `warnings`, `side_effects` und
    `data` dazu, nichts wird umbenannt oder verschoben. `setdefault` lässt ein
    bereits gesetztes Feld (z. B. von einem Aufrufer, der `side_effects`
    explizit an `_result()` uebergeben hat) unangetastet.
    """
    result.setdefault("warnings", list(warnings) if warnings else [])
    result.setdefault("side_effects", list(side_effects) if side_effects else [])
    result.setdefault("data", data if data is not None else {})
    return result


def build_result(
    ok: bool,
    status: str,
    *,
    data: Optional[dict] = None,
    warnings: Optional[list] = None,
    side_effects: Optional[list] = None,
) -> dict:
    """Baut ein vollstaendiges Kontrakt-Ergebnis fuer ein NEUES Tool (Stufe B/C)."""
    return {
        "ok": ok,
        "status": status,
        "warnings": list(warnings) if warnings else [],
        "side_effects": list(side_effects) if side_effects else [],
        "data": data if data is not None else {},
    }


def has_contract_fields(result: dict) -> bool:
    """Prueft, ob ein Ergebnis alle Kontraktschluessel traegt."""
    return all(key in result for key in CONTRACT_KEYS)
