# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`chart_set_symbol`, `chart_set_timeframe`, `chart_set_candle_type`.

Alle drei sind zustandsveraendernd: sie nehmen das Chart-Lock und warten
ueber `wait.wait_for_chart_ready()` auf Bereitschaft, statt feste
Wartezeiten zu benutzen. Verifikation folgt dem Altcode-Muster: vorher/
nachher ueber `chart_state.read_chart_state()` vergleichen, statt dem
schreibenden Aufruf zu glauben.

Gemessen (22.07.2026): weder
`setSymbol()` noch `setResolution()` noch `setChartType()` werfen bei einem
ungueltigen Wert -- TradingView nimmt ihn entweder klaglos aber wirkungslos
(Symbol/Resolution) oder klaglos und wirkungsVOLL, aber sinnlos (Chart-Typ 99)
entgegen. Jedes der drei Tools traegt deshalb seine eigene, am Verhalten
gemessene Erfolgspruefung.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp import wait
from cdp.js_loader import render_js
from cdp.sanitize import require_finite, safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool

# Chart-Typen wie im Altprojekt gemessen/uebernommen (`core/chart.js`) --
# TradingView validiert den Zahlenbereich selbst nicht (gemessen: setChartType(99)
# wird klaglos uebernommen), die Gueltigkeitspruefung liegt deshalb hier.
CHART_TYPES: dict[str, int] = {
    "bars": 0,
    "candles": 1,
    "line": 2,
    "area": 3,
    "renko": 4,
    "kagi": 5,
    "pointandfigure": 6,
    "linebreak": 7,
    "heikinashi": 8,
    "hollowcandles": 9,
}


def _resolve_chart_type(value: str) -> Optional[int]:
    """Name (case-/leerzeichen-unabhaengig) oder Zahl 0..9 -- sonst `None`."""
    key = value.strip().lower().replace(" ", "").replace("_", "")
    if key in CHART_TYPES:
        return CHART_TYPES[key]
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if 0 <= number <= 9:
        return number
    return None


def _canonicalize_resolution(value: str) -> str:
    """Bildet TradingViews eigene Kurzform-Normalisierung nach (gemessen 22.07.2026):
    ein reiner Buchstabe (D/W/M/S) bekommt den impliziten Faktor 1 vorangestellt
    ("W" -> "1W"), eine bereits mit einer Ziffer beginnende Aufloesung bleibt
    unveraendert ("60" bleibt "60", "1D" bleibt "1D"). Deckt die gemessenen
    Faelle ab, keine vollstaendige Grammatik aller TradingView-Aufloesungen --
    Abweichungen zeigen sich als `resolution_rejected`, nicht als falsches Gruen.
    """
    text = value.strip().upper()
    if text and not text[0].isdigit():
        return f"1{text}"
    return text


async def _restore_symbol(client, previous: str, *, sleep) -> None:
    """Stellt das vorherige Symbol wieder her -- kein stiller Chart in undefiniertem
    Zustand."""
    expression = render_js("chart_set_symbol", SYMBOL=safe_string(previous))
    await client.evaluate(expression)
    await wait.wait_for_chart_ready(client, sleep=sleep)


