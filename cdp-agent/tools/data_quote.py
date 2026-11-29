"""`data_get_symbol_quote_by_chart_switch`: Echtzeit-Preis-Snapshot.

Der Grund, warum das Chart-Lock existiert (`data.js:370-450`): ein
scheinbar lesendes Tool wechselt bei einem Fremdsymbol real das Symbol,
liest, und stellt im `finally` zurueck -- schon ein einzelner Aufruf stoert
kurzzeitig den gemeinsamen Chart-Zustand. Deshalb nimmt
`data_get_symbol_quote_by_chart_switch` das Chart-Lock selbst.

**Tool-ruft-Tool-Problem geloest ohne zweites Lock:** Das Symbolwechseln
braucht dieselbe Logik wie `chart_set_symbol` (Wechseln, auf Bereitschaft
warten, Erfolg pruefen, bei Fehlschlag zurueckstellen). `chart_set_symbol`
nimmt dafuer selbst das Chart-Lock -- ein direkter Aufruf von hier aus wuerde
denselben, nicht wiedereintrittsfaehigen `asyncio.Lock` ein zweites Mal vom
selben Task aus erwerben und sich aufhaengen (bereits einmal
gemessen, s. `tests/tool_conformance.py`-Moduldocstring). Die Loesung:
`tools/chart_control.py` stellt den Koerper von `chart_set_symbol` als
`set_symbol_locked_body()` OHNE eigenen Lock-Erwerb bereit; `chart_set_symbol`
UND `data_get_symbol_quote_by_chart_switch` rufen diese gemeinsame,
lockfreie Funktion innerhalb ihres je eigenen `async with chart_lock()` auf.
Kein zweites Lock, keine eigene Warteschlange (das war `_quoteLock` im
Altcode).
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from . import chart_control
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .registry import Param, SmokeCall, tool

QUOTE_EXPRESSION = load_js("chart_quote_get")


def _round_price(value: Optional[float]) -> Optional[float]:
    """8-Dezimalstellen-Rundung -- wie `tools/data_ohlcv.py`."""
    if value is None:
        return None
    return round(float(value), 8)


@tool(
    name="tv_data_get_symbol_quote_by_chart_switch",
    description=(
        "Liest einen Echtzeit-Preis-Snapshot (letzter Preis, OHLC, Volumen -- "
        "echte Zahlen, locale-frei) eines frei wählbaren Symbols: bei einem "
        "vom aktuellen Chart-Symbol abweichenden 'symbol' wechselt das Tool "
        "das Chart-Symbol REAL, liest die Quote und stellt das ursprüngliche "
        "Symbol danach IMMER zurück -- auch wenn der Aufruf mitten im Lauf "
        "scheitert. Ohne 'symbol' wird das aktuelle Chart-Symbol gelesen, "
        "kein Symbolwechsel. Nimmt das Chart-Lock, weil es den gemeinsamen "
        "Chart-Zustand kurzzeitig ändert."
    ),
    side_effects=(
        "keine bei gleichem/fehlendem 'symbol' (reiner Lesezugriff); bei "
        "abweichendem 'symbol' wechselt und stellt es das Chart-Symbol zurück "
        "-- der tatsächliche Ablauf steht in side_effects des Ergebnisses"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt symbol_used, requested_symbol, "
        "original_symbol, restored, time, open, high, low, close, volume"
    ),
    params=(
        Param("symbol", str, description="Optionales Fremdsymbol -- wird gelesen und zurückgestellt"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def data_get_symbol_quote_by_chart_switch(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    requested_symbol = overrides.get("symbol")
    if requested_symbol is not None:
        if not isinstance(requested_symbol, str) or not requested_symbol.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "symbol muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        requested_symbol = requested_symbol.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        state = await read_chart_state(client)
        if not state.get("ok"):
            return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})
        original_symbol = state.get("symbol")

        wants_switch = bool(requested_symbol) and requested_symbol != original_symbol
        switched_successfully = False
        resolved_symbol = original_symbol
        quote_raw: Optional[dict] = None
        caught: Optional[BaseException] = None

        try:
            if wants_switch:
                switch_result = await chart_control.set_symbol_locked_body(
                    client, requested_symbol, sleep=sleep
                )
                if not switch_result.get("ok"):
                    # set_symbol_locked_body hat bei symbol_not_found bereits selbst
                    # zurueckgestellt -- kein zweiter Restore-Versuch noetig.
                    return build_result(
                        False,
                        "symbol_not_found",
                        data={"requested_symbol": requested_symbol, "original_symbol": original_symbol},
                        warnings=switch_result.get("warnings", []),
                    )
                switched_successfully = True
                # Der kanonisch aufgeloeste Symbolname (z. B. "BATS:AAPL" statt "AAPL"),
                # nicht der rohe Nutzerwunsch -- entspricht `chart_get_state`.
                resolved_symbol = switch_result.get("data", {}).get("symbol", requested_symbol)
            quote_raw = await client.evaluate(QUOTE_EXPRESSION)
        except Exception as exc:  # noqa: BLE001 -- ein erzwungener Fehler mitten im Lauf muss den Restore trotzdem ausloesen
            caught = exc
        finally:
            restored_ok = True
            if switched_successfully:
                restore_result = await chart_control.set_symbol_locked_body(
                    client, original_symbol, sleep=sleep
                )
                restored_ok = bool(restore_result.get("ok"))

        side_effects = ["symbol_gewechselt_und_zurueckgestellt"] if switched_successfully else []

        if caught is not None:
            return build_result(
                False,
                "quote_exception",
                data={"detail": str(caught), "original_symbol": original_symbol, "restored": restored_ok},
                side_effects=side_effects,
            )

        if not quote_raw.get("ok"):
            return build_result(
                False,
                quote_raw.get("reason", "quote_unavailable"),
                data={
                    "detail": quote_raw.get("error", ""),
                    "original_symbol": original_symbol,
                    "restored": restored_ok,
                },
                side_effects=side_effects,
            )

        data = {
            "symbol_used": resolved_symbol,
            "requested_symbol": requested_symbol,
            "original_symbol": original_symbol,
            "restored": restored_ok,
            "resolution": quote_raw.get("resolution"),
            "time": quote_raw.get("time"),
            "open": _round_price(quote_raw.get("open")),
            "high": _round_price(quote_raw.get("high")),
            "low": _round_price(quote_raw.get("low")),
            "close": _round_price(quote_raw.get("close")),
            "volume": quote_raw.get("volume"),
        }
        return build_result(True, "ok", data=data, side_effects=side_effects)
