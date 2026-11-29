"""`tv_draw_remove_drawings` / `tv_draw_remove_all_drawings` -- die beiden entfernenden
Werkzeuge der Tool-Gruppe Zeichnen. `tv_draw_create_drawing` (Anlegen) sitzt in
`draw_write.py`, dort auch der gemessene API-Pfad und die geteilten
Bausteine `_list_shapes()`/`_ids()` -- reine Zeilengrenze
(350-Zeilen-Regel), keine fachliche Trennung.

`chart.removeEntity(id)` und `chart.removeAllShapes()` sind beide stille
No-ops bei Wirkungslosigkeit -- kein Fehler, keine Ausnahme (gemessen
26.07.2026, Testlayout). Erfolg wird deshalb ausschliesslich ueber die
Zeichnungsliste vor/nach dem Eingriff festgestellt, nie ueber den
Rueckgabewert der API.

`drawing_id` nimmt wie `tv_watchlist_remove_symbols`s `symbol` eine ID ODER ein
JSON-Array mehrerer (Vorbild `tools/watchlist_remove.py`, Parsing-Muster
`tools/watchlist_write._parse_symbols_flexible()`/`_parse_symbol_list()`).
Die Parse-Funktionen werden hier NICHT importiert, sondern als
`_parse_drawing_id_list()`/`_parse_drawing_ids_flexible()` lokal nachgebaut:
ihre Fehlermeldungen sind wortwoertlich an den Parameternamen "symbols"
gebunden ("symbols ist kein gueltiges JSON" usw.) -- eine Generalisierung
haette entweder die getestete Watchlist-Datei um einen Feldnamen-Parameter
erweitern muessen (fuer eine fremde Domaene) oder falsche Fehlertexte im
Zeichnen-Kontext erzeugt. Die kleinere, risikoaermere Aenderung ist eine
~25-zeilige lokale Kopie mit "drawing_id"-Wortlaut statt eines Eingriffs in
ein bereits getestetes, unbeteiligtes Modul.
"""

from __future__ import annotations

import json
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .draw_write import _BROWSER_PARAMS, _ids, _list_shapes
from .registry import Param, SmokeCall, tool

# -- Parsing (Vorbild watchlist_write._parse_symbol_list/_parse_symbols_flexible) --


