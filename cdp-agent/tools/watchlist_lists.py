"""`tv_watchlist_list_all_lists` -- führt das Inventar aller Beobachtungslisten nach
außen, das `tools/watchlist_read.py` intern schon liest (`_open_lists_dialog()`
+ `_read_dialog_rows()` + `_close_lists_dialog()`, gebraucht von `tv_watchlist_
new` und `tv_watchlist_delete_entire_list`). Kein zweiter Leseweg -- dieselben Bausteine,
nur nach außen gereicht.

**Rein lesend, kein Chart-Lock** -- dieselbe Begründung wie beim Rest der
Gruppe (s. Moduldocstring von `tools/watchlist_read.py`): das Inventar ändert
weder Symbol noch Auflösung noch Study-Sichtbarkeit.

Der System-Eintrag "Gelöschte Symbole" (`data-id="deleted_symbols_list_id"`)
ist keine Nutzerliste -- er lässt sich leeren, aber nicht entfernen. Er
erscheint mit `is_system: true`, nicht stillschweigend mitgezählt und nicht
stillschweigend unterschlagen.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import SmokeCall, tool
from .watchlist_read import (
    _BROWSER_PARAMS,
    _close_lists_dialog,
    _open_lists_dialog,
    _read_dialog_rows,
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Feldauswahl. Keine
# Diagnosefelder: jede Angabe beschreibt die Liste selbst. `symbols` und
# `sections` sind BEIDE schon heute reine Zahlen (aus dem `title`-Attribut
# des Badges geparst, s. `cdp/js/watchlist_dialog_rows.js`) -- dieses Tool
# liest nie die vollstaendigen Mitgliederlisten einer Watchlist (das tut
# `tv_watchlist_get_active_list_symbols`). Die urspruengliche Planung sprach von
# "vollstaendigen Symbolreihen", die es hier nicht gibt; korrigiert 20.08.2026
# -- nur `sections` wandert hinter die Anforderung,
# `symbols` (die Symbolzahl) bleibt im Standard-Set.
WATCHLIST_LIST_ALL_FIELDS = FieldSpec(
    fields=(
        Field("id", standard=True, in_list="lists"),
        Field("name", standard=True, in_list="lists"),
        Field("symbols", standard=True, in_list="lists"),
        Field("sections", in_list="lists"),
        Field("active", standard=True, in_list="lists"),
        Field("is_system", standard=True, in_list="lists"),
        Field("count", standard=True),
    ),
)

# Der System-Eintrag "Gelöschte Symbole" -- gemessene, feste ID (s.
# Moduldocstring), kein durchgehendes Schema wie bei den übrigen IDs.
SYSTEM_LIST_IDS = frozenset({"deleted_symbols_list_id"})


def _to_public_row(row: dict) -> dict:
    """Übersetzt eine interne Dialog-Zeile (`id`/`title`/`symbols`/
    `sections`/`active`) in die öffentliche Form dieses Tools -- `sections`
    bleibt `None`, wenn `watchlist_dialog_rows.js` die zweite Zahl nicht
    lesen konnte (unbelegter Fall, nicht als 0 geraten)."""
    return {
        "id": row.get("id"),
        "name": row.get("title"),
        "symbols": row.get("symbols"),
        "sections": row.get("sections"),
        "active": bool(row.get("active")),
        "is_system": row.get("id") in SYSTEM_LIST_IDS,
    }


@tool(
    name="tv_watchlist_list_all_lists",
    description=(
        "Listet alle Beobachtungslisten des Kontos -- Name, interne ID, "
        "Anzahl der Symbole und Abschnitte getrennt ausgewiesen (nicht die im "
        "Badge zusammengezählte Summe), welche Liste gerade aktiv ist. Der "
        "System-Eintrag 'Gelöschte Symbole' ist über is_system als solcher "
        "erkennbar, keine Nutzerliste. Liefert ohne weitere Angabe je Liste "
        "id, name, symbols (Anzahl), active und is_system, dazu count; "
        "sections (Anzahl) kommt nur auf Anforderung (fields, "
        "z. B. ['+sections'])."
    ),
    side_effects="öffnet bei Bedarf das Watchlist-Panel -- rein lesend, kein Chart-Zustand betroffen",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt lists (Zeilen mit "
        "id/name/symbols/sections/active/is_system), count. Standard-Set je "
        "Liste: id, name, symbols, active, is_system, dazu count. Nur auf "
        "Anforderung je Liste: sections. Diagnosefelder hat dieses Tool keine"
    ),
    params=_BROWSER_PARAMS,
    fields=WATCHLIST_LIST_ALL_FIELDS,
)
async def watchlist_list_all_lists(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    opened = await _open_lists_dialog(client, sleep=sleep)
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "dialog_open_failed"), data={})

    rows_result = await _read_dialog_rows(client, sleep=sleep)
    await _close_lists_dialog(client)
    if not rows_result.get("ok"):
        return build_result(False, rows_result.get("reason", "watchlist_unavailable"), data={})

    rows = [_to_public_row(r) for r in rows_result.get("rows", [])]
    return build_result(True, "ok", data={"lists": rows, "count": len(rows)})
