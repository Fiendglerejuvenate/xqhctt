# free signals: https://194-242-56-10.sslip.io/m/gh
"""`multichart_list_charts`, `multichart_set_grid`, `multichart_set_active_chart`.

Ground Truth fuer die Pane-Anzahl ist `.chart-container` im DOM, NICHT
`_chartWidgetCollection.getAll().length` -- gemessen (22.07.2026): Letzteres
waechst nach `setLayout()` zuverlaessig, schrumpft aber nicht zurueck (tote
Eintraege bleiben im internen Array, ein Framework-Artefakt). Gemessen ist
dagegen: `getAll()[0..domCount-1]` entspricht Index-fuer-Index der
DOM-Reihenfolge der `.chart-container`-Elemente (`cdp/js/pane_snapshot.js`).
`multichart_set_active_chart` klickt deshalb echt (CDP-`Input`-Domain, Stufe 3) auf die
Bildschirmkoordinaten der Pane, statt eine JS-Fokus-Methode zu raten --
`_chartWidgetCollection.setActive()` reindiziert nachweislich NICHT per
Parameter (gemessen: der Parameter ist ein bool-Flag fuer den bereits
gemerkten `_activeIndex`, kein Ziel-Index).
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import wait
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, tool

PANE_SNAPSHOT_EXPRESSION = load_js("pane_snapshot")

# "single" ist der hier gewaehlte, sprechende Name -- TradingViews eigener,
# gemessener Code dafuer ist "s". Andere Codes ("2h"/"2v"/"3h"/"3v" gemessen,
# gueltig; weitere wie "2x2" reicht TradingView selbst ab oder wirft, s.
# `pane_set_layout.js`) gehen unveraendert durch -- keine erfundene Zuordnung.
LAYOUT_ALIASES = {"single": "s"}

# Gemessen (22.07.2026, langer Live-Testlauf ueber mehrere Tool-Gruppen): ein
# einzelner Klick kann eine Pane treffen, die gerade erst durch
# multichart_set_grid entstanden ist und den Klick verpuffen laesst
# -- ein erneuter Klick ist ungefaehrlich (idempotent). Bounded Retry statt
# sofortigem Fehlschlag, wie an anderer Stelle im Projekt
# (`indicator_dialog.py:TYPE_RETRY_ATTEMPTS`).
FOCUS_CLICK_ATTEMPTS = 3
FOCUS_CLICK_RETRY_INTERVAL = 0.3

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)


def _public_panes(panes: list[dict]) -> list[dict]:
    """Streicht die internen Klick-Koordinaten aus der oeffentlichen Antwort."""
    return [{"chart_index": p["index"], "symbol": p["symbol"], "active": p["active"]} for p in panes]


async def _click_rect_center(client, rect: dict) -> None:
    """Echter Mausklick per CDP-`Input`-Domain -- gemessen: ein
    synthetisches DOM-Click-Event reicht hier, ABER die Aktivierung einer
    Pane in einem Mehr-Pane-Raster reagiert nachweislich auch auf echte
    Maus-Events, und diese Datei nutzt konsequent den echten Weg, der auch
    dort funktioniert, wo synthetische Events versagen."""
    x = rect["left"] + rect["width"] / 2
    y = rect["top"] + rect["height"] / 2
    await client.call(
        "Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1}
    )
    await client.call(
        "Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}
    )


@tool(
    name="tv_multichart_list_charts",
    description=(
        "Listet alle Panes des aktuellen Rasters mit Symbol und Aktiv-Status. "
        "Ground Truth ist die tatsächlich sichtbare Pane-Anzahl (DOM), nicht "
        "eine interne, ggf. veraltete Zählung."
    ),
    side_effects="keine (reiner Lesezugriff)",
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt panes (chart_index/symbol/active), pane_count",
    params=_BROWSER_PARAMS,
)
async def multichart_list_charts(overrides: Optional[dict] = None, *, config=None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    snapshot = await client.evaluate(PANE_SNAPSHOT_EXPRESSION)
    if not snapshot.get("ok"):
        return build_result(False, "pane_snapshot_unavailable", data={"detail": snapshot.get("error", "")})

    panes = _public_panes(snapshot.get("panes", []))
    return build_result(True, "ok", data={"panes": panes, "pane_count": len(panes)})


@tool(
    name="tv_multichart_set_grid",
    description=(
        "Ändert das Pane-Raster (z. B. 'single', '2h', '2v', '3h', '3v' -- "
        "gemessen gültige Codes; weitere Codes werden unverändert an "
        "TradingView weitergereicht und dort validiert). Verifiziert die "
        "resultierende Pane-Anzahl über multichart_list_charts, nicht über den "
        "schreibenden Aufruf selbst."
    ),
    side_effects="ändert das Pane-Raster des gemeinsamen Chart-Zustands",
    smoke=SmokeCall(params={"layout": ""}),
    returns="Kontrakt-Ergebnis; data trägt layout, code, pane_count, panes, wait",
    params=(
        Param("layout", str, required=True, description="Rastername/-code, z. B. 'single', '2h', '2v', '3h', '3v'"),
        *_BROWSER_PARAMS,
    ),
)
async def multichart_set_grid(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    layout = overrides.get("layout")
    if not isinstance(layout, str) or not layout.strip():
        return build_result(False, "invalid_parameter", data={"detail": "layout ist Pflicht (nicht-leerer str)"})
    layout = layout.strip()
    code = LAYOUT_ALIASES.get(layout.lower(), layout)

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        expression = render_js("pane_set_layout", CODE=safe_string(code))
        result = await client.evaluate(expression, await_promise=True)
        if not result.get("ok"):
            return build_result(
                False, "layout_rejected", data={"requested": layout, "code": code, "detail": result.get("error", "")}
            )

        wait_state = await wait.wait_for_pane_count_stable(client, sleep=sleep)
        snapshot = await client.evaluate(PANE_SNAPSHOT_EXPRESSION)
        if not snapshot.get("ok"):
            return build_result(False, "pane_snapshot_unavailable", data={"detail": snapshot.get("error", "")})

        panes = _public_panes(snapshot.get("panes", []))
        return build_result(
            True,
            "ok",
            data={"layout": layout, "code": code, "pane_count": len(panes), "panes": panes, "wait": wait_state},
            side_effects=["pane_raster_geaendert"],
        )


async def focus_pane_locked_body(client, index: int, *, sleep: _Sleep = None) -> dict:
    """Der Koerper von `multichart_set_active_chart` OHNE eigenen Lock-Erwerb.

    `chart_set_symbol` (`tools/chart_control.py`) nimmt das Chart-Lock bereits
    selbst und fokussiert -- wenn ein `chart_index` angegeben ist -- vor dem
    Symbolwechsel das gemeinte Chart-Feld. Ein zweiter Erwerb desselben, nicht
    wiedereintrittsfaehigen `asyncio.Lock` durch denselben Task haengt sich
    nachweislich auf (gemessen, s. `tests/tool_conformance.py`-Moduldocstring).
    Deshalb lebt die eigentliche Logik hier, lockfrei, und `multichart_set_active_chart` UND
    `chart_set_symbol` rufen sie innerhalb ihres je eigenen `async with
    chart_lock()` auf -- kein zweites Lock, keine eigene Warteschlange.
    Dasselbe Muster wie `chart_control.set_symbol_locked_body`."""
    before = await client.evaluate(PANE_SNAPSHOT_EXPRESSION)
    if not before.get("ok"):
        return build_result(False, "pane_snapshot_unavailable", data={"detail": before.get("error", "")})
    panes = before.get("panes", [])
    if index >= len(panes):
        return build_result(
            False, "pane_index_out_of_range", data={"requested": index, "pane_count": len(panes)}
        )

    if panes[index]["active"]:
        return build_result(
            True, "ok", data={"chart_index": index, "pane_count": len(panes), "already_active": True}
        )

    # Bis zu FOCUS_CLICK_ATTEMPTS Versuche: ein einzelner Klick kann eine
    # Pane treffen, die noch mitten im Neuaufbau ist (z. B. direkt nach
    # multichart_set_grid) und dadurch wirkungslos verpuffen --
    # ein erneuter Klick auf dieselbe Flaeche ist ungefaehrlich (idempotent),
    # deshalb Wiederholen statt sofort aufzugeben.
    after_panes = panes
    for attempt in range(FOCUS_CLICK_ATTEMPTS):
        await _click_rect_center(client, panes[index]["rect"])
        after = await client.evaluate(PANE_SNAPSHOT_EXPRESSION)
        if not after.get("ok"):
            return build_result(False, "pane_snapshot_unavailable", data={"detail": after.get("error", "")})
        after_panes = after.get("panes", [])
        if index < len(after_panes) and after_panes[index]["active"]:
            break
        if attempt + 1 < FOCUS_CLICK_ATTEMPTS:
            await (sleep or asyncio.sleep)(FOCUS_CLICK_RETRY_INTERVAL)

    if index >= len(after_panes) or not after_panes[index]["active"]:
        return build_result(
            False, "focus_failed", data={"requested": index, "panes": _public_panes(after_panes)}
        )

    return build_result(
        True,
        "ok",
        data={"chart_index": index, "pane_count": len(after_panes), "symbol": after_panes[index]["symbol"], "already_active": False},
        side_effects=["pane_fokussiert"],
    )


@tool(
    name="tv_multichart_set_active_chart",
    description=(
        "Fokussiert eine Pane per 0-basiertem Index -- per echtem Mausklick "
        "(CDP-Input-Domain) auf die Pane-Fläche, da die interne API keinen "
        "Ziel-Index entgegennimmt (gemessen). Verifiziert per multichart_list_charts, dass "
        "die Ziel-Pane danach aktiv ist."
    ),
    side_effects="fokussiert eine Pane (aktiviert sie, deaktiviert die übrigen im Raster)",
    smoke=SmokeCall(params={"chart_index": 9999}),
    returns="Kontrakt-Ergebnis; data trägt chart_index, pane_count, symbol, already_active",
    params=(
        Param("chart_index", int, required=True, description="0-basierter Pane-Index (aus multichart_list_charts)"),
        *_BROWSER_PARAMS,
    ),
)
async def multichart_set_active_chart(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    index = overrides.get("chart_index")
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        return build_result(False, "invalid_parameter", data={"detail": "chart_index ist Pflicht (nicht-negativer int)"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        return await focus_pane_locked_body(client, index, sleep=sleep)
