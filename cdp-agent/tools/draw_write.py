# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_draw_create_drawing` -- legt eine Zeichnung an, sowie die geteilten Bausteine
fuer die ganze schreibende Tool-Gruppe Zeichnen (`tv_draw_remove_drawings` und
`tv_draw_remove_all_drawings` sitzen aus Zeilengruenden in `draw_remove.py`, importieren
`_list_shapes`/`_ids` von hier). Die lesenden Werkzeuge (`tv_draw_list_drawings`,
`tv_draw_get_properties`, `tv_draw_list_available_tools`) sitzen in `draw_read.py`.

Gemessener API-Pfad (26.-27.07.2026, Testlayout, BINANCE:BTCUSDT, 1D, ueber
`window.TradingViewApi.activeChart()`):
    - `chart.createShape(point, opts)` (ein Punkt) und
      `chart.createMultipointShape(points, opts)` (mehrere Punkte) legen an,
      fuer jedes der 87 belegten Werkzeuge aus `draw_tools_table.py`. FALLE:
      beide liefern ein Promise, keine synchrone ID -- abweichend von der
      oeffentlichen Charting-Library-Doku. Ohne `await` kommt `{}` zurueck UND
      die Zeichnung entsteht erst spaeter, unter Umstaenden erst nach dem
      eigenen Aufraeumen. Noetig sind **beide**: `await_promise=True` am
      `client.evaluate()` und `await` in der JS-IIFE.
    - Ein unbekannter `type` wirft KEINEN Fehler -- die API legt still eine
      `flag`-Zeichnung an und meldet `ok:true`, ebenso bei jedem Menue-Namen
      (`LineToolTrendLine` statt `trend_line`). Deshalb prueft `draw_create_drawing()`
      seinen `type` gegen `DRAW_TOOLS_BY_TYPE`, BEVOR irgendein Browserzugriff
      stattfindet -- kein Tippfehler erreicht je die Chart-API.
    - Eine falsche Punktzahl fuer den gewaehlten Typ meldet die API zwar als
      Fehler, legt aber trotzdem eine verstuemmelte Zeichnung desselben Typs
      an (gemessen: `head_and_shoulders` mit 12 statt 7 Punkten). Deshalb
      zwei Ebenen: die Punktzahl wird ebenfalls vor jedem Browserzugriff
      gegen die Werkzeugliste geprueft, UND ein Aufraeumzweig entfernt nach
      einem gemeldeten Fehlschlag trotzdem alles, was zwischen Vorher- und
      Nachher-Liste neu dazugekommen ist.
    - `chart.removeEntity(id)` mit einer ungueltigen ID ist ein stiller
      No-op -- kein Fehler, keine Ausnahme, keine Wirkung. `chart.removeAllShapes()`
      verhaelt sich ebenso unauffaellig. Der Rueckgabewert beider Aufrufe ist
      deshalb als Erfolgsnachweis wertlos.
    - `removeEntity()` wirkt bei den Gann-, Fib- und Musterzeichnungen
      verzoegert (rund 0,5 s), waehrend eine einfache Zeichnung (`flag` etc.)
      sofort verschwindet. Der Aufraeumzweig entfernt deshalb in Runden und
      zaehlt den Endzustand nach, statt einen einzelnen Loeschversuch als
      erledigt anzunehmen.
    - Preise gehen locale-frei hinein und kommen bitgleich zurueck (gemessen:
      59876.54 / 57111.11 / 63222.22 / 55333.33 / 65444.44 / 61999.99 bei
      de_DE-Oberflaeche).

