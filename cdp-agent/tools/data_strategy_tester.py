# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`data_get_strategy_results`, `data_get_strategy_trades`, `data_get_strategy_equity_curve`.

Alle drei bauen auf `tools/strategy_common.ensure_strategy_report_ready()`
auf (Strategie finden, sichtbar stellen falls noetig, Panel oeffnen,
`reportData()` abwarten) -- ein gemeinsamer Vorbereitungsschritt statt drei
Mal derselbe Ablauf (Simplicity First).

**Chart-Lock genommen**: das Vorbereiten kann eine Study sichtbar
stellen, das ist Chart-Zustand -- anders als `tools/ui_panel.py` (reines
UI-Chrome, kein Lock). Alle drei nehmen das Lock ueber den GANZEN Aufruf
(gleiches Muster wie `indicator_add.py`), nicht nur um den schreibenden Teil.

**Nebenwirkungen stehen IMMER im Ergebnis** (ausdruecklich
gegen den Vorgaenger, der das Einblenden bei `data_get_strategy_equity_curve` verschwieg):
`unhidden_strategies` (Liste tatsaechlich eingeblendeter Study-IDs) und
`panel_opened` (bool) landen in `data` UND als generische Marker in
`side_effects` -- bei ALLEN drei Tools, nicht nur bei `data_get_strategy_equity_curve`.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from . import strategy_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool

MAX_TRADES = 20

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_INDICATOR_ID_PARAM = Param("indicator_id", str, description="Indikator-ID der Strategie (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer isTVScriptStrategy-Quelle")
_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# Feldauswahl.
# `unhidden_strategies`/`panel_opened` beschreiben den Vorgang (was das Tool
# tun musste, um den Report lesen zu koennen) -- Diagnose bei allen drei
# Tools. Sie stehen bei tatsaechlichem Eintreten UNABHAENGIG von `fields`
# immer zusaetzlich in `side_effects` (s. Moduldocstring), gehen also beim
# Abwaehlen nicht verloren. Gemessen 20.08.2026: 46.213 Zeichen je Aufruf bei
# tv_data_get_strategy_results, davon 79 % Orders (filled_orders) und
# Margin-Verlauf (margin_usage) -- deshalb beide nur auf Anforderung.
STRATEGY_RESULTS_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True),
        Field("description", standard=True),
        Field("currency", standard=True),
        Field("performance", standard=True),
        Field("buy_hold"),
        Field("buy_hold_percent"),
        Field("filled_orders"),
        Field("margin_usage"),
        Field("first_trade_index"),
        Field("unhidden_strategies", kind=DIAGNOSTIC),
        Field("panel_opened", kind=DIAGNOSTIC),
    ),
)

# `truncated` bleibt Fachdatum im Standard-Set: ohne das Feld ist eine
# gekappte Trade-Liste nicht von einer vollstaendigen zu unterscheiden.
STRATEGY_TRADES_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True),
        Field("total_trades", standard=True),
        Field("truncated", standard=True),
        Field("trades", standard=True),
        Field("unhidden_strategies", kind=DIAGNOSTIC),
        Field("panel_opened", kind=DIAGNOSTIC),
    ),
)

# `note` ist Fachdatum (Herkunftshinweis zur Kurve), aber statisch und schon
# in der Tool-Beschreibung genannt -- deshalb nur auf Anforderung, kein
# Diagnosefeld (beschreibt die Datenherkunft, nicht den Lese-Vorgang).
STRATEGY_EQUITY_CURVE_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True),
        Field("equity_curve", standard=True),
        Field("point_count", standard=True),
        Field("note"),
        Field("unhidden_strategies", kind=DIAGNOSTIC),
        Field("panel_opened", kind=DIAGNOSTIC),
    ),
)


def _side_effects(prep: dict) -> list[str]:
    effects = []
    if prep.get("unhidden_strategies"):
        effects.append("strategie_eingeblendet")
    if prep.get("panel_opened"):
        effects.append("panel_geoeffnet")
    return effects


def _failure_data(prep: dict) -> dict:
    return {
        "detail": prep.get("detail", ""),
        "indicator_id": prep.get("indicator_id"),
        "unhidden_strategies": prep.get("unhidden_strategies", []),
        "panel_opened": prep.get("panel_opened", False),
    }


