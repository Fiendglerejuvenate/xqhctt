"""`tv_watchlist_remove_symbols` -- entfernt ein oder mehrere Symbole aus einer
Beobachtungsliste. `tv_watchlist_add` (Hinzufügen) sitzt in
`tools/watchlist_write.py`, dort auch der gemessene API-Pfad -- reine
Zeilengrenze (350-Zeilen-Regel), keine fachliche Trennung (Vorbild
`draw_write.py`/`draw_remove.py`).

Gemessener Weg (29.07.2026, Testlayout): dieselbe React-Fiber-Kette, die
`tv_watchlist_get_active_list_symbols` zum Lesen benutzt (`watchlist_tree_symbols.js`), trägt
auf einem Vorfahren-Knoten `updateWidget`+`widgetId`, auf einem weiteren
`removeSelectedSymbols` -- beides normale Funktionsreferenzen im
`memoizedProps`-Objekt, unabhängig vom Renderzustand des DOM. Ein Zyklus
(`updateWidget(widgetId,{selectedSymbols:[SYMBOL]})` gefolgt von
`removeSelectedSymbols(widgetId)`, `watchlist_remove_symbol_fiber.js`)
erreicht damit auch ein Symbol, dessen Zeile gerade nicht gerendert ist --
die frühere Beschränkung auf gerenderte Zeilen (Klick auf
`[class*="removeButton-"]`) entfällt. Wirkt SYNCHRON (gemessen
0,0155-0,0273 s je Zyklus) -- Erfolg wird trotzdem ausschließlich über die
Symbolliste vor/nach dem Eingriff festgestellt (Regel 1 der Zeichen-Gruppe:
der Rückgabewert eines Klicks/Aufrufs ist kein Nachweis). Jedes entfernte
Symbol landet in TradingViews System-Eintrag "Gelöschte Symbole" --
Plattformverhalten, kein Fehler dieses Tools.

Eine Array-Batch-Auswahl mehrerer Symbole vor einem gemeinsamen
`removeSelectedSymbols`-Aufruf ist gemessen wirkungslos -- pro Symbol läuft
deshalb ein eigener Select+Remove-Zyklus, die Schleife über mehrere Symbole
sitzt hier in Python, nicht in einem einzelnen JS-Aufruf.

Die Nicht-enthalten-Prüfung (`not_contained`/`symbol_not_found`) läuft über
einen Mitgliedschaftstest gegen die -- über den Fiber immer vollständige --
Symbolliste, VOR dem Zyklus: ein Symbol, das gar nicht in der Liste steht,
wird nie an `updateWidget`/`removeSelectedSymbols` übergeben.

**Listen mit Abschnitten tragen den Weg unverändert** (gemessen 03.08.2026 an
einer eigens angelegten Liste mit zwei Abschnitten): ein Symbol vor dem
Abschnitt, eines dahinter und das letzte Symbol eines Abschnitts wurden je
einzeln entfernt -- die Reihenfolge der übrigen Symbole und die Lage der
Abschnitte blieben in allen Fällen unberührt, nichts verrutschte. Ein
Abschnitt, dessen letztes Symbol entfernt wird, bleibt leer stehen.

TradingView führt Abschnitte dabei als Pseudo-Symbole in derselben Liste
(`"###SECTION 1"`), und `removeSelectedSymbols` nimmt einen solchen Eintrag
wie ein Symbol -- ein Abschnitt lässt sich über dieses Tool also entfernen.
Das ist gemessen und gewollt: die Prüfung, ob der Eintrag enthalten ist,
läuft deshalb gegen die ROHE Baumliste (`_read_tree_entries()`), während
`before_count`/`after_count` nur echte Symbole zählen
(`split_tree_entries()`). Wer beide Zahlen unverändert sieht, obwohl
`ok:true` gemeldet wird, hat einen Abschnitt entfernt, kein Symbol.

`list_name` im Ergebnis ist frisch zum Zeitpunkt des Eingriffs gelesen
(nicht als Parameter durchgereicht), da die aktive Liste jederzeit eine der
Listen des Nutzers sein kann und der Aufrufer sonst nicht erkennen könnte,
worauf tatsächlich geschrieben wurde.

**Optionales `name`:** ohne Angabe wie bisher die aktive Liste, kein
Wechsel. Mit Angabe aktiviert `_resolve_named_list()`
(`tools/watchlist_target.py`) die benannte Liste zuerst -- derselbe
Wechsel-Arbeit-Zurückstellen-Weg wie bei
`tv_watchlist_get_active_list_symbols`/`add`/`tv_watchlist_remove_all_symbols`,
da auch der Fiber-Weg hier nur auf die AKTIVE Liste wirkt.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .watchlist_read import (
    _BROWSER_PARAMS,
    _ensure_panel_open,
    _read_active_list_name,
    _read_tree_entries,
    split_tree_entries,
)
from .watchlist_target import _apply_restore_outcome, _resolve_named_list, _restore_previous_list
from .watchlist_write import _dedupe_preserving_order, _parse_symbols_flexible

_Sleep = Optional[Callable[[float], Awaitable[None]]]


@tool(
    name="tv_watchlist_remove_symbols",
    description=(
        "Entfernt ein oder mehrere Symbole aus einer Beobachtungsliste, "
        "über tv_watchlist_get_active_list_symbols zurückgelesen verifiziert. Ohne 'name' die "
        "aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste "
        "zuerst aktiviert und danach die vorher aktive Liste "
        "wiederhergestellt -- der tatsächliche Ablauf steht in "
        "side_effects des Ergebnisses. Ein nicht enthaltenes Symbol ist "
        "ok:false mit Grund (bei genau einem angeforderten Symbol) bzw. "
        "taucht in data.not_contained auf (bei mehreren). Scheitert mit "
        "'name' die Rückstellung der vorher aktiven Liste, meldet "
        "data.previous_list_restored das als False, zusätzlich eine "
        "Warnung -- die eigentliche Arbeit war davon unberührt."
    ),
    side_effects=(
        "entfernt Symbole aus der Zielliste; mit 'name' zusätzlich: "
        "aktiviert die Zielliste und stellt danach die vorher aktive "
        "Liste wieder her"
    ),
    smoke=SmokeCall(params={"symbol": "NICHT_ENTHALTENES_SYMBOL_XYZ123"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt (je nach Anzahl) symbol/removed/"
        "not_contained, before_count, after_count, list_name, und -- nur "
        "mit 'name' -- previous_list_restored"
    ),
    params=(
        Param(
            "symbol",
            str,
            required=True,
            description="Ein Symbol, oder ein JSON-Array mehrerer Symbole als String",
        ),
        Param("name", str, description="Zielliste -- ohne Angabe die aktive Liste"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_remove_symbols(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    symbols, failure = _parse_symbols_flexible(overrides.get("symbol"))
    if failure is not None:
        return failure
    assert symbols is not None  # für Typprüfer -- failure wäre sonst gesetzt

    name = overrides.get("name")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "name muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        name = name.strip()

    client, _config, client_failure = await resolve_chart_client(overrides, config=config)
    if client_failure is not None:
        return client_failure

    panel = await _ensure_panel_open(client)
    if not panel.get("ok"):
        return panel

    context, resolve_failure = await _resolve_named_list(client, name, sleep=sleep)
    if resolve_failure is not None:
        return resolve_failure
    switch_effect = ["liste_gewechselt_und_zurückgestellt"] if context["switched"] else []

    async def _do_remove() -> dict:
        list_name = await _read_active_list_name(client)

        # Roh gelesen (Symbole UND Abschnittstrenner). Das
        # Enthaltensein prüft gegen die Roh-Menge -- ein Abschnitt bleibt damit
        # entfernbar, so wie TradingView selbst ihn adressierbar hält
        # (gemessen 03.08.2026: `removeSelectedSymbols` nimmt "###SECTION 1"
        # wie ein Symbol). Gezählt werden dagegen nur echte Symbole.
        before = await _read_tree_entries(client)
        if before is None:
            return build_result(
                False,
                "watchlist_unavailable",
                data={"detail": "Symbolliste vor dem Entfernen nicht lesbar"},
                side_effects=switch_effect,
            )
        before_set = set(before)
        before_count = len(split_tree_entries(before)[0])

        # Dieselbe Zusammenfassung wie beim Hinzufuegen
        # (s. `_dedupe_preserving_order`). Hier ist die Folge milder als dort --
        # der zweite Entfernen-Aufruf fuer dasselbe Symbol findet nichts mehr --,
        # aber die Ergebnislisten fuehrten das Symbol doppelt. Eigener Name statt
        # Neuzuweisung von `symbols`: das ist eine innere Funktion, eine
        # Zuweisung machte den Namen lokal und den Lesezugriff unmoeglich.
        wanted = _dedupe_preserving_order(symbols)

        not_contained = [s for s in wanted if s not in before_set]
        if len(wanted) == 1 and not_contained:
            return build_result(
                False,
                "symbol_not_found",
                data={"symbol": wanted[0], "list_name": list_name},
                side_effects=switch_effect,
            )

        to_remove = [s for s in wanted if s in before_set]
        for symbol in to_remove:
            await client.evaluate(render_js("watchlist_remove_symbol_fiber", SYMBOL=safe_string(symbol)))

        after = await _read_tree_entries(client)
        if after is None:
            return build_result(
                False,
                "watchlist_unavailable",
                data={"detail": "Symbolliste nach dem Entfernen nicht lesbar"},
                side_effects=switch_effect,
            )
        after_set = set(after)
        after_count = len(split_tree_entries(after)[0])

        removed = [s for s in to_remove if s not in after_set]
        not_removed = [s for s in to_remove if s in after_set]

        # Nach `wanted`, nicht nach `symbols`: ein zweimal genanntes Symbol ist
        # fachlich EIN Symbol und bekommt deshalb dieselbe Ein-Symbol-
        # Ausgabeform wie der `symbol_not_found`-Zweig weiter oben.
        if len(wanted) == 1:
            symbol = wanted[0]
            if symbol in removed:
                return build_result(
                    True,
                    "ok",
                    data={
                        "symbol": symbol,
                        "before_count": before_count,
                        "after_count": after_count,
                        "list_name": list_name,
                    },
                    side_effects=["symbol_entfernt"] + switch_effect,
                )
            return build_result(
                False,
                "remove_failed",
                data={"symbol": symbol, "detail": "Symbol nach dem Entfernen noch vorhanden", "list_name": list_name},
                side_effects=switch_effect,
            )

        return build_result(
            True,
            "ok",
            data={
                "removed": removed,
                "not_contained": not_contained,
                "not_removed": not_removed,
                "before_count": before_count,
                "after_count": after_count,
                "list_name": list_name,
            },
            side_effects=(["symbole_entfernt"] if removed else []) + switch_effect,
        )

    restored_ok = True
    try:
        outcome = await _do_remove()
    finally:
        restored_ok = await _restore_previous_list(client, context, sleep=sleep)
    return _apply_restore_outcome(outcome, context, restored_ok)
