"""`tv_watchlist_new` -- legt eine neue Beobachtungsliste an. `tv_watchlist_
remove_all_symbols`/`tv_watchlist_delete_entire_list` sitzen aus Zeilengründen in
`tools/watchlist_delete.py` (reine 350-Zeilen-Trennung, keine fachliche --
Vorbild `draw_write.py`/`draw_remove.py`). Lesen (`tv_watchlist_get_active_list_symbols`,
geteilte Bausteine) sitzt in `tools/watchlist_read.py`, das
symbolschreibende Trio in `tools/watchlist_write.py`.

Gemessener Weg (27.07.2026, Testlayout): Kopfzeilen-Menü der aktiven Liste
(`watchlists-button`) -> Menüpunkt "Neue Liste erstellen" (per `aria-label`
gefunden) -> Inline-Eingabefeld `input.input-H0xdCnFS` erscheint DIREKT im
Menü (kein modaler Dialog, anders als `tv_layout_new_and_activate`s "Layout erstellen"-
Dialog) -- nicht zuverlässig automatisch fokussiert, deshalb expliziter
`.focus()` in `watchlist_new_list_type_name.js`. Ein echter CDP-Enter-
Tastendruck bestätigt; die neue Liste wird automatisch aktiv und ist leer.
Ein per Escape abgebrochener Anlegevorgang hinterlässt kein Artefakt
(mehrfach gemessen).

Erfolg wird -- wie bei `tv_layout_new_and_activate` -- über das Inventar nachgewiesen
(ID-Diff vor/nach dem Absenden gegen den "Watchlisten"-Dialog), nicht über
den Rücklaufwert der Eingabe selbst: ein bereits vergebener Name könnte
sonst still einen zweiten, gleichnamigen Eintrag erzeugen oder abgelehnt
werden, ohne dass der Aufrufer den Unterschied sähe.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .watchlist_read import (
    _BROWSER_PARAMS,
    _click_menu_item,
    _close_lists_dialog,
    _find_row_by_name,
    _open_lists_dialog,
    _read_dialog_rows,
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Icon-Signatur des Menüpunkts "Neue Liste erstellen" im Kopfzeilen-Menü der
# Beobachtungsliste (gemessen 31.07.2026, im Menü eindeutig). Der Eintrag
# trägt weder `data-name` noch `data-qa-id` noch ein Tastenkürzel -- auch auf
# keinem seiner Nachfahren --, sein Icon ist damit das einzige sprachfreie
# Merkmal. Die Konstante bleibt bewusst hier statt in einer geteilten
# Tabelle: dieselbe Signatur kann in einem anderen Menü einem anderen
# Eintrag gehören.
NEW_LIST_ICON_SIGNATURE = "e1b1fbc46320"

TYPE_NAME_RETRY_ATTEMPTS = 5
TYPE_NAME_RETRY_INTERVAL = 0.2

# Rundenbasiertes Nachlesen des Inventars nach dem Absenden, statt eines
# einzelnen Lesevorgangs (Vorbild `layout_new._find_created_layout`).
VERIFY_ATTEMPTS = 10
VERIFY_INTERVAL = 0.3


@tool(
    name="tv_watchlist_new",
    description=(
        "Legt eine neue, leere Beobachtungsliste an -- über das "
        "Kopfzeilen-Menü ('Neue Liste erstellen'), über das Inventar "
        "('Watchlisten'-Dialog) zurückgelesen. Ein bereits vergebener Name "
        "führt zu ok:false/name_already_exists statt zu einem stillen "
        "Duplikat."
    ),
    side_effects="legt eine neue Beobachtungsliste an und macht sie zur aktiven Liste",
    smoke=SmokeCall(params={"name": ""}),
    returns="Kontrakt-Ergebnis; data trägt name, list_id, symbol_count",
    params=(
        Param("name", str, required=True, description="Name der neuen Liste"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_new(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure
    sleeper = sleep or asyncio.sleep

    opened = await _open_lists_dialog(client, sleep=sleep)
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "dialog_open_failed"), data={})
    existing, rows_before = await _find_row_by_name(client, name)
    ids_before = {r["id"] for r in rows_before}
    await _close_lists_dialog(client)

    # Der bereits gelesene Bestand entscheidet JETZT,
    # statt nur im Fehlschlagzweig als Erklaerung zu dienen. Vorher lief das
    # Anlegen auch bei vergebenem Namen durch -- gemessen entstanden zwei
    # gleichnamige Listen (343651921/343651927), beide mit ok:true, obwohl die
    # Tool-Beschreibung ausdruecklich `name_already_exists` zusagt. Gleichnamige
    # Listen machen anschliessend jedes namensadressierte Tool der Gruppe
    # mehrdeutig (add/remove/delete treffen dann irgendeine davon), deshalb wird
    # hier abgebrochen, BEVOR das Menue ueberhaupt geoeffnet wird.
    if existing is not None:
        return build_result(
            False,
            "name_already_exists",
            data={"name": name, "existing_id": existing["id"]},
            warnings=[
                f"Es gibt bereits eine Beobachtungsliste namens {name!r} "
                f"(ID {existing['id']}) -- es wurde NICHTS angelegt und kein Menue "
                "geoeffnet. Gleichnamige Listen liessen sich ueber den Namen nicht "
                "mehr auseinanderhalten."
            ],
        )

    opened_menu = await client.evaluate(load_js("watchlist_menu_open"))
    if not opened_menu.get("ok"):
        return build_result(False, opened_menu.get("reason", "menu_open_failed"), data={})
    clicked_new = await _click_menu_item(client, icon=NEW_LIST_ICON_SIGNATURE, sleep=sleep)
    if not clicked_new.get("ok"):
        return build_result(False, clicked_new.get("reason", "menu_item_not_found"), data={})

    typed = {"ok": False}
    for attempt in range(TYPE_NAME_RETRY_ATTEMPTS):
        typed = await client.evaluate(render_js("watchlist_new_list_type_name", NAME=safe_string(name)))
        if typed.get("ok"):
            break
        if attempt + 1 < TYPE_NAME_RETRY_ATTEMPTS:
            await sleeper(TYPE_NAME_RETRY_INTERVAL)
    if not typed.get("ok"):
        return build_result(False, "dialog_type_failed", data={"detail": typed.get("reason", "")})

    await keyboard.press_enter(client)

    created: Optional[dict] = None
    for attempt in range(VERIFY_ATTEMPTS):
        dialog = await _open_lists_dialog(client, sleep=sleep)
        if dialog.get("ok"):
            rows_result = await _read_dialog_rows(client, sleep=sleep)
            if rows_result.get("ok"):
                new_row = next(
                    (
                        r
                        for r in rows_result.get("rows", [])
                        if r["id"] not in ids_before and (r.get("title") or "").strip().lower() == name.lower()
                    ),
                    None,
                )
                if new_row is not None:
                    created = new_row
                    await _close_lists_dialog(client)
                    break
        await _close_lists_dialog(client)
        if attempt + 1 < VERIFY_ATTEMPTS:
            await sleeper(VERIFY_INTERVAL)

    if created is None:
        # Der frueher hier stehende `name_already_exists`-Zweig ist entfallen:
        # dieser Fall wird oben entschieden, BEVOR etwas angelegt wird.
        return build_result(False, "creation_not_verified", data={"name": name})

    return build_result(
        True,
        "ok",
        data={"name": name, "list_id": created["id"], "symbol_count": created.get("symbols")},
        side_effects=["watchlist_angelegt"],
    )
