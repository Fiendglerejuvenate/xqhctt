# free signals: https://194-242-56-10.sslip.io/m/gh
"""Das "eine benannte, nicht-aktive Liste ansprechen"-Muster, das der ganze
`name`-Parameter der Tool-Gruppe Beobachtungsliste trägt -- eigene Datei aus
Zeilengründen (350-Zeilen-Regel), baut auf den Primitiven aus
`tools/watchlist_read.py` auf (`_open_lists_dialog()`, `_find_row_by_name()`
u. a.), keine fachliche Trennung.

`tv_watchlist_get_active_list_symbols`/`add`/`tv_watchlist_remove_symbols`/
`tv_watchlist_remove_all_symbols` lesen bzw. schreiben ausschließlich
die AKTIVE Liste -- ein Schreib-/Lesepfad, der eine inaktive Liste direkt
anspricht, ist in diesem Projekt nicht gemessen. `_activate_list_by_name()`
aktiviert die Zielliste deshalb über denselben Zeilenklick, den
`tv_watchlist_remove_all_symbols` als erstes Werkzeug der Gruppe dafür nutzte, bevor die
eigentliche Arbeit läuft, und `_resolve_named_list()`/`_restore_previous_
list()`/`_apply_restore_outcome()` bilden das dazu gehörige Wechsel-Arbeit-
Zurückstellen-Muster (Vorbild `tv_data_get_symbol_quote_by_chart_switch`,
`tools/data_quote.py`: Wechsel
und Rückstellung sind ein `try`/`finally`, kein optionaler letzter Schritt,
und der Rückgabewert der Rückstellung landet als `previous_list_restored`
im Ergebnis -- nie stillschweigend verworfen).

`tv_watchlist_delete_entire_list` braucht das NICHT: seine Lösch-Aktion (Zeilen-Icon im
"Watchlisten"-Dialog) wirkt über die Zeilen-ID, unabhängig vom Aktivzustand
-- ohne `name` wählt es stattdessen die aktuell aktive Zeile aus dem
Inventar (`_find_target_row()`, hier auch, weil fachlich zur selben Frage
"welche Zeile ist gemeint" gehörig).
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .contract import build_result
from .watchlist_read import (
    _close_lists_dialog,
    _find_row_by_name,
    _open_lists_dialog,
    _read_active_list_name,
    _read_dialog_rows,
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Aktivieren einer Zeile im "Watchlisten"-Dialog wirkt praktisch sofort, aber
# nur mit 0,6s Wartezeit gemessen (kein Polling gemessen, zuerst gebraucht
# von `tv_watchlist_remove_all_symbols`, das dieselbe Konstante hier gemeinsam nutzt).
ACTIVATE_SETTLE_SECONDS = 0.6


async def _find_target_row(client, name: Optional[str]) -> tuple[Optional[dict], list]:
    """Sucht die Zielzeile im bereits geöffneten "Watchlisten"-Dialog -- mit
    `name` per Namensvergleich (`_find_row_by_name()`), ohne `name` die
    aktuell aktive Zeile. Gebraucht von `tv_watchlist_delete_entire_list`: dessen
    Lösch-Aktion wirkt über die Zeilen-ID, unabhängig vom Aktivzustand --
    kein Aktivieren nötig, auch nicht für die Ermittlung der Zeile selbst."""
    if name is not None:
        return await _find_row_by_name(client, name)
    rows_result = await _read_dialog_rows(client)
    if not rows_result.get("ok"):
        return None, []
    rows = rows_result.get("rows", [])
    row = next((r for r in rows if r.get("active")), None)
    return row, rows


async def _activate_list_by_name(client, name: str, *, sleep: _Sleep = None) -> dict:
    """Aktiviert die per `name` benannte Liste über den "Watchlisten"-Dialog
    (Zeilenklick, `watchlist_dialog_row_click` -- derselbe Weg, den
    `tv_watchlist_remove_all_symbols` schon fürs eigene Aktivieren nutzte). Bereits aktive
    Zielliste wird übersprungen (`switched: False`, kein Klick). Der einzige
    in diesem Projekt gemessene Weg, eine NICHT-aktive Liste anzusprechen --
    ein Schreibpfad, der eine inaktive Liste direkt beschreibt, ist nicht
    gemessen (s. `_resolve_named_list()`)."""
    sleeper = sleep or asyncio.sleep
    opened = await _open_lists_dialog(client, sleep=sleep)
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "dialog_open_failed"), data={"name": name})
    row, _rows = await _find_row_by_name(client, name)
    if row is None:
        await _close_lists_dialog(client)
        return build_result(False, "watchlist_not_found", data={"name": name})
    if row.get("active"):
        await _close_lists_dialog(client)
        return build_result(True, "ok", data={"name": name, "switched": False})
    activated = await client.evaluate(render_js("watchlist_dialog_row_click", ROW_ID=safe_string(row["id"])))
    if not activated.get("ok"):
        await _close_lists_dialog(client)
        return build_result(False, "activate_failed", data={"name": name})
    await sleeper(ACTIVATE_SETTLE_SECONDS)
    await _close_lists_dialog(client)
    return build_result(True, "ok", data={"name": name, "switched": True})


async def _resolve_named_list(client, name: Optional[str], *, sleep: _Sleep = None) -> tuple[Optional[dict], Optional[dict]]:
    """Löst ein optionales `name` in einen Arbeitskontext auf -- ohne Angabe
    die aktive Liste (keine Dialog-Interaktion, Bestandsverhalten
    unverändert). Mit Angabe wird die benannte Liste über
    `_activate_list_by_name()` zur aktiven gemacht (falls nötig); der
    Aufrufer bekommt den vorher aktiven Namen zurück, um ihn im `finally`
    über `_restore_previous_list()` wiederherzustellen.

    Liefert `(kontext, fehler)`: bei unbekanntem `name` oder gescheitertem
    Aktivieren ist `kontext` None und `fehler` ein fertiges Kontrakt-Ergebnis
    (`ok:false`) -- der Aufrufer arbeitet dann NICHT weiter, kein stiller
    Rückfall auf die aktive Liste."""
    if name is None:
        return {"switched": False, "previous_active_name": None}, None

    previous_active_name = await _read_active_list_name(client)
    activation = await _activate_list_by_name(client, name, sleep=sleep)
    if not activation.get("ok"):
        return None, activation
    switched = bool(activation["data"]["switched"])
    return {"switched": switched, "previous_active_name": previous_active_name if switched else None}, None


async def _restore_previous_list(client, context: dict, *, sleep: _Sleep = None) -> bool:
    """Stellt im `finally` die vor dem Wechsel aktive Liste wieder her --
    no-op (liefert `True`), wenn `_resolve_named_list()` gar nicht
    gewechselt hat. Best-effort wie `restored` bei
    `tv_data_get_symbol_quote_by_chart_switch` (`tools/data_quote.py`): ein
    Fehlschlag hier lässt die eigentliche
    Antwort des Aufrufers stehen (kein `except`, das den Arbeitsschritt
    verschluckt) -- der Rückgabewert geht an `_apply_restore_outcome()`,
    die ihn ins Ergebnis einträgt."""
    if not context.get("switched") or not context.get("previous_active_name"):
        return True
    restored = await _activate_list_by_name(client, context["previous_active_name"], sleep=sleep)
    return bool(restored.get("ok"))


def _apply_restore_outcome(result: dict, context: dict, restored_ok: bool) -> dict:
    """Trägt das Ergebnis von `_restore_previous_list()` in ein bereits
    fertiges Kontrakt-Ergebnis ein -- no-op (liefert `result` unverändert),
    wenn `_resolve_named_list()` gar nicht gewechselt hat, damit ein Aufruf
    ohne `name` sich nicht ändert.

    Mit Wechsel bekommt `data` das Feld `previous_list_restored`. Scheitert
    die Rückstellung, bleibt die BENANNTE Liste aktiv, obwohl der Aufrufer
    nur mit `name` auf ihr arbeiten wollte -- das betrifft den NÄCHSTEN
    Aufruf (der ohne `name` dann eine andere Liste trifft als der Nutzer für
    aktiv hält), nicht den gerade laufenden: `ok`/`status` des eigentlichen
    Arbeitsschritts bleiben unverändert, eine zusätzliche Warnung macht den
    Fehlschlag sichtbar, statt ihn nur im Datenfeld zu verstecken."""
    if not context.get("switched"):
        return result
    data = dict(result.get("data") or {})
    data["previous_list_restored"] = restored_ok
    warnings = list(result.get("warnings") or [])
    if not restored_ok:
        warnings.append(
            f"Vorher aktive Liste '{context.get('previous_active_name')}' nach dem Wechsel NICHT "
            "wiederhergestellt -- ein nachfolgender Aufruf ohne 'name' trifft möglicherweise die falsche Liste"
        )
    return build_result(
        result["ok"], result["status"], data=data, warnings=warnings, side_effects=result.get("side_effects", [])
    )
