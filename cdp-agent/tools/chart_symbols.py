# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`symbol_info`, `symbol_search`.

Beide sind reine Lesezugriffe -- kein Chart-Lock noetig (nur
zustandsveraendernde Tools nehmen das Lock). `symbol_search` fragt
`window.TradingViewApi.searchSymbols()` im Seitenkontext ab (kein eigener
API-Client gegen TradingView-Server, Projekt-Grundsatz) und ist damit
unabhaengig vom aktuell geladenen Symbol.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import Field, FieldSpec
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool

SYMBOL_INFO_EXPRESSION = load_js("chart_symbol_info")

# Feldauswahl --
# ausschliesslich `tv_symbol_search`, `tv_chart_symbol_info` bleibt aussen vor
# (eigenes Tool, nicht Teil dieses Zuschnitts). Keine Diagnosefelder: alle
# Angaben beantworten die Suchfrage selbst, keine beschreibt den Vorgang.
# `query`/`type_filter` stehen bewusst im Standard-Set, obwohl sie nur den
# eigenen Aufrufparameter spiegeln -- billige Echo-Felder, kein Grund zum
# Abwaehlen.
SYMBOL_SEARCH_FIELDS = FieldSpec(
    fields=(
        Field("query", standard=True),
        Field("type_filter", standard=True),
        Field("symbol", standard=True, in_list="results"),
        Field("description", standard=True, in_list="results"),
        Field("exchange", standard=True, in_list="results"),
        Field("type", in_list="results"),
        Field("full_name", in_list="results"),
        Field("count", standard=True),
        Field("symbols_remaining", standard=True),
    ),
)


async def _symbol_info_result(client, chart_index: Optional[int] = None) -> dict:
    """Liest die Symbol-Metadaten und formt das Kontrakt-Ergebnis.

    `chart_index` steht nur dann im `data`-Teil, wenn er angegeben war -- das
    Ergebnis nennt damit das Chart-Feld, auf das es sich bezieht (wie
    `chart_range._visible_range_result`)."""
    extra = {} if chart_index is None else {"chart_index": chart_index}
    result = await client.evaluate(SYMBOL_INFO_EXPRESSION)
    if not result.get("ok"):
        reason = result.get("reason", "unknown")
        return build_result(False, reason, data={"detail": result.get("error", ""), **extra})

    return build_result(
        True,
        "ok",
        data={
            "symbol": result.get("symbol"),
            "full_name": result.get("full_name"),
            "exchange": result.get("exchange"),
            "description": result.get("description"),
            "type": result.get("type"),
            "pro_name": result.get("pro_name"),
            "typespecs": result.get("typespecs", []),
            "resolution": result.get("resolution"),
            "chart_type": result.get("chart_type"),
            **extra,
        },
    )


@tool(
    # Umbenannt von `tv_symbol_info` -- der Bereich ist der Chart,
    # nicht ein eigener Symbol-Bereich: das Tool liest ausschließlich das
    # Symbol eines Chart-Feldes, kein beliebiges.
    name="tv_chart_symbol_info",
    description=(
        "Liest Metadaten zum Symbol des Charts: Börse, Typ, Beschreibung, "
        "voller Name. Meldet ok:false mit Grund 'symbol_not_resolved', wenn das "
        "aktuelle Symbol nicht auflösbar ist (z. B. nach einem gescheiterten "
        "chart_set_symbol, den der Nutzer trotzdem sehen will). Bei mehreren "
        "Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei "
        "multichart_list_charts/multichart_set_active_chart): das Feld wird dafür zuerst fokussiert. Ohne "
        "chart_index wird das aktive Feld gelesen."
    ),
    side_effects=(
        "ohne chart_index keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready "
        "höchstens Browser/Chartseite her); mit chart_index wird zusätzlich das "
        "gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt symbol, full_name, exchange, description, "
        "type, pro_name, typespecs, resolution, chart_type (mit chart_index "
        "zusätzlich chart_index)"
    ),
    params=(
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
async def symbol_info(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Lock, kein Fokuswechsel, kein Pane-Snapshot.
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

    if chart_index is None:
        return await _symbol_info_result(client)

    async with chart_lock():
        # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
        # genommen und nicht wiedereintrittsfaehig.
        focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
        if not focus["ok"]:
            # Kein Rueckfall auf das aktive Feld: sonst gehoerten die gelesenen
            # Metadaten zu einem anderen Chart-Feld als dem gemeinten.
            return build_result(
                False,
                focus["status"],
                data={**focus["data"], "chart_index": chart_index},
                warnings=focus["warnings"],
            )
        focused = not focus["data"].get("already_active", False)
        result = await _symbol_info_result(client, chart_index)

    if focused:
        # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch dann
        # verschoben, wenn das Lesen danach fehlschlug.
        result["side_effects"].append("pane_fokussiert")
    return result


@tool(
    name="tv_symbol_search",
    description=(
        "Sucht Symbole per Stichwort über TradingViews interne Suche (z. B. "
        "'AAPL', 'crude oil', 'ES'). 'type_filter' schränkt optional auf einen "
        "Symboltyp ein (z. B. 'stock', 'futures', 'crypto', 'forex'). Liefert "
        "bis zu 15 Treffer; ein leeres Ergebnis (count:0) bedeutet kein Treffer, "
        "kein Fehler. Liefert ohne weitere Angabe je Treffer symbol, "
        "description, exchange, dazu query, type_filter, count und "
        "symbols_remaining; type und full_name kommen je Treffer nur auf "
        "Anforderung (fields, z. B. ['+full_name'])."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={"query": "AAPL"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt query, type_filter, results "
        "(symbol/description/exchange/type/full_name), count, "
        "symbols_remaining. Standard-Set: query, type_filter, count, "
        "symbols_remaining, dazu je Treffer symbol/description/exchange. Nur "
        "auf Anforderung je Treffer: type, full_name. Diagnosefelder hat "
        "dieses Tool keine"
    ),
    params=(
        Param("query", str, required=True, description="Suchbegriff, z. B. 'AAPL' oder 'crude oil'"),
        Param("type_filter", str, description="Optionaler Symboltyp, z. B. 'stock', 'futures', 'crypto'"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=SYMBOL_SEARCH_FIELDS,
)
async def symbol_search(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    query = overrides.get("query")
    if not isinstance(query, str) or not query.strip():
        return build_result(False, "invalid_parameter", data={"detail": "query ist Pflicht (nicht-leerer str)"})
    type_filter = overrides.get("type_filter") or ""
    if not isinstance(type_filter, str):
        type_filter = str(type_filter)

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    expression = render_js(
        "chart_symbol_search", TEXT=safe_string(query.strip()), TYPE=safe_string(type_filter.strip())
    )
    result = await client.evaluate(expression, await_promise=True)
    if not result.get("ok"):
        reason = result.get("reason", "search_failed")
        return build_result(False, reason, data={"detail": result.get("error", "")})

    return build_result(
        True,
        "ok",
        data={
            "query": query,
            "type_filter": type_filter or None,
            "results": result.get("results", []),
            "count": result.get("count", 0),
            "symbols_remaining": result.get("symbols_remaining"),
        },
    )
