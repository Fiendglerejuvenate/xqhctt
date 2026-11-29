# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_set_active_list` -- macht eine benannte, BESTEHENDE
Beobachtungsliste DAUERHAFT zur aktiven Liste, ohne sie am Ende
zurückzustellen.

Drei Fälle, sauber getrennt (gemessen über die tatsächlichen Aufrufe der
Bausteine `_resolve_named_list()`/`_restore_previous_list()`/
`_activate_list_by_name()` in `tools/watchlist_*.py`, nicht über die
Parameterliste des Schemas -- ein `name`-Parameter allein sagt nichts
darüber, ob ein Tool wechselt oder zurückstellt):
    - Genau VIER Tools (`tv_watchlist_add`/`get_active_list_symbols`/
      `remove_symbols`/`remove_all_symbols`) rufen `tools/watchlist_target.
      py`s `_resolve_named_list()` UND `_restore_previous_list()` -- sie
      wechseln kurz für ihre eigene Arbeit und stellen danach die vorher
      aktive Liste wieder her.
    - `tv_watchlist_new` legt eine NEUE Liste an und lässt sie aktiv --
      kein Zurückstellen, aber auch keine bestehende Liste aktiviert.
    - `tv_watchlist_delete_entire_list` ruft KEINEN der drei Bausteine: sein
      Löschweg trifft die Zeilen-ID unabhängig vom Aktivzustand, es
      wechselt also gar nicht erst. Löscht der Aufrufer darüber die gerade
      aktive Liste, wählt TradingView selbst irgendeine andere (gemessen
      02.08.2026) -- genau daraus entsteht die Lücke, die dieses Tool hier
      schließt: eine BESTEHENDE Liste gezielt und dauerhaft zu aktivieren.

Ruft deshalb direkt den Baustein, den `_resolve_named_list()` selbst
benutzt -- `_activate_list_by_name()` (`tools/watchlist_target.py`) --, aber
OHNE das anschließende `_restore_previous_list()`. Kein zweiter Nachbau der
Aktivierungsmechanik.

Die vorher aktive Liste wird VOR dem Aktivieren gemessen
(`_read_active_list_name()`, `tools/watchlist_read.py`), nicht aus dem
Aktivierungsergebnis abgeleitet -- das kennt nur den Namen, den es aktiviert
hat, nicht, was vorher galt. `_activate_list_by_name()` liefert außerdem
`switched` bereits selbst gemessen (kein Klick, wenn die Zielliste schon
aktiv war) -- dieser Wert wird unverändert durchgereicht, nicht neu
angenommen.

`_activate_list_by_name()` meldet eine unbekannte Liste als
`watchlist_not_found` (ihr eigener, interner Sprachgebrauch, geteilt mit
`tv_watchlist_delete_entire_list`). Nach außen heißt derselbe Fall hier
`list_not_found` -- der Name dieses Tools spricht durchgehend von "Liste",
nicht von "Watchlist"."""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .watchlist_read import _BROWSER_PARAMS, _read_active_list_name
from .watchlist_target import _activate_list_by_name

_Sleep = Optional[Callable[[float], Awaitable[None]]]


@tool(
    name="tv_watchlist_set_active_list",
    description=(
        "Macht eine benannte, BESTEHENDE Beobachtungsliste zur aktiven "
        "Liste -- DAUERHAFT: es stellt am Ende NICHTS zurück, anders als "
        "die vier 'name'-Tools der Gruppe, die kurz wechseln und "
        "zurückstellen (tv_watchlist_new legt dagegen eine NEUE Liste an "
        "und lässt sie aktiv, tv_watchlist_delete_entire_list wechselt gar "
        "nicht erst). Die vorher aktive Liste steht gemessen in "
        "data.previous_list. War die benannte Liste bereits aktiv, ist "
        "das ein gemessener No-op (data.switched: false), keine "
        "Erfolgsbehauptung. Eine unbekannte Liste ist ok:false/"
        "list_not_found, kein stiller Erfolg."
    ),
    side_effects="macht die benannte Beobachtungsliste dauerhaft zur aktiven Liste -- kein Zurückstellen",
    smoke=SmokeCall(params={"name": "NICHT_VORHANDENE_LISTE_XYZ123"}),
    returns="Kontrakt-Ergebnis; data trägt name, previous_list, switched",
    params=(
        Param("name", str, required=True, description="Zu aktivierende Liste"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_set_active_list(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    previous_list = await _read_active_list_name(client)

    activation = await _activate_list_by_name(client, name, sleep=sleep)
    if not activation.get("ok"):
        status = activation.get("status", "activate_failed")
        if status == "watchlist_not_found":
            status = "list_not_found"
        return build_result(False, status, data={"name": name})

    switched = bool(activation["data"]["switched"])
    return build_result(
        True,
        "ok",
        data={"name": name, "previous_list": previous_list, "switched": switched},
        side_effects=["watchlist_aktiviert"] if switched else [],
    )