Erfolg wird deshalb bei allen drei Tools ausschliesslich ueber die
Zeichnungsliste vor und nach dem Eingriff festgestellt -- derselbe JS-Baustein
wie `tv_draw_list_drawings`, hier aber direkt ueber den bereits verbundenen Client
aufgerufen statt ueber `draw_read.draw_list_drawings()`: das Chart-Lock ist nicht
wiedereintrittsfaehig, ein zweiter Weg ueber `resolve_chart_client()` innerhalb
des schon gesperrten Abschnitts wuerde denselben `asyncio.Lock` ein zweites Mal
verlangen und haengen bleiben.
"""

from __future__ import annotations

import asyncio
import json
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import require_finite, safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_range import _seconds_per_bar
from .chart_state import read_chart_state
from .contract import build_result
from .draw_tools_table import DRAW_TOOLS_BY_TYPE
from .registry import Param, SmokeCall, tool

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# Anzahl Runden x Wartezeit je Runde beim Aufraeumen nach einem gemeldeten
# Fehlschlag -- deckt die gemessene ~0,5s-Verzoegerung bei Gann-/Fib-/
# Musterzeichnungen mit deutlichem Sicherheitsabstand ab.
_CLEANUP_ROUNDS = 6
_CLEANUP_WAIT_SECONDS = 0.5


async def _list_shapes(client) -> Optional[list]:
    """Liest die Zeichnungsliste direkt ueber den schon verbundenen Client --
    NICHT ueber `draw_read.draw_list_drawings()` (siehe Moduldocstring: das Chart-Lock
    ist nicht wiedereintrittsfaehig). Liefert `None` bei einem JS-Fehlschlag."""
    result = await client.evaluate(render_js("chart_draw_list"))
    if not result.get("ok"):
        return None
    return result.get("shapes", [])


def _ids(shapes: list) -> set:
    return {shape["id"] for shape in shapes}


async def _find_clamped_points(client, requested: list, shape: dict) -> list:
    """Punkte, deren tatsaechlicher Zeitpunkt weiter als eine Bar-Breite vom
    angeforderten abweicht -- also geklemmt statt gerundet.

    Toleranz ist genau eine Bar-Breite der aktuellen Aufloesung: TradingView
    rastet jeden Punkt auf einen vorhandenen Balken ein, das ist gewollt und
    darf nicht beanstandet werden. Erst eine groessere Abweichung bedeutet,
    dass der Zeitpunkt gar nicht abbildbar war und auf den Rand der geladenen
    Reihe gezogen wurde.

    Laesst sich die Aufloesung nicht lesen, wird NICHTS beanstandet: ohne
    Toleranzmass waere jede Meldung geraten, und eine falsche Beanstandung
    entfernte eine korrekte Zeichnung des Nutzers.
    """
    actual = shape.get("points") or []
    if len(actual) != len(requested):
        return []

    # Abweichungen zuerst roh sammeln, die Aufloesung erst danach holen:
    # stimmen alle Zeitpunkte ohnehin ueberein, ist nichts zu beurteilen und
    # der Lesezugriff entfaellt.
    deviations = []
    for index, (wanted, got) in enumerate(zip(requested, actual)):
        wanted_time = wanted.get("time")
        got_time = got.get("time")
        if wanted_time is None or got_time is None:
            continue
        deviation = abs(float(got_time) - float(wanted_time))
        if deviation > 0:
            deviations.append((index, wanted_time, got_time, deviation))
    if not deviations:
        return []

    state = await read_chart_state(client)
    if not state.get("ok"):
        return []
    tolerance = _seconds_per_bar(state.get("resolution") or "")

    return [
        {
            "index": index,
            "requested_time": wanted_time,
            "actual_time": got_time,
            "deviation_seconds": deviation,
            "tolerance_seconds": tolerance,
        }
        for index, wanted_time, got_time, deviation in deviations
        if deviation > tolerance
    ]


async def _cleanup_leftover_after_failure(client, before_ids: set) -> dict:
    """Entfernt Zeichnungen, die trotz eines gemeldeten Fehlschlags entstanden
    sind (gemessen: eine falsche Punktzahl legt eine verstuemmelte Zeichnung
    an, obwohl die API den Fehler meldet). In Runden entfernen und den
    Endzustand zaehlen -- `removeEntity()` wirkt bei manchen Typen verzoegert,
    ein einzelner Loeschversuch beweist noch keinen leeren Rest."""
    after = await _list_shapes(client)
    if after is None:
        return {"cleanup_skipped": True}
    leftover = _ids(after) - before_ids
    if not leftover:
        return {"cleaned_up": [], "left_over": []}

    remaining = set(leftover)
    current_ids = _ids(after)
    for round_index in range(_CLEANUP_ROUNDS):
        for shape_id in list(remaining):
            expression = render_js("chart_draw_remove_one", SHAPE_ID=safe_string(shape_id))
            await client.evaluate(expression)
        current = await _list_shapes(client)
        if current is None:
            continue
        current_ids = _ids(current)
        remaining = leftover & current_ids
        if not remaining:
            break
        if round_index < _CLEANUP_ROUNDS - 1:
            await asyncio.sleep(_CLEANUP_WAIT_SECONDS)

    left_over = sorted(leftover & current_ids)
    return {"cleaned_up": sorted(leftover - set(left_over)), "left_over": left_over}


def _parse_points(raw) -> tuple[Optional[list], Optional[dict]]:
    """Nimmt einen JSON-String (CLI/MCP) oder eine bereits geparste Liste
    (direkte Python-Aufrufer/Tests) entgegen -- dasselbe Muster wie
    `indicator_settings._parse_inputs()`. Liefert bei Fehlschlag ein fertiges
    `build_result`-Ergebnis als zweites Tupel-Element, sonst eine Liste aus
    `{"price": float, "time": float}` mit bereits durch `require_finite()`
    gelaufenen Werten."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"points ist kein gueltiges JSON: {exc}"}
            )
    elif isinstance(raw, list):
        parsed = raw
    else:
        return None, build_result(
            False,
            "invalid_parameter",
            data={"detail": "points ist Pflicht (JSON-Array von {price, time}, oder derselbe Array als String)"},
        )
    if not isinstance(parsed, list) or not parsed:
        return None, build_result(
            False, "invalid_parameter", data={"detail": "points muss ein nicht-leeres Array sein"}
        )

    sanitized: list = []
    for index, entry in enumerate(parsed):
        if not isinstance(entry, dict) or "price" not in entry or "time" not in entry:
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"points[{index}] braucht price und time"}
            )
        try:
            price = require_finite(entry["price"])
            time = require_finite(entry["time"])
        except (TypeError, ValueError) as exc:
            return None, build_result(False, "invalid_parameter", data={"detail": f"points[{index}]: {exc}"})
        sanitized.append({"price": price, "time": time})
    return sanitized, None


