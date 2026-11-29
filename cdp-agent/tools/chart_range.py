# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`chart_get_visible_range`, `chart_set_visible_range`, `chart_scroll_to_date`.

`chart_set_visible_range`/`chart_scroll_to_date` sind zustandsveraendernd: sie
nehmen das Chart-Lock und warten ueber `wait.wait_for_chart_render()`
auf das fertige Neuzeichnen, statt mit einer festen Wartezeit zu
arbeiten.

`chart.setVisibleRange({from, to})` existiert, wirft aber "Not implemented"
(gemessen 22.07.2026) -- der
tragfaehige Weg ist der Bar-Index-Nachbau des Altcodes (`chart_zoom_to_range.js`),
der bei grossen Zeitraeumen zusaetzlich Historie nachladen muss: Das Chart haelt
initial nur ~300 Bars, `requestMoreData()` wird in Schleife aufgerufen
(Altcode-Obergrenze: bis 25x, 1800 ms Pause -- bewusst uebernommen).
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Awaitable, Callable, Optional

from cdp import wait
from cdp.js_loader import load_js, render_js
from cdp.sanitize import require_finite

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool

VISIBLE_RANGE_EXPRESSION = load_js("chart_get_visible_range")
BARS_INFO_EXPRESSION = load_js("chart_bars_info")
REQUEST_MORE_DATA_EXPRESSION = load_js("chart_request_more_data")

# Altcode-Obergrenze uebernommen (`chart.js:195-205`): bis
# 25 Nachlade-Runden, 1800 ms Pause zwischen den Runden -- das ist eine
# Drosselung des Feeds, keine Bereitschaftspruefung, deshalb bewusst eine feste
# Pause statt eines Pollers (anders als bei Symbol-/Timeframe-/Typ-Wechsel).
MAX_REQUEST_MORE_DATA_ROUNDS = 25
REQUEST_MORE_DATA_SLEEP_SECONDS = 1.8

RESOLUTION_UNIT_SECONDS = {"D": 86400, "W": 604800, "M": 2592000}


async def _load_history_until(
    client, target_from: float, *, sleep: Optional[Callable[[float], Awaitable[None]]]
) -> dict:
    """Laedt Historie nach, bis der aelteste geladene Bar `target_from` erreicht,
    der Feed erschoepft ist, oder die Obergrenze erreicht ist -- meldet in jedem
    Fall, wie weit es kam, statt unbegrenzt weiterzumachen."""
    sleeper = sleep or asyncio.sleep
    rounds_used = 0
    earliest: Optional[float] = None
    data_exhausted = False
    limit_reached = False
    for _round_index in range(MAX_REQUEST_MORE_DATA_ROUNDS):
        info = await client.evaluate(BARS_INFO_EXPRESSION)
        if not info.get("ok"):
            break
        earliest = info.get("first_bar_time")
        if earliest is not None and earliest <= target_from:
            break
        if not info.get("more_available"):
            data_exhausted = True
            break
        await client.evaluate(REQUEST_MORE_DATA_EXPRESSION)
        rounds_used += 1
        await sleeper(REQUEST_MORE_DATA_SLEEP_SECONDS)
    else:
        limit_reached = True
    return {
        "rounds_used": rounds_used,
        "earliest_loaded": earliest,
        "data_exhausted": data_exhausted,
        "limit_reached": limit_reached,
        "target_reached": earliest is not None and earliest <= target_from,
    }


def _seconds_per_bar(resolution: str) -> int:
    """Sekunden je Bar aus der Aufloesung -- wie `core/chart.js:scrollToDate` des
    Altprojekts. Unbekannte/leere Aufloesung faellt auf 1 Minute zurueck."""
    text = (resolution or "").strip().upper()
    if not text:
        return 60
    unit = text[-1]
    prefix = text[:-1]
    if unit in RESOLUTION_UNIT_SECONDS and (prefix == "" or prefix.isdigit()):
        multiplier = int(prefix) if prefix else 1
        return multiplier * RESOLUTION_UNIT_SECONDS[unit]
    if text.isdigit():
        return int(text) * 60
    return 60