def _parse_drawing_id_list(raw) -> tuple[Optional[list], Optional[dict]]:
    """Nimmt einen JSON-String (CLI/MCP) oder eine bereits geparste Liste
    (direkte Python-Aufrufer/Tests) entgegen. Liefert bei Fehlschlag ein
    fertiges `build_result`-Ergebnis als zweites Tupel-Element."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"drawing_id ist kein gültiges JSON: {exc}"}
            )
    elif isinstance(raw, list):
        parsed = raw
    else:
        return None, build_result(
            False,
            "invalid_parameter",
            data={"detail": "drawing_id ist Pflicht (JSON-Array von Zeichnungs-IDs, oder derselbe Array als String)"},
        )
    if not isinstance(parsed, list) or not parsed:
        return None, build_result(False, "invalid_parameter", data={"detail": "drawing_id muss ein nicht-leeres Array sein"})

    cleaned: list = []
    for index, entry in enumerate(parsed):
        if not isinstance(entry, str) or not entry.strip():
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"drawing_id[{index}] muss ein nicht-leerer String sein"}
            )
        cleaned.append(entry.strip())
    return cleaned, None


def _parse_drawing_ids_flexible(raw) -> tuple[Optional[list], Optional[dict]]:
    """Wie `_parse_drawing_id_list()`, akzeptiert zusaetzlich eine blosse
    Entity-ID ohne JSON-Huelle -- ein String, der kein gueltiges JSON-Array
    ist, wird als genau eine ID behandelt statt abgelehnt."""
    if isinstance(raw, list):
        return _parse_drawing_id_list(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None, build_result(False, "invalid_parameter", data={"detail": "drawing_id ist Pflicht"})
    try:
        decoded = json.loads(raw.strip())
    except json.JSONDecodeError:
        return _parse_drawing_id_list([raw.strip()])
    if isinstance(decoded, list):
        return _parse_drawing_id_list(decoded)
    return _parse_drawing_id_list([raw.strip()])


# -- tv_draw_remove_drawings ----------------------------------------------------


async def _remove_single(client, drawing_id: str, before_ids: set) -> dict:
    """Entfernt genau eine Zeichnung -- unveraendert gegenueber dem gleichnamigen
    Einzel-Pfad der Vorversion (Rueckgabeform, Statuscodes, Invarianten-Pruefung)."""
    if drawing_id not in before_ids:
        return build_result(False, "shape_not_found", data={"drawing_id": drawing_id})

    expression = render_js("chart_draw_remove_one", SHAPE_ID=safe_string(drawing_id))
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(False, "remove_failed", data={"detail": result.get("error", ""), "drawing_id": drawing_id})

    after = await _list_shapes(client)
    if after is None:
        return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste nach dem Entfernen nicht lesbar"})
    after_ids = _ids(after)
    if drawing_id in after_ids:
        # Regel 1 UND der gemessene stille No-op von removeEntity():
        # kein Fehler, keine Ausnahme -- aber die Zeichnung ist noch da.
        return build_result(
            False,
            "remove_failed",
            data={"detail": "Zeichnung nach removeEntity() noch vorhanden", "drawing_id": drawing_id},
        )
    if after_ids != before_ids - {drawing_id}:
        # Mehr verschwunden als nur die angeforderte ID -- unerwuenschte
        # Nebenwirkung, kein Erfolg.
        return build_result(
            False,
            "remove_failed",
            data={
                "detail": "andere Zeichnungen haben sich mitveraendert",
                "drawing_id": drawing_id,
                "before_count": len(before_ids),
                "after_count": len(after_ids),
            },
        )

    return build_result(
        True,
        "ok",
        data={"drawing_id": drawing_id, "before_count": len(before_ids), "after_count": len(after_ids)},
        side_effects=["zeichnung_entfernt"],
    )


async def _remove_multiple(client, drawing_ids: list, before_ids: set) -> dict:
    """Mehrere Zeichnungen in einem Aufruf -- Vorbild `watchlist_remove.
    _do_remove()`s Mehrfachzweig: eine unbekannte ID wird nie an
    `removeEntity()` uebergeben (Randbedingung "entfernt nichts anderes"),
    Erfolg kommt ausschliesslich aus dem zurueckgelesenen Endzustand (Regel
    1), nicht aus dem Rueckgabewert der einzelnen JS-Aufrufe."""
    not_found = [drawing_id for drawing_id in drawing_ids if drawing_id not in before_ids]
    to_remove = [drawing_id for drawing_id in drawing_ids if drawing_id in before_ids]

    for drawing_id in to_remove:
        await client.evaluate(render_js("chart_draw_remove_one", SHAPE_ID=safe_string(drawing_id)))

    after = await _list_shapes(client)
    if after is None:
        return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste nach dem Entfernen nicht lesbar"})
    after_ids = _ids(after)

    removed = [drawing_id for drawing_id in to_remove if drawing_id not in after_ids]
    not_removed = [drawing_id for drawing_id in to_remove if drawing_id in after_ids]

    return build_result(
        True,
        "ok",
        data={
            "removed": removed,
            "not_found": not_found,
            "not_removed": not_removed,
            "before_count": len(before_ids),
            "after_count": len(after_ids),
        },
        side_effects=["zeichnungen_entfernt"] if removed else [],
    )


@tool(
    name="tv_draw_remove_drawings",
    description=(
        "Entfernt eine oder mehrere Zeichnungen per Zeichnungs-ID (aus "
        "tv_draw_list_drawings) -- drawing_id nimmt eine einzelne ID oder ein "
        "JSON-Array mehrerer. Bei genau einer ID meldet eine unbekannte ID "
        "ok:false (shape_not_found) und entfernt nichts anderes; bei "
        "mehreren kommen Entferntes und nicht Gefundenes getrennt zurück "
        "(data.removed/not_found), eine unbekannte ID darunter entfernt "
        "ebenfalls nichts anderes. Verifiziert per tv_draw_list_drawings vor/nach "
        "dem Entfernen."
    ),
    side_effects="entfernt eine oder mehrere Zeichnungen auf dem gemeinsamen Chart-Zustand",
    smoke=SmokeCall(params={"drawing_id": "NICHT_VORHANDENE_ZEICHNUNG_XYZ123"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt bei einer ID drawing_id/before_count/"
        "after_count, bei mehreren removed/not_found/not_removed/"
        "before_count/after_count"
    ),
    params=(
        Param(
            "drawing_id",
            str,
            required=True,
            description="Eine Zeichnungs-ID, oder ein JSON-Array mehrerer Zeichnungs-IDs als String",
        ),
        *_BROWSER_PARAMS,
    ),
)
async def draw_remove_drawings(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    drawing_ids, failure = _parse_drawing_ids_flexible(overrides.get("drawing_id"))
    if failure is not None:
        return failure
    assert drawing_ids is not None  # für Typprüfer -- failure wäre sonst gesetzt

    client, _config, client_failure = await resolve_chart_client(overrides, config=config)
    if client_failure is not None:
        return client_failure

    async with chart_lock():
        before = await _list_shapes(client)
        if before is None:
            return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste vor dem Entfernen nicht lesbar"})
        before_ids = _ids(before)

        if len(drawing_ids) == 1:
            return await _remove_single(client, drawing_ids[0], before_ids)
        return await _remove_multiple(client, drawing_ids, before_ids)


# -- tv_draw_remove_all_drawings ------------------------------------------------


@tool(
    name="tv_draw_remove_all_drawings",
    description=(
        "Entfernt ALLE Zeichnungen des aktiven Charts -- nur mit confirm=True. "
        "Fehlt confirm, passiert nichts, das Ergebnis benennt den fehlenden "
        "Parameter. Kein Papierkorb: auf einem Layout des Nutzers ist das "
        "irreversibel."
    ),
    side_effects="entfernt alle Zeichnungen auf dem gemeinsamen Chart-Zustand (nur mit confirm=True)",
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt removed_count, before_count, after_count",
    params=(
        Param("confirm", bool, default=False, description="Muss explizit True sein, sonst wird nichts gelöscht"),
        *_BROWSER_PARAMS,
    ),
)
async def draw_remove_all_drawings(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    if overrides.get("confirm") is not True:
        return build_result(
            False,
            "confirm_required",
            data={"detail": "confirm=True ist Pflicht, um alle Zeichnungen zu entfernen -- nichts wurde geloescht"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before = await _list_shapes(client)
        if before is None:
            return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste vor dem Leeren nicht lesbar"})
        before_count = len(before)

        result = await client.evaluate(render_js("chart_draw_clear"))
        if not result.get("ok"):
            return build_result(False, "clear_failed", data={"detail": result.get("error", "")})

        after = await _list_shapes(client)
        if after is None:
            return build_result(False, "chart_state_unavailable", data={"detail": "Zeichnungsliste nach dem Leeren nicht lesbar"})
        after_count = len(after)
        if after_count != 0:
            # Postcondition-Pruefung statt reiner Diff-Pruefung: das Ziel von
            # "alle loeschen" ist ein leerer Chart, nicht zwingend eine
            # Aenderung -- war der Chart schon leer, ist das ebenfalls Erfolg.
            return build_result(
                False, "clear_failed", data={"detail": "Zeichnungen nach removeAllShapes() noch vorhanden", "remaining": after_count}
            )

        return build_result(
            True,
            "ok",
            data={"removed_count": before_count, "before_count": before_count, "after_count": 0},
            side_effects=["alle_zeichnungen_entfernt"] if before_count else [],
        )