# -- tv_draw_create_drawing ---------------------------------------------------


@tool(
    name="tv_draw_create_drawing",
    description=(
        "Zeichnet ein Werkzeug aus der Werkzeugliste (siehe tv_draw_list_available_tools) auf "
        "den aktiven Chart. type ist der API-Name aus der Werkzeugliste (z. B. "
        "trend_line, head_and_shoulders), points ein JSON-Array von "
        "{price, time} mit genau der dort genannten Punktzahl ('beliebig' bei "
        "freihändigen Werkzeugen). Zeit als Unix-Sekunden, brauchbare Werte "
        "liefert tv_chart_get_visible_range. Ein unbekannter type oder eine "
        "falsche Punktzahl erreichen den Chart gar nicht erst (ok:false, "
        "verwertbarer Grund). Verifiziert per tv_draw_list_drawings vor/nach dem "
        "Anlegen. Eine angelegte Zeichnung überlebt keinen Tab-Neuaufbau und "
        "keinen Layout-Wechsel, solange sie nicht per tv_layout_save gesichert "
        "wurde."
    ),
    side_effects="legt eine Zeichnung auf dem gemeinsamen Chart-Zustand an",
    smoke=SmokeCall(params={"type": "NICHT_VORHANDENER_TYP_XYZ123", "points": "[]"}),
    returns="Kontrakt-Ergebnis; data trägt shape, before_count, after_count",
    params=(
        Param("type", str, required=True, description="API-Name aus der Werkzeugliste, z. B. trend_line"),
        Param(
            "points",
            str,
            required=True,
            description=(
                "JSON-Array von {price, time} als String, z. B. "
                '\'[{"price":59000,"time":1753000000},{"price":63000,"time":1753100000}]\''
            ),
        ),
        Param("text", str, description="Textinhalt (Pflicht bei type=text)"),
        *_BROWSER_PARAMS,
    ),
)
async def draw_create_drawing(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    shape_type = overrides.get("type")
    tool_spec = DRAW_TOOLS_BY_TYPE.get(shape_type)
    if tool_spec is None:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"type '{shape_type}' ist keine bekannte Zeichenwerkzeug-ID -- siehe tv_draw_list_available_tools"},
        )

    points, points_error = _parse_points(overrides.get("points"))
    if points_error is not None:
        return points_error
    assert points is not None  # fuer Typpruefer -- points_error waere sonst gesetzt

    required = tool_spec.points
    if isinstance(required, int) and len(points) != required:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"type={shape_type} verlangt genau {required} Punkte, bekommen: {len(points)}"},
        )

    text = overrides.get("text")
    if shape_type == "text" and (not isinstance(text, str) or not text.strip()):
        return build_result(False, "invalid_parameter", data={"detail": "text ist Pflicht bei type=text"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before = await _list_shapes(client)
        if before is None:
            return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste vor dem Anlegen nicht lesbar"})
        before_ids = _ids(before)

        text_literal = safe_string(text.strip()) if isinstance(text, str) and text.strip() else "null"
        if len(points) == 1:
            expression = render_js(
                "chart_draw_create_point",
                SHAPE_TYPE=safe_string(shape_type),
                PRICE=str(points[0]["price"]),
                TIME=str(points[0]["time"]),
                TEXT=text_literal,
            )
        else:
            expression = render_js(
                "chart_draw_create_multipoint",
                SHAPE_TYPE=safe_string(shape_type),
                POINTS_JSON=json.dumps(points),
                TEXT=text_literal,
            )

        result = await client.evaluate(expression, await_promise=True)
        if not result.get("ok"):
            cleanup = await _cleanup_leftover_after_failure(client, before_ids)
            return build_result(
                False,
                "create_shape_failed",
                data={"detail": result.get("error", ""), "type": shape_type, **cleanup},
            )

        after = await _list_shapes(client)
        if after is None:
            return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste nach dem Anlegen nicht lesbar"})
        after_ids = _ids(after)
        new_ids = after_ids - before_ids
        if not new_ids:
            # Regel 1: die API warf keinen Fehler, aber die Liste zeigt keine
            # neue Zeichnung -- kein Erfolg, egal was die Promise meldete.
            return build_result(
                False,
                "shape_not_created",
                data={"before_count": len(before_ids), "after_count": len(after_ids)},
            )

        new_shape = next(shape for shape in after if shape["id"] in new_ids)

        # Vergleich angefordert gegen tatsaechlich, gemessen 21.08.2026.
        # TradingView klemmt einen Zeitpunkt, den es nicht auf einen geladenen
        # Balken abbilden kann, still auf den Rand der Bar-Reihe -- gemessen
        # kamen zwei um 800.000 s auseinanderliegende Punkte BEIDE mit
        # time 1786240800 zurueck, also deckungsgleich, und das Ergebnis meldete
        # ok:true ohne Warnung. Eine Trendlinie aus zwei gleichen Punkten ist
        # keine. Die Rundung auf den naechsten Balken ist dagegen normal und
        # bleibt unbeanstandet, deshalb ist die Toleranz genau eine Bar-Breite.
        clamped = await _find_clamped_points(client, points, new_shape)
        if clamped:
            # Nicht stehen lassen: eine Zeichnung an einer Stelle, die niemand
            # angefordert hat, ist Muell auf dem Chart des Nutzers -- derselbe
            # Grundsatz wie bei `_cleanup_leftover_after_failure()` oben.
            await _cleanup_leftover_after_failure(client, before_ids)
            return build_result(
                False,
                "points_out_of_range",
                data={
                    "type": shape_type,
                    "clamped_points": clamped,
                    "requested_points": points,
                    "removed_again": True,
                },
                warnings=[
                    "Angeforderte Zeitpunkte liegen ausserhalb der geladenen Bar-Reihe -- "
                    "TradingView haette sie auf deren Rand geklemmt. Die Zeichnung wurde "
                    "deshalb wieder entfernt, statt sie an einer nicht angeforderten Stelle "
                    "stehen zu lassen. Erst mit tv_chart_set_visible_range den Zeitraum "
                    "laden (das holt Historie nach), dann erneut zeichnen; brauchbare Werte "
                    "nennt tv_chart_get_visible_range."
                ],
            )

        return build_result(
            True,
            "ok",
            data={"shape": new_shape, "before_count": len(before_ids), "after_count": len(after_ids)},
            side_effects=["zeichnung_angelegt"],
        )