async def set_symbol_locked_body(
    client, symbol: str, *, sleep: Optional[Callable[[float], Awaitable[None]]]
) -> dict:
    """Der Koerper von `chart_set_symbol` OHNE eigenen Lock-Erwerb.

    `data_get_symbol_quote_by_chart_switch` (`tools/data_quote.py`) nimmt das
    Chart-Lock bereits selbst, bevor es das Symbol zum Lesen der Quote
    wechselt und wieder zurueckstellt (`data.js:370-450`) -- ein zweiter
    Erwerb desselben, nicht wieder-eintrittsfaehigen `asyncio.Lock` durch
    denselben Task haengt sich nachweislich auf (gemessen, s.
    `tests/tool_conformance.py`-Moduldocstring). Deshalb lebt die eigentliche
    Logik hier, lockfrei, und `chart_set_symbol` UND
    `data_get_symbol_quote_by_chart_switch` rufen sie innerhalb ihres je
    eigenen `async with chart_lock()` auf -- kein zweites Lock, keine eigene
    Warteschlange."""
    expression = render_js("chart_set_symbol", SYMBOL=safe_string(symbol))
    set_result = await client.evaluate(expression)
    if not set_result.get("ok"):
        return build_result(
            False,
            "set_symbol_failed",
            data={"detail": set_result.get("error") or set_result.get("reason", "")},
        )
    before = set_result.get("before")

    wait_state = await wait.wait_for_chart_ready(client, sleep=sleep)
    state = await read_chart_state(client)
    if not state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})

    resolved = bool(state.get("symbol_resolved")) and bool(state.get("bar_count"))
    if not resolved:
        await _restore_symbol(client, before, sleep=sleep)
        return build_result(
            False,
            "symbol_not_found",
            data={"requested": symbol, "restored_to": before, "bar_count": state.get("bar_count")},
            warnings=["Symbol nicht aufloesbar -- Chart auf das vorherige Symbol zurueckgestellt."],
        )

    return build_result(
        True,
        "ok",
        data={
            "symbol": state.get("symbol"),
            "requested": symbol,
            "before": before,
            "bar_count": state.get("bar_count"),
            "wait": wait_state,
        },
        side_effects=["symbol_gewechselt"],
    )