def _parse_date(date_value: str) -> Optional[int]:
    """Unix-Timestamp (Sekunden) oder `None`, wenn nicht parsebar.

    Reine Ziffernfolge = Unix-Timestamp. Sonst ISO-Format -- ein reines Datum
    ("2025-01-15") wird als Tagesbeginn UTC gelesen, kein Aufruf von `Date()`
    im Browser (das waere die Locale-Falle, uebertragen auf Datumsparsing).
    """
    text = date_value.strip()
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        return int(text)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            parsed = datetime.fromisoformat(text + "T00:00:00+00:00")
        else:
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    except ValueError:
        return None


def _history_warning(history: dict) -> list[str]:
    if history["target_reached"]:
        return []
    if history["data_exhausted"]:
        return [
            f"Historie-Feed erschoepft nach {history['rounds_used']} Nachlade-Runden -- "
            f"aeltester geladener Bar: {history['earliest_loaded']}."
        ]
    if history["limit_reached"]:
        return [
            f"Nachlade-Obergrenze ({MAX_REQUEST_MORE_DATA_ROUNDS} Runden) erreicht -- "
            f"aeltester geladener Bar: {history['earliest_loaded']}."
        ]
    return ["Angeforderter Zeitraum wurde nicht vollstaendig nachgeladen."]


async def _visible_range_result(client, chart_index: Optional[int] = None) -> dict:
    """Liest den sichtbaren Bereich und formt das Kontrakt-Ergebnis.

    `chart_index` steht nur dann im `data`-Teil, wenn er angegeben war -- das
    Ergebnis nennt damit das Chart-Feld, auf das es sich bezieht."""
    extra = {} if chart_index is None else {"chart_index": chart_index}
    result = await client.evaluate(VISIBLE_RANGE_EXPRESSION)
    if not result.get("ok"):
        return build_result(
            False, "chart_state_unavailable", data={"detail": result.get("error", ""), **extra}
        )

    return build_result(
        True,
        "ok",
        data={
            "visible_range": result.get("visible_range"),
            "bars_range": result.get("bars_range"),
            **extra,
        },
    )


