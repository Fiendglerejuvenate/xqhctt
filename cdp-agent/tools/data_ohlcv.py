"""`data_get_ohlcv`: Preis-Bars der Hauptserie lesen.

Reiner Lesezugriff -- kein Chart-Lock noetig (nur zustandsveraendernde
Tools nehmen das Lock). Liest das Roh-Array `[time, open, high, low, close,
volume]` aus `bars()` (locale-frei) und rundet Preise auf 8 Nachkomma-
stellen (`roundPrice()`-Aequivalent) -- hier in Python, nicht im JS-
Baustein, damit die Rundung an einer Stelle getestet wird.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import require_finite

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool

# Altcode-Obergrenze uebernommen: max. 500 Bars je Aufruf.
MAX_BARS = 500
DEFAULT_BARS = 100


def _round_price(value: Optional[float]) -> Optional[float]:
    """8-Dezimalstellen-Rundung -- `None` bleibt `None` statt eine
    Ausnahme zu werfen (fehlende Felder sollen nicht das ganze Tool kippen)."""
    if value is None:
        return None
    return round(float(value), 8)


def _bar_to_dict(raw: list) -> dict:
    time, open_, high, low, close, volume = raw
    return {
        "time": time,
        "open": _round_price(open_),
        "high": _round_price(high),
        "low": _round_price(low),
        "close": _round_price(close),
        "volume": volume,
    }


def _build_summary(bars: list[dict]) -> dict:
    """Kompakte Statistik statt der vollen Bar-Liste (`summary: true`)."""
    highs = [b["high"] for b in bars if b["high"] is not None]
    lows = [b["low"] for b in bars if b["low"] is not None]
    volumes = [b["volume"] for b in bars if isinstance(b["volume"], (int, float))]
    first, last = bars[0], bars[-1]
    change = None
    change_pct = None
    if first["close"] is not None and last["close"] is not None:
        change = round(last["close"] - first["close"], 8)
        change_pct = round((change / first["close"]) * 100, 4) if first["close"] else None
    return {
        "from_time": first["time"],
        "to_time": last["time"],
        "first_close": first["close"],
        "last_close": last["close"],
        "high": max(highs) if highs else None,
        "low": min(lows) if lows else None,
        "change": change,
        "change_pct": change_pct,
        "avg_volume": round(sum(volumes) / len(volumes), 8) if volumes else None,
        "bar_count": len(bars),
    }


@tool(
    name="tv_data_get_ohlcv",
    description=(
        "Liest die letzten Preis-Bars (OHLCV) der Hauptserie -- Obergrenze "
        f"{MAX_BARS} Bars je Aufruf. 'summary: true' liefert eine kompakte "
        "Statistik (High/Low/Change/Avg-Volume) statt der vollen Bar-Liste. "
        "Meldet, wenn weniger Bars vorliegen als angefragt (z. B. Symbol "
        "erst kürzlich gelistet)."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={"count": 5}),
    returns=(
        "Kontrakt-Ergebnis; data trägt symbol, resolution, requested, count, "
        "total_available, capped und je nach 'summary' entweder bars oder summary"
    ),
    params=(
        Param("count", int, default=DEFAULT_BARS, description=f"Anzahl Bars, max. {MAX_BARS}"),
        Param("summary", bool, default=False, description="Kompakte Statistik statt Bar-Liste"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def data_get_ohlcv(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    raw_count = overrides.get("count", DEFAULT_BARS)
    if raw_count is None:
        raw_count = DEFAULT_BARS
    try:
        count = int(raw_count)
    except (TypeError, ValueError):
        return build_result(False, "invalid_parameter", data={"detail": "count muss eine Ganzzahl sein"})
    if count <= 0:
        return build_result(False, "invalid_parameter", data={"detail": "count muss > 0 sein"})
    summary = bool(overrides.get("summary", False))

    capped = count > MAX_BARS
    effective_count = min(count, MAX_BARS)

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    expression = render_js("chart_ohlcv_get", COUNT=str(int(require_finite(float(effective_count)))))
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(
            False, result.get("reason", "ohlcv_unavailable"), data={"detail": result.get("error", "")}
        )

    raw_bars = result.get("bars", [])
    bars = [_bar_to_dict(b) for b in raw_bars]
    total_available = result.get("total_available", len(bars))

    warnings = []
    if capped:
        warnings.append(f"count auf Obergrenze {MAX_BARS} gekappt (angefragt: {count}).")
    if len(bars) < effective_count:
        warnings.append(
            f"Weniger Bars geliefert als angefragt: {len(bars)} von {effective_count} "
            f"(insgesamt verfuegbar: {total_available})."
        )

    data = {
        "symbol": result.get("symbol"),
        "resolution": result.get("resolution"),
        "requested": count,
        "count": len(bars),
        "total_available": total_available,
        "capped": capped,
    }
    if summary:
        data["summary"] = _build_summary(bars) if bars else None
    else:
        data["bars"] = bars

    return build_result(True, "ok", data=data, warnings=warnings)
