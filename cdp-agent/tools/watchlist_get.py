# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_get_active_list_symbols` -- liest die vollständige Symbolliste einer
Beobachtungsliste. Eigene Datei aus Zeilengründen (350-Zeilen-Regel), baut
auf `tools/watchlist_read.py` (Primitive) und `tools/watchlist_target.py`
(`name`-Wechsel-Arbeit-Zurückstellen-Muster) auf -- keine fachliche
Trennung.

**Es gibt keinen Objektweg.** `window.TradingViewApi` führt keine
Watchlist-Familie -- die Kandidaten (`_watchlistApiDeferredPromise`,
`_widgebarApi`) lösen zu `null` auf, auch nach explizitem Panel-Öffnen. Die
öffentliche Charting-Library-API (`widget.watchList()`) ist auf der
laufenden Web-Plattform nicht verdrahtet. Diese Tool-Gruppe läuft deshalb
vollständig über die Oberfläche -- Selektoren können mit jedem
TradingView-Update brechen.

**Preis und Änderung werden NICHT geliefert.** Sie liegen im Tree-DOM nur
als gerenderter, lokalisierter Anzeigestring vor (z. B. "65.348,01",
Änderung mit echtem Unicode-Minus U+2212) -- kein Roh-Attribut, anders als
die Volumen-Zelle (`data-value`). Ein geparster Anzeigestring gilt in diesem
Projekt als Verstoß gegen die Locale-Regel, nicht als Zusatznutzen.
`tv_data_get_symbol_quote_by_chart_switch` (`tools/data_quote.py`) liefert
dieselben Werte roh, aber nur je ein Symbol pro Aufruf (Chart-Lock, kein
Bulk-Read der ganzen Liste).

**Kein Chart-Lock.** Die Beobachtungsliste ändert weder Symbol noch
Auflösung noch Study-Sichtbarkeit des Charts -- dieselbe Begründung wie bei
`tools/ui_panel.py` und `tools/data_depth.py`.

Vollständige Symbolliste: `[data-name="tree"]` ist virtualisiert (nur rund
32 von 210 Zeilen gleichzeitig im DOM, gemessen 27.07.2026, Testlayout) --
der Lese-Weg läuft deshalb über React-Fiber (`watchlist_tree_symbols.js`,
`tools/watchlist_read.py`), nicht über den DOM. Zweimal gemessen: 210 von
210 Symbolen, bitidentisch.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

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

_Sleep = Optional[Callable[[float], Awaitable[None]]]


@tool(
    name="tv_watchlist_get_active_list_symbols",
    description=(
        "Liest alle Symbole einer Beobachtungsliste, voll qualifiziert "
        "(z. B. BINANCE:BTCUSDT) -- vollständig, nicht nur den virtualisiert "
        "gerenderten DOM-Ausschnitt. Abschnittstrenner der Liste stehen NICHT "
        "in symbols und zählen nicht in count; ihre Anzahl steht getrennt in "
        "sections (feldgleich mit tv_watchlist_list_all_lists). Ohne 'name' "
        "die aktive Liste, kein "
        "Wechsel. Mit 'name' wird die benannte Liste zuerst aktiviert und "
        "danach die vorher aktive Liste wiederhergestellt -- der "
        "tatsächliche Ablauf steht in side_effects des Ergebnisses. Eine "
        "leere Liste ist ok:true mit leerem Ergebnis. Nennt den Namen der "
        "gelesenen Liste (list_name). Liefert KEINE Preise/Änderungen "
        "(siehe tv_data_get_symbol_quote_by_chart_switch). Scheitert mit "
        "'name' die Rückstellung der "
        "vorher aktiven Liste, meldet data.previous_list_restored das als "
        "False, zusätzlich eine Warnung -- das Lesen selbst war davon "
        "unberührt."
    ),
    side_effects=(
        "öffnet bei Bedarf das Watchlist-Panel -- kein Chart-Zustand "
        "betroffen; mit 'name' zusätzlich: aktiviert die Zielliste und "
        "stellt danach die vorher aktive Liste wieder her"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt symbols (Liste voll qualifizierter "
        "Strings, ohne Abschnittstrenner), count, sections (Anzahl der "
        "Abschnitte), list_name, und -- nur mit 'name' -- "
        "previous_list_restored"
    ),
    params=(
        Param("name", str, description="Zielliste -- ohne Angabe die aktive Liste"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_get_active_list_symbols(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "name muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    panel = await _ensure_panel_open(client)
    if not panel.get("ok"):
        return panel

    context, resolve_failure = await _resolve_named_list(client, name, sleep=sleep)
    if resolve_failure is not None:
        return resolve_failure
    side_effects = ["liste_gewechselt_und_zurückgestellt"] if context["switched"] else []

    async def _do_get() -> dict:
        entries = await _read_tree_entries(client)
        if entries is None:
            return build_result(False, "watchlist_unavailable", data={"detail": "Symbolliste nicht lesbar"})
        # Abschnittstrenner sind keine Symbole -- getrennt ausweisen,
        # statt sie als Pseudo-Symbol "###SECTION 1" mitzuliefern und mitzuzählen
        symbols, sections = split_tree_entries(entries)
        list_name = await _read_active_list_name(client)
        return build_result(
            True,
            "ok",
            data={
                "symbols": symbols,
                "count": len(symbols),
                "sections": len(sections),
                "list_name": list_name,
            },
            side_effects=side_effects,
        )

    restored_ok = True
    try:
        outcome = await _do_get()
    finally:
        restored_ok = await _restore_previous_list(client, context, sleep=sleep)
    return _apply_restore_outcome(outcome, context, restored_ok)