@tool(
    name="tv_chart_get_visible_range",
    description=(
        "Liest den aktuell sichtbaren Zeitraum (Unix-Timestamps in Sekunden) und "
        "den sichtbaren Bar-Bereich. Reiner Lesezugriff. Bei mehreren Chart-Feldern "
        "sagt chart_index, welches gemeint ist (0-basiert wie bei "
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
        "Kontrakt-Ergebnis; data trägt visible_range ({from, to}) und bars_range "
        "(mit chart_index zusätzlich chart_index)"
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
async def chart_get_visible_range(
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
        return await _visible_range_result(client)

    async with chart_lock():
        # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
        # genommen und nicht wiedereintrittsfaehig.
        focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
        if not focus["ok"]:
            # Kein Rueckfall auf das aktive Feld: sonst gehoerte der gelesene
            # Bereich zu einem anderen Chart-Feld als dem gemeinten.
            return build_result(
                False,
                focus["status"],
                data={**focus["data"], "chart_index": chart_index},
                warnings=focus["warnings"],
            )
        focused = not focus["data"].get("already_active", False)
        result = await _visible_range_result(client, chart_index)

    if focused:
        # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch dann
        # verschoben, wenn das Lesen danach fehlschlug.
        result["side_effects"].append("pane_fokussiert")
    return result


async def _set_visible_range_locked_body(
    client,
    from_ts: float,
    to_ts: float,
    *,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Nachladen, Zoomen und Ruecklesen ohne eigenes Lock -- der Aufrufer haelt es bereits.

    Ausgelagert, damit `chart_index` an genau einer Stelle ins Ergebnis kommt
    statt an jedem Rueckgabepunkt einzeln (gleiches Muster wie
    `chart_control.set_symbol_locked_body`)."""
    history = await _load_history_until(client, from_ts, sleep=sleep)

    zoom_expression = render_js("chart_zoom_to_range", FROM=str(from_ts), TO=str(to_ts))
    zoom_result = await client.evaluate(zoom_expression)
    if not zoom_result.get("ok"):
        return build_result(
            False, "zoom_failed", data={"detail": zoom_result.get("error", ""), "history": history}
        )

    await wait.wait_for_chart_render(client, sleep=sleep)
    readback = await client.evaluate(VISIBLE_RANGE_EXPRESSION)
    actual = readback.get("visible_range") if readback.get("ok") else None

    return build_result(
        True,
        "ok",
        data={"requested": {"from": from_ts, "to": to_ts}, "actual": actual, "history": history},
        warnings=_history_warning(history),
        side_effects=["sichtbaren_bereich_gezoomt"] + (["historie_nachgeladen"] if history["rounds_used"] else []),
    )


@tool(
    name="tv_chart_set_visible_range",
    description=(
        "Zoomt auf einen exakten Zeitraum (Unix-Timestamps in Sekunden). Lädt "
        "bei Bedarf aktiv Historie nach (das Chart hält initial nur ~300 Bars), "
        "bis 25 Runden mit 1800 ms Pause -- reicht der angeforderte Zeitraum "
        "darüber hinaus, wird begründet gemeldet, wie weit es kam, statt "
        "unbegrenzt weiterzuladen. Bei mehreren Chart-Feldern sagt chart_index, "
        "welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld "
        "wird zuerst fokussiert, dann geladen und gezoomt. Ohne chart_index "
        "trifft es das aktive Feld."
    ),
    side_effects=(
        "wechselt den sichtbaren Bereich des gemeinsamen Chart-Zustands und "
        "kann Historie nachladen; mit chart_index wird zusätzlich das gemeinte "
        "Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"from_ts": 1735689600, "to_ts": 1738368000}),
    returns=(
        "Kontrakt-Ergebnis; data trägt requested, actual (visible_range) und history "
        "(Nachlade-Bericht) (mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("from_ts", float, required=True, description="Start des Zeitraums (Unix-Timestamp, Sekunden)"),
        Param("to_ts", float, required=True, description="Ende des Zeitraums (Unix-Timestamp, Sekunden)"),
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
async def chart_set_visible_range(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    try:
        from_ts = require_finite(float(overrides.get("from_ts")))
        to_ts = require_finite(float(overrides.get("to_ts")))
    except (TypeError, ValueError) as exc:
        return build_result(False, "invalid_parameter", data={"detail": str(exc)})
    if from_ts > to_ts:
        return build_result(
            False, "invalid_parameter", data={"detail": "from_ts darf nicht nach to_ts liegen"}
        )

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
        # Fokus als Erstes im Lock -- das Nachladen greift ueber
        # `mainSeries()` auf das AKTIVE Chart-Feld zu; spaeter fokussiert waere
        # die Historie des falschen Feldes geladen.
        focused = False
        if chart_index is not None:
            # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
            # genommen und nicht wiedereintrittsfaehig.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                # Kein Rueckfall auf das aktive Feld: sonst wuerde ein anderes
                # Chart-Feld gezoomt als das gemeinte.
                return build_result(
                    False,
                    focus["status"],
                    data={
                        **focus["data"],
                        "chart_index": chart_index,
                        "requested": {"from": from_ts, "to": to_ts},
                    },
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _set_visible_range_locked_body(client, from_ts, to_ts, sleep=sleep)
        if chart_index is not None:
            # Das Ergebnis nennt das Chart-Feld, auf das es sich bezieht.
            result["data"]["chart_index"] = chart_index
        if focused:
            # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch
            # dann verschoben, wenn das Zoomen danach fehlschlug.
            result["side_effects"].append("pane_fokussiert")
        return result


async def _scroll_to_date_locked_body(
    client,
    date_value: str,
    timestamp: int,
    *,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Zustand lesen, Fenster berechnen, zoomen und ruecklesen -- ohne eigenes
    Lock, der Aufrufer haelt es bereits.

    Ausgelagert wie `_set_visible_range_locked_body`, damit `chart_index` an
    genau einer Stelle ins Ergebnis kommt statt an jedem Rueckgabepunkt."""
    state = await read_chart_state(client)
    if not state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})

    resolution = state.get("resolution") or ""
    half_window = 25 * _seconds_per_bar(resolution)
    from_ts = require_finite(float(timestamp - half_window))
    to_ts = require_finite(float(timestamp + half_window))

    # Historie nachladen wie bei `chart_set_visible_range`. Ohne das
    # zoomt `chart_zoom_to_range.js` auf Bar-Indizes, die es gar nicht gibt:
    # liegt das Datum vor dem aeltesten geladenen Bar, faellt der Suchlauf auf
    # den Rand zurueck und das Ergebnis meldet ok fuer ein voellig anderes
    # Fenster (gemessen 01.08.2026: angefragt 01.01.2025, gezeigt Juli 2026).
    history = await _load_history_until(client, from_ts, sleep=sleep)

    zoom_expression = render_js("chart_zoom_to_range", FROM=str(from_ts), TO=str(to_ts))
    zoom_result = await client.evaluate(zoom_expression)
    if not zoom_result.get("ok"):
        return build_result(
            False, "zoom_failed", data={"detail": zoom_result.get("error", ""), "history": history}
        )

    await wait.wait_for_chart_render(client, sleep=sleep)
    readback = await client.evaluate(VISIBLE_RANGE_EXPRESSION)
    actual = readback.get("visible_range") if readback.get("ok") else None

    return build_result(
        True,
        "ok",
        data={
            "requested": date_value,
            "centered_on": timestamp,
            "resolution": resolution,
            "window": {"from": from_ts, "to": to_ts},
            "actual": actual,
            "history": history,
        },
        warnings=_history_warning(history),
        side_effects=["sichtbaren_bereich_verschoben"]
        + (["historie_nachgeladen"] if history["rounds_used"] else []),
    )


@tool(
    name="tv_chart_scroll_to_date",
    description=(
        "Springt zu einem Datum (ISO-Format, z. B. '2025-01-15', oder Unix-"
        "Timestamp) und setzt ein festes Fenster von 25 Bars JE SEITE, also "
        "50 insgesamt, abhängig von der aktuellen Auflösung. Die vorherige "
        "Zoomstufe bleibt dabei NICHT erhalten, sie wird durch dieses feste "
        "Fenster ersetzt -- für einen frei wählbaren Zeitraum ist "
        "tv_chart_set_visible_range zuständig. Liegt das Datum vor den "
        "geladenen Bars, wird Historie nachgeladen (bis 25 Runden mit 1800 ms "
        "Pause); reicht das nicht, wird begründet gemeldet, wie weit es kam. "
        "Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist "
        "(0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst "
        "fokussiert, dann gesprungen. Ohne chart_index trifft es das aktive Feld."
    ),
    side_effects=(
        "wechselt den sichtbaren Bereich des gemeinsamen Chart-Zustands und "
        "kann Historie nachladen; mit chart_index wird zusätzlich das gemeinte "
        "Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"date": "2025-01-15"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt centered_on, resolution, window ({from, to}), "
        "actual und history (Nachlade-Bericht) (mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("date", str, required=True, description="ISO-Datum ('2025-01-15') oder Unix-Timestamp"),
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
async def chart_scroll_to_date(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    date_value = overrides.get("date")
    if not isinstance(date_value, str) or not date_value.strip():
        return build_result(
            False, "invalid_parameter", data={"detail": "date ist Pflicht (ISO-Datum oder Unix-Timestamp)"}
        )

    timestamp = _parse_date(date_value)
    if timestamp is None:
        return build_result(
            False,
            "invalid_date",
            data={
                "requested": date_value,
                "detail": "Datum nicht parsebar -- ISO-Format (z. B. '2025-01-15') oder Unix-Timestamp verwenden.",
            },
        )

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
        # Fokus als Erstes im Lock -- aus dem Chart-Zustand kommt die
        # Aufloesung, aus der die Fensterbreite entsteht; spaeter fokussiert
        # waere es die Aufloesung des falschen Feldes.
        focused = False
        if chart_index is not None:
            # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
            # genommen und nicht wiedereintrittsfaehig.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                # Kein Rueckfall auf das aktive Feld: sonst spraenge ein anderes
                # Chart-Feld als das gemeinte.
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "requested": date_value},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _scroll_to_date_locked_body(client, date_value, timestamp, sleep=sleep)
        if chart_index is not None:
            # Das Ergebnis nennt das Chart-Feld, auf das es sich bezieht.
            result["data"]["chart_index"] = chart_index
        if focused:
            # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch
            # dann verschoben, wenn der Sprung danach fehlschlug.
            result["side_effects"].append("pane_fokussiert")
        return result
