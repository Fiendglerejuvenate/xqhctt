# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_ui_get_panel_state` -- liest, welche der fuenf Panels offen sind.

Das lesende Gegenstueck zu `tools/ui_panel.py`. Ohne es muesste man
`tv_ui_open_panel` (ein schreibendes Tool) aufrufen, nur um zu erfahren, ob
ein Panel offen ist -- eine Messung, die den gemessenen Zustand veraendert.

**Kein eigener Messweg.** Alle vier Mechaniken liegen schon in
`tools/ui_panel.py` bzw. `tools/pine_common.py` und werden hier nur gelesen,
nicht nachgebaut:

- `pine-editor`: `pine_common.IS_OPEN_EXPRESSION` (lebendiger Monaco im DOM)
- `watchlist`/`alerts`: EIN Widgetbar-Lesevorgang fuer beide -- die rechte
  Leiste zeigt immer hoechstens eine Seite, `active_page` sagt welche
- `strategy-tester`: `bottomWidgetBar.isVisible()`; `available` daneben, weil
  "kein Strategie-Report auf dem Chart" etwas anderes ist als "Panel zu"
- `trading`: `.layout__area--tradingpanel` per `offsetWidth` (dasselbe
  `panel_open`, das der `close`-Zweig von `ui_panel.py` benutzt)

**Kein Chart-Lock**: rein lesend, und kein Panel beruehrt Symbol, Aufloesung
oder Study-Sichtbarkeit -- gleiche Begruendung wie in `tools/ui_panel.py`.

**Teilmessung ist kein Erfolg.** Verlangt ist der Zustand aller fuenf Panels.
Faellt ein Messweg aus (kein Widgetbar im DOM, keine `bottomWidgetBar`-API),
steht das Panel unter `unmeasured` mit seinem Grund und das Ergebnis ist
`ok:false` -- die uebrigen, tatsaechlich gemessenen Werte stehen trotzdem in
`panels`.
"""

from __future__ import annotations

from typing import Optional

from . import pine_common
from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .ui_panel import (
    _STRATEGY_TESTER_STATE_EXPRESSION,
    _TRADING_PROBE_EXPRESSION,
    _WIDGETBAR_STATE_EXPRESSION,
    PANELS,
)


async def _read_pine_editor(client, panels: dict, unmeasured: dict) -> None:
    state = await client.evaluate(pine_common.IS_OPEN_EXPRESSION)
    if not state.get("ok"):
        unmeasured["pine-editor"] = state.get("reason", "editor_state_unavailable")
        return
    panels["pine-editor"] = {"open": bool(state.get("open"))}


async def _read_widgetbar(client, panels: dict, unmeasured: dict) -> Optional[str]:
    """Ein Lesevorgang fuer beide Widgetbar-Panels. Liefert die aktive Seite
    (`watchlist`, `alerts`, `other` oder None bei geschlossener Leiste) --
    sie erklaert, warum beide Panels zu sein koennen, obwohl die Leiste
    offen ist."""
    state = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
    if not state.get("ok"):
        reason = state.get("reason", "widgetbar_unavailable")
        unmeasured["watchlist"] = reason
        unmeasured["alerts"] = reason
        return None
    bar_open = bool(state.get("open"))
    active_page = state.get("active_page")
    for panel in ("watchlist", "alerts"):
        panels[panel] = {"open": bar_open and active_page == panel}
    return active_page


async def _read_strategy_tester(client, panels: dict, unmeasured: dict) -> None:
    state = await client.evaluate(_STRATEGY_TESTER_STATE_EXPRESSION)
    if not state.get("ok"):
        unmeasured["strategy-tester"] = state.get("reason", "widget_bar_unavailable")
        return
    visible = state.get("visible")
    if visible is None:
        # `isVisible()` nicht lesbar -- kein Zustand behaupten.
        unmeasured["strategy-tester"] = "visibility_unreadable"
        return
    panels["strategy-tester"] = {"open": bool(visible), "available": bool(state.get("available"))}


async def _read_trading(client, panels: dict, unmeasured: dict) -> None:
    """`ui_panel_trading_probe.js` meldet grundsaetzlich `ok:false` mit
    `broker_connection_required` -- das ist die Aussage seines OEFFNEN-Zweigs,
    kein Lesefehler. Der Panel-Zustand selbst steht unabhaengig davon in
    `panel_open` (gemessen ueber `offsetWidth`)."""
    probe = await client.evaluate(_TRADING_PROBE_EXPRESSION)
    if "panel_open" not in probe:
        unmeasured["trading"] = probe.get("reason", "trading_panel_unavailable")
        return
    panels["trading"] = {"open": bool(probe.get("panel_open"))}


@tool(
    name="tv_ui_get_panel_state",
    description=(
        "Meldet für alle fünf Panels, ob sie offen sind: 'pine-editor', "
        "'watchlist', 'alerts', 'strategy-tester', 'trading'. Das lesende "
        "Gegenstück zu tv_ui_open_panel/tv_ui_close_panel -- ohne es müsste "
        "man ein schreibendes Tool aufrufen, nur um den Zustand zu erfahren. "
        "Rein lesend, verändert nichts. Zusätzlich: active_page sagt, "
        "welche Seite die rechte Leiste zeigt ('watchlist', 'alerts', "
        "'other' -- z. B. Details oder Nachrichten -- oder null bei "
        "geschlossener Leiste), und beim Strategie-Tester sagt available, "
        "ob überhaupt ein Strategie-Report auf dem Chart liegt (ohne einen "
        "gibt es nichts zu öffnen). "
        "GRENZE: fällt ein Messweg aus, steht das betroffene Panel unter "
        "unmeasured und das Ergebnis ist ok:false -- eine Teilmessung wird "
        "nicht als Erfolg gemeldet."
    ),
    side_effects="keine -- rein lesend, kein Panel und kein Chart-Zustand wird berührt",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt panels (je Panel open, beim "
        "Strategie-Tester zusätzlich available), active_page und "
        "unmeasured (Panel -> Grund, leer im Normalfall)"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def ui_get_panel_state(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    panels: dict = {}
    unmeasured: dict = {}

    await _read_pine_editor(client, panels, unmeasured)
    active_page = await _read_widgetbar(client, panels, unmeasured)
    await _read_strategy_tester(client, panels, unmeasured)
    await _read_trading(client, panels, unmeasured)

    data = {"panels": panels, "active_page": active_page, "unmeasured": unmeasured}
    if unmeasured:
        return build_result(
            False,
            "panel_state_incomplete",
            data={
                **data,
                "detail": f"nicht messbar: {', '.join(sorted(unmeasured))} (von {len(PANELS)} Panels)",
            },
        )
    return build_result(True, "ok", data=data)
