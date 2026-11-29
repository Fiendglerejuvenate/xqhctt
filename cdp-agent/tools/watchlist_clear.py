"""`tv_watchlist_remove_all_symbols` -- entfernt ALLE Symbole einer Beobachtungsliste, die
Liste selbst bleibt bestehen. `tv_watchlist_delete_entire_list` (echtes Löschen samt
Inventar-Eintrag) sitzt in `tools/watchlist_delete.py` -- reine Zeilengrenze
(350-Zeilen-Regel), keine fachliche Trennung (Vorbild `draw_write.py`/
`draw_remove.py`).

**Leeren und Löschen sind zwei verschiedene Wege, keine Parametrisierung
desselben Wegs** (Entscheidung vom 27.07.2026) -- s.
Moduldocstring von `tools/watchlist_delete.py` für die volle Herleitung
(TradingViews eigenes Kopfzeilen-Menü "Liste löschen" LEERT NUR, der echte
Löschweg liegt anderswo). Der hiesige Weg über das Kopfzeilen-Menü
(`DELETE_LIST_ICON_SIGNATURE`) leert deshalb ausschließlich, nachgewiesen
über das Inventar (die Liste bleibt danach unverändert darin stehen).

`tv_watchlist_remove_all_symbols` verlangt `confirm=True` (Präzedenzfall `tv_draw_remove_all_drawings`:
nicht rückholbar, trifft ohne Bestätigung Nutzerdaten). Der `name`-Parameter
ist optional -- ohne Angabe die aktive Liste, kein Wechsel. Mit `name`
aktiviert `_resolve_named_list()` (`tools/watchlist_target.py`) die Zielliste
zuerst und stellt danach die vorher aktive wieder her, weil der Klarweg
selbst nur auf die AKTIVE Liste wirkt (anders als `tv_watchlist_delete_entire_list`,
das über die Zeilen-ID im "Watchlisten"-Dialog geht und deshalb ohne
Aktivwechsel auskommt).
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .watchlist_read import (
    _BROWSER_PARAMS,
    _click_confirm_dialog,
    _click_menu_item,
    _close_lists_dialog,
    _open_lists_dialog,
    _read_active_list_name,
    _read_dialog_rows,
    _read_tree_symbols,
)
from .watchlist_target import _apply_restore_outcome, _resolve_named_list, _restore_previous_list

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Icon-Signatur des Menüpunkts "Liste löschen" im Kopfzeilen-Menü der
# Beobachtungsliste (gemessen 31.07.2026, im Menü eindeutig). Der Eintrag
# trägt weder `data-name` noch `data-qa-id` noch ein Tastenkürzel -- auch auf
# keinem seiner Nachfahren --, sein Icon ist damit das einzige sprachfreie
# Merkmal. Die Konstante bleibt bewusst hier statt in einer geteilten
# Tabelle: dieselbe Signatur kann in einem anderen Menü einem anderen
# Eintrag gehören.
DELETE_LIST_ICON_SIGNATURE = "96f093d82232"

# Bounded Retry für den Bestätigungsdialog (montiert per React-State-Update,
# analog `watchlist_read.MENU_CLICK_RETRY_ATTEMPTS`). Dieselben Werte gelten
# in `tools/watchlist_delete.py` -- beide Werkzeuge bedienen denselben
# Dialogtyp, unabhängig voneinander gemessen mit demselben Ergebnis.
CONFIRM_RETRY_ATTEMPTS = 5
CONFIRM_RETRY_INTERVAL = 0.3

# Rundenbasiertes Nachlesen der Symbolliste nach einem Bestätigungsklick,
# statt eines einzelnen Lesevorgangs.
VERIFY_ATTEMPTS = 10
VERIFY_INTERVAL = 0.3


@tool(
    name="tv_watchlist_remove_all_symbols",
    description=(
        "Entfernt ALLE Symbole einer Beobachtungsliste -- die Liste selbst "
        "bleibt bestehen (nachgewiesen über das Inventar). Ohne 'name' die "
        "aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste "
        "zuerst aktiviert und danach die vorher aktive Liste "
        "wiederhergestellt -- der tatsächliche Ablauf steht in "
        "side_effects des Ergebnisses. Greift nur mit confirm=True; ohne "
        "Bestätigung wird nichts angefasst. Die Rückgabe nennt die "
        "tatsächlich geleerte Liste (name), nicht zwingend den "
        "angeforderten. Scheitert mit 'name' die Rückstellung der vorher "
        "aktiven Liste, meldet data.previous_list_restored das als False, "
        "zusätzlich eine Warnung -- das Leeren selbst war davon unberührt."
    ),
    side_effects=(
        "entfernt alle Symbole einer Beobachtungsliste (nur mit "
        "confirm=True); mit 'name' zusätzlich: aktiviert die Zielliste und "
        "stellt danach die vorher aktive Liste wieder her"
    ),
    smoke=SmokeCall(params={"name": "NICHT_VORHANDENE_LISTE_XYZ123", "confirm": False}),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, before_count, after_count, "
        "still_in_inventory, und -- nur mit 'name' -- previous_list_restored"
    ),
    params=(
        Param("name", str, description="Zielliste -- ohne Angabe die aktive Liste"),
        Param("confirm", bool, default=False, description="Muss explizit True sein, sonst wird nichts geleert"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_remove_all_symbols(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "name muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        name = name.strip()
    if overrides.get("confirm") is not True:
        return build_result(
            False,
            "confirm_required",
            data={"detail": "confirm=True ist Pflicht, um eine Watchlist zu leeren -- nichts wurde angefasst"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure
    sleeper = sleep or asyncio.sleep

    context, resolve_failure = await _resolve_named_list(client, name, sleep=sleep)
    if resolve_failure is not None:
        return resolve_failure
    switch_effect = ["liste_gewechselt_und_zurückgestellt"] if context["switched"] else []

    async def _do_clear() -> dict:
        target_name = await _read_active_list_name(client)

        before_symbols = await _read_tree_symbols(client)
        before_count = len(before_symbols) if before_symbols is not None else None

        opened_menu = await client.evaluate(load_js("watchlist_menu_open"))
        if not opened_menu.get("ok"):
            return build_result(
                False, opened_menu.get("reason", "menu_open_failed"), data={"name": target_name}, side_effects=switch_effect
            )
        clicked_clear = await _click_menu_item(client, icon=DELETE_LIST_ICON_SIGNATURE, sleep=sleep)
        if not clicked_clear.get("ok"):
            return build_result(
                False,
                clicked_clear.get("reason", "menu_item_not_found"),
                data={"name": target_name},
                side_effects=switch_effect,
            )

        confirmed: dict = {"ok": False}
        for attempt in range(CONFIRM_RETRY_ATTEMPTS):
            confirmed = await _click_confirm_dialog(client, confirm=True)
            if confirmed.get("ok"):
                break
            if attempt + 1 < CONFIRM_RETRY_ATTEMPTS:
                await sleeper(CONFIRM_RETRY_INTERVAL)
        if not confirmed.get("ok"):
            return build_result(
                False, "confirm_dialog_not_found", data={"name": target_name}, side_effects=switch_effect
            )

        after_symbols: Optional[list] = None
        for attempt in range(VERIFY_ATTEMPTS):
            after_symbols = await _read_tree_symbols(client)
            if after_symbols is not None and len(after_symbols) == 0:
                break
            if attempt + 1 < VERIFY_ATTEMPTS:
                await sleeper(VERIFY_INTERVAL)
        if after_symbols is None or len(after_symbols) != 0:
            return build_result(
                False,
                "clear_failed",
                data={"name": target_name, "detail": "Symbole nach dem Leeren noch vorhanden"},
                side_effects=switch_effect,
            )

        reopened = await _open_lists_dialog(client, sleep=sleep)
        still_present = False
        inventory_count: Optional[int] = None
        if reopened.get("ok"):
            rows_after_result = await _read_dialog_rows(client, sleep=sleep)
            if rows_after_result.get("ok"):
                rows_after = rows_after_result.get("rows", [])
                inventory_count = len(rows_after)
                still_present = any(
                    (r.get("title") or "").strip().lower() == (target_name or "").strip().lower() for r in rows_after
                )
        await _close_lists_dialog(client)

        if not still_present:
            return build_result(
                False,
                "clear_failed",
                data={
                    "name": target_name,
                    "detail": "Watchlist nach dem Leeren nicht mehr im Inventar -- das wäre Löschen, nicht Leeren",
                },
                side_effects=switch_effect,
            )

        return build_result(
            True,
            "ok",
            data={
                "name": target_name,
                "before_count": before_count,
                "after_count": 0,
                "still_in_inventory": True,
                "inventory_count": inventory_count,
            },
            side_effects=["watchlist_geleert"] + switch_effect,
        )

    restored_ok = True
    try:
        outcome = await _do_clear()
    finally:
        restored_ok = await _restore_previous_list(client, context, sleep=sleep)
    return _apply_restore_outcome(outcome, context, restored_ok)