@tool(
    name="tv_data_get_strategy_results",
    description=(
        "Liest die Kennzahlen des Strategy Tester (netProfit, sharpeRatio, "
        "maxStrategyDrawDown, performance je all/long/short, ...) über "
        "reportData() -- echte Zahlen, kein DOM-Scraping. Die "
        "Feldmenge ist strategieabhängig (gemessen: einmal mit, einmal ohne "
        "'marginUsage') -- fehlende Felder sind kein Fehler, es wird "
        "durchgereicht, was da ist. Wartet aktiv auf einen fertigen Report "
        "(Deckel 6 s) statt halb gefüllte Kennzahlen zu liefern. Blendet "
        "eine ausgeblendete Strategie automatisch ein und öffnet das "
        "Strategie-Tester-Panel -- beides steht als Nebenwirkung im Ergebnis. "
        "Liefert ohne weitere Angabe indicator_id, description, currency und "
        "performance; buy_hold(_percent), filled_orders, margin_usage und "
        "first_trade_index kommen nur auf Anforderung (fields, z. B. "
        "['+filled_orders']) -- gemessen 46.213 Zeichen je Aufruf, davon "
        "79 % Orders und Margin-Verlauf."
    ),
    side_effects=(
        "blendet die Ziel-Strategie ein, falls sie ausgeblendet war "
        "(chart-zustandsändernd); öffnet best-effort das Strategie-"
        "Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes "
        "steht in side_effects/data des Ergebnisses"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, description, currency, "
        "buy_hold(_percent), filled_orders, margin_usage, first_trade_index, "
        "performance, unhidden_strategies, panel_opened. Standard-Set: "
        "indicator_id, description, currency, performance. Nur auf "
        "Anforderung: buy_hold, buy_hold_percent, filled_orders, "
        "margin_usage, first_trade_index. Diagnosefelder: unhidden_strategies, "
        "panel_opened"
    ),
    params=(_INDICATOR_ID_PARAM, *_BROWSER_PARAMS),
    fields=STRATEGY_RESULTS_FIELDS,
)
async def data_get_strategy_results(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        prep = await strategy_common.ensure_strategy_report_ready(client, overrides, sleep=sleep)
        side_effects = _side_effects(prep)
        if not prep.get("ok"):
            return build_result(False, prep.get("reason", "strategy_report_unavailable"), data=_failure_data(prep), side_effects=side_effects)

        report = prep["report"]
        data = {
            "indicator_id": prep["indicator_id"],
            "description": prep.get("description"),
            "currency": report.get("currency"),
            "buy_hold": report.get("buyHold"),
            "buy_hold_percent": report.get("buyHoldPercent"),
            "filled_orders": report.get("filledOrders"),
            "margin_usage": report.get("marginUsage"),
            "first_trade_index": report.get("firstTradeIndex"),
            "performance": report.get("performance", {}),
            "unhidden_strategies": prep.get("unhidden_strategies", []),
            "panel_opened": prep.get("panel_opened", False),
        }
        return build_result(True, "ok", data=data, side_effects=side_effects)


@tool(
    name="tv_data_get_strategy_trades",
    description=(
        f"Liest die Trade-Liste des Strategy Tester über reportData().trades "
        f"-- echte Objekte (e/x mit Preis/Zeit/Bar-Index, q, tp/cp/rn/dd je "
        f"{{v,p}}, v, cm). Deckelt bei {MAX_TRADES} Trades -- 'truncated'/"
        f"'total_trades' im Ergebnis zeigen, ob nur ein Ausschnitt geliefert "
        f"wird. Wartet aktiv auf einen fertigen Report (Deckel 6 s), blendet "
        f"eine ausgeblendete Strategie automatisch ein und öffnet das Panel "
        f"-- beides als Nebenwirkung im Ergebnis. Liefert ohne weitere Angabe "
        f"indicator_id, total_trades, truncated und trades; "
        f"unhidden_strategies/panel_opened kommen nur auf Anforderung "
        f"(fields, z. B. ['+diagnose'])."
    ),
    side_effects=(
        "blendet die Ziel-Strategie ein, falls sie ausgeblendet war "
        "(chart-zustandsändernd); öffnet best-effort das Strategie-"
        "Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes "
        "steht in side_effects/data des Ergebnisses"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, total_trades, truncated, "
        "trades, unhidden_strategies, panel_opened. Standard-Set: indicator_id, "
        "total_trades, truncated, trades. Diagnosefelder (nur auf Anforderung): "
        "unhidden_strategies, panel_opened"
    ),
    params=(_INDICATOR_ID_PARAM, *_BROWSER_PARAMS),
    fields=STRATEGY_TRADES_FIELDS,
)
async def data_get_strategy_trades(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        prep = await strategy_common.ensure_strategy_report_ready(client, overrides, sleep=sleep)
        side_effects = _side_effects(prep)
        if not prep.get("ok"):
            return build_result(False, prep.get("reason", "strategy_report_unavailable"), data=_failure_data(prep), side_effects=side_effects)

        trades_raw = prep["report"].get("trades", [])
        total = len(trades_raw)
        truncated = total > MAX_TRADES
        data = {
            "indicator_id": prep["indicator_id"],
            "total_trades": total,
            "truncated": truncated,
            "trades": trades_raw[:MAX_TRADES],
            "unhidden_strategies": prep.get("unhidden_strategies", []),
            "panel_opened": prep.get("panel_opened", False),
        }
        return build_result(True, "ok", data=data, side_effects=side_effects)


@tool(
    name="tv_data_get_strategy_equity_curve",
    description=(
        "Rekonstruiert eine trade-diskrete Equity-Kurve aus reportData()."
        "trades[].cp (kumuliertes Profit/Prozent je Trade, Zeitstempel aus "
        "x.tm bzw. e.tm bei noch offenen Trades) -- eine eigene, bar-diskrete "
        "Equity-Zeitreihe existiert NICHT in der TradingView-API "
        "(gemessen). 'note' im Ergebnis sagt das ausdrücklich, keine "
        "vorgetäuschte Präzision. Wartet aktiv auf einen fertigen Report "
        "(Deckel 6 s), blendet eine ausgeblendete Strategie automatisch ein "
        "und öffnet das Panel -- beides als Nebenwirkung im Ergebnis "
        "(Gegenmassnahme zum Vorgänger, der das Einblenden hier verschwieg). "
        "Liefert ohne weitere Angabe indicator_id, equity_curve und "
        "point_count; note und die Diagnosefelder unhidden_strategies/"
        "panel_opened kommen nur auf Anforderung (fields, z. B. ['+note'])."
    ),
    side_effects=(
        "blendet die Ziel-Strategie ein, falls sie ausgeblendet war "
        "(chart-zustandsändernd); öffnet best-effort das Strategie-"
        "Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes "
        "steht in side_effects/data des Ergebnisses"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, equity_curve, point_count, "
        "note, unhidden_strategies, panel_opened. Standard-Set: indicator_id, "
        "equity_curve, point_count. Nur auf Anforderung: note. Diagnosefelder: "
        "unhidden_strategies, panel_opened"
    ),
    params=(_INDICATOR_ID_PARAM, *_BROWSER_PARAMS),
    fields=STRATEGY_EQUITY_CURVE_FIELDS,
)
async def data_get_strategy_equity_curve(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        prep = await strategy_common.ensure_strategy_report_ready(client, overrides, sleep=sleep)
        side_effects = _side_effects(prep)
        if not prep.get("ok"):
            return build_result(False, prep.get("reason", "strategy_report_unavailable"), data=_failure_data(prep), side_effects=side_effects)

        trades_raw = prep["report"].get("trades", [])
        curve = []
        for trade in trades_raw:
            cumulative = trade.get("cp") or {}
            exit_info = trade.get("x") or {}
            entry_info = trade.get("e") or {}
            time_value = exit_info.get("tm", entry_info.get("tm"))
            curve.append(
                {
                    "time": time_value,
                    "cumulative_profit": cumulative.get("v"),
                    "cumulative_profit_percent": cumulative.get("p"),
                }
            )

        data = {
            "indicator_id": prep["indicator_id"],
            "equity_curve": curve,
            "point_count": len(curve),
            "note": "trade-diskrete Kurve aus trades[].cp -- keine bar-diskrete Equity-Zeitreihe in der TradingView-API vorhanden (gemessen)",
            "unhidden_strategies": prep.get("unhidden_strategies", []),
            "panel_opened": prep.get("panel_opened", False),
        }
        return build_result(True, "ok", data=data, side_effects=side_effects)