@tool(
    name="tv_chart_set_symbol",
    description=(
        "Wechselt das Ticker-Symbol auf dem Chart (z. B. 'AAPL', 'BINANCE:BTCUSDT', "
        "'ES1!'). Wartet auf Chart-Bereitschaft und liest den neuen Zustand über "
        "chart_get_state zurück. Ein nicht auflösbares Symbol wird erkannt "
        "(symbolExt()==null und keine Bars) und der Chart auf das vorherige Symbol "
        "zurückgestellt -- kein Chart in undefiniertem Zustand. Bei mehreren "
        "Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei "
        "multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann das Symbol "
        "gesetzt. Ohne chart_index trifft es das aktive Feld. Browser, Profil und "
        "Port kommen aus der Konfiguration; die optionalen Argumente haben Vorrang."
    ),
    side_effects=(
        "wechselt das Symbol des gemeinsamen Chart-Zustands; bei nicht "
        "auflösbarem Symbol wird auf das vorherige Symbol zurückgestellt; "
        "mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"symbol": "BINANCE:BTCUSDT"}),
    returns="Kontrakt-Ergebnis; data trägt symbol, requested, before, bar_count, wait (mit chart_index zusätzlich chart_index)",
    params=(
        Param("symbol", str, required=True, description="Ticker-Symbol, z. B. 'AAPL' oder 'BINANCE:BTCUSDT'"),
        Param(
            "chart_index",
            int,
            description="0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def chart_set_symbol(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    symbol = overrides.get("symbol")
    if not isinstance(symbol, str) or not symbol.strip():
        return build_result(False, "invalid_parameter", data={"detail": "symbol ist Pflicht (nicht-leerer str)"})
    symbol = symbol.strip()

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Fokuswechsel, kein zusaetzlicher Pane-Snapshot.
    chart_index = overrides.get("chart_index")
    if chart_index is not None and (
        not isinstance(chart_index, int) or isinstance(chart_index, bool) or chart_index < 0
    ):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "chart_index ist optional, muss aber ein nicht-negativer int sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        focused = False
        if chart_index is not None:
            # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
            # genommen und nicht wiedereintrittsfaehig.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                # Kein Symbolwechsel auf einem nicht erreichbaren Chart-Feld:
                # sonst traefe er das aktive Feld statt des gemeinten.
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "requested": symbol},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await set_symbol_locked_body(client, symbol, sleep=sleep)
        if chart_index is not None:
            # Das Ergebnis nennt das Chart-Feld, auf das es sich bezieht.
            result["data"]["chart_index"] = chart_index
        if focused:
            # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch
            # dann verschoben, wenn der Symbolwechsel danach fehlschlug.
            result["side_effects"].append("pane_fokussiert")
        return result


async def _set_timeframe_locked_body(
    client,
    timeframe: str,
    *,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Der Aufloesungswechsel ohne eigenes Lock -- der Aufrufer haelt es bereits.

    Ausgelagert, damit `chart_index` an genau einer Stelle ins Ergebnis kommt
    statt an jedem der vier Rueckgabepunkte einzeln."""
    expression = render_js("chart_set_timeframe", TIMEFRAME=safe_string(timeframe))
    set_result = await client.evaluate(expression)
    if not set_result.get("ok"):
        return build_result(
            False,
            "set_timeframe_failed",
            data={"detail": set_result.get("error") or set_result.get("reason", "")},
        )
    before = set_result.get("before")

    wait_state = await wait.wait_for_chart_ready(client, sleep=sleep)
    state = await read_chart_state(client)
    if not state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})

    accepted = state.get("resolution") == _canonicalize_resolution(timeframe)
    if not accepted:
        return build_result(
            False,
            "resolution_rejected",
            data={"requested": timeframe, "resolution": state.get("resolution"), "before": before},
            warnings=["Aufloesung wurde von TradingView nicht uebernommen -- Chart unveraendert."],
        )

    return build_result(
        True,
        "ok",
        data={
            "resolution": state.get("resolution"),
            "requested": timeframe,
            "before": before,
            "wait": wait_state,
        },
        side_effects=["timeframe_gewechselt"],
    )


@tool(
    name="tv_chart_set_timeframe",
    description=(
        "Wechselt die Chart-Auflösung/Timeframe (z. B. '1', '5', '15', '60', 'D', "
        "'W'). Wartet auf Chart-Bereitschaft und liest den neuen Zustand über "
        "chart_get_state zurück. Eine unbekannte Auflösung wird von TradingView "
        "klaglos ignoriert (gemessen) -- das Tool erkennt das an der unveränderten "
        "Auflösung und meldet ok:false statt Erfolg zu behaupten. Bei mehreren "
        "Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei "
        "multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann die "
        "Auflösung gesetzt. Ohne chart_index trifft es das aktive Feld."
    ),
    side_effects=(
        "wechselt die Auflösung des gemeinsamen Chart-Zustands; mit chart_index "
        "wird zusätzlich das gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"timeframe": "D"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt resolution, requested, before, wait "
        "(mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("timeframe", str, required=True, description="Auflösung, z. B. '1', '5', '60', 'D', 'W'"),
        Param(
            "chart_index",
            int,
            description="0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def chart_set_timeframe(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    timeframe = overrides.get("timeframe")
    if not isinstance(timeframe, str) or not timeframe.strip():
        return build_result(False, "invalid_parameter", data={"detail": "timeframe ist Pflicht (nicht-leerer str)"})
    timeframe = timeframe.strip()

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Fokuswechsel, kein zusaetzlicher Pane-Snapshot.
    chart_index = overrides.get("chart_index")
    if chart_index is not None and (
        not isinstance(chart_index, int) or isinstance(chart_index, bool) or chart_index < 0
    ):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "chart_index ist optional, muss aber ein nicht-negativer int sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        focused = False
        if chart_index is not None:
            # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
            # genommen und nicht wiedereintrittsfaehig.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                # Kein Aufloesungswechsel auf einem nicht erreichbaren
                # Chart-Feld: sonst traefe er das aktive statt des gemeinten.
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "requested": timeframe},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _set_timeframe_locked_body(client, timeframe, sleep=sleep)
        if chart_index is not None:
            # Das Ergebnis nennt das Chart-Feld, auf das es sich bezieht.
            result["data"]["chart_index"] = chart_index
        if focused:
            # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch
            # dann verschoben, wenn der Aufloesungswechsel danach fehlschlug.
            result["side_effects"].append("pane_fokussiert")
        return result


async def _set_candle_type_locked_body(
    client,
    chart_type: str,
    type_num: int,
    *,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Der Darstellungswechsel ohne eigenes Lock -- der Aufrufer haelt es bereits.

    Ausgelagert, damit `chart_index` an genau einer Stelle ins Ergebnis kommt
    statt an jedem der vier Rueckgabepunkte einzeln."""
    expression = render_js("chart_set_type", TYPE_NUM=str(type_num))
    set_result = await client.evaluate(expression)
    if not set_result.get("ok"):
        return build_result(
            False,
            "set_type_failed",
            data={"detail": set_result.get("error") or set_result.get("reason", "")},
        )
    before = set_result.get("before")

    wait_state = await wait.wait_for_chart_ready(client, sleep=sleep)
    state = await read_chart_state(client)
    if not state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})

    if state.get("chart_type") != type_num:
        return build_result(
            False,
            "chart_type_rejected",
            data={"requested": chart_type, "chart_type": state.get("chart_type"), "before": before},
        )

    return build_result(
        True,
        "ok",
        data={
            "chart_type": state.get("chart_type"),
            "requested": chart_type,
            "before": before,
            "wait": wait_state,
        },
        side_effects=["chart_typ_gewechselt"],
    )


@tool(
    name="tv_chart_set_candle_type",
    description=(
        "Wechselt die Chart-Darstellung: Bars(0), Candles(1), Line(2), Area(3), "
        "Renko(4), Kagi(5), PointAndFigure(6), LineBreak(7), HeikinAshi(8), "
        "HollowCandles(9) -- Name oder Zahl. Wartet auf Chart-Bereitschaft und "
        "liest den neuen Zustand über chart_get_state zurück. Bei mehreren "
        "Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei "
        "multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann die "
        "Darstellung gesetzt. Ohne chart_index trifft es das aktive Feld."
    ),
    side_effects=(
        "wechselt den Darstellungstyp des gemeinsamen Chart-Zustands; mit "
        "chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"chart_type": "HollowCandles"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt chart_type, type_num, before, wait "
        "(mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("chart_type", str, required=True, description="Name (z. B. 'Candles') oder Zahl 0..9"),
        Param(
            "chart_index",
            int,
            description="0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def chart_set_candle_type(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    chart_type = overrides.get("chart_type")
    if not isinstance(chart_type, str) or not chart_type.strip():
        return build_result(False, "invalid_parameter", data={"detail": "chart_type ist Pflicht (nicht-leerer str)"})

    type_num = _resolve_chart_type(chart_type)
    if type_num is None:
        return build_result(
            False,
            "invalid_chart_type",
            data={"requested": chart_type, "valid": sorted(CHART_TYPES.keys())},
            warnings=["Unbekannter Chart-Typ -- Name aus der Liste oder Zahl 0..9 verwenden."],
        )
    type_num = int(require_finite(type_num))

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Fokuswechsel, kein zusaetzlicher Pane-Snapshot.
    chart_index = overrides.get("chart_index")
    if chart_index is not None and (
        not isinstance(chart_index, int) or isinstance(chart_index, bool) or chart_index < 0
    ):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "chart_index ist optional, muss aber ein nicht-negativer int sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        focused = False
        if chart_index is not None:
            # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
            # genommen und nicht wiedereintrittsfaehig.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                # Kein Darstellungswechsel auf einem nicht erreichbaren
                # Chart-Feld: sonst traefe er das aktive statt des gemeinten.
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "requested": chart_type},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _set_candle_type_locked_body(client, chart_type, type_num, sleep=sleep)
        if chart_index is not None:
            # Das Ergebnis nennt das Chart-Feld, auf das es sich bezieht.
            result["data"]["chart_index"] = chart_index
        if focused:
            # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch
            # dann verschoben, wenn der Darstellungswechsel danach fehlschlug.
            result["side_effects"].append("pane_fokussiert")
        return result
