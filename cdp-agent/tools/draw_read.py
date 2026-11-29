"""`tv_draw_list_drawings` / `tv_draw_get_properties` / `tv_draw_list_available_tools` -- die lesenden
Werkzeuge der Tool-Gruppe Zeichnen.

Gemessener API-Pfad (26.07.2026, Testlayout, BINANCE:BTCUSDT, 1D, ueber
`window.TradingViewApi.activeChart()`):
    - `chart.getAllShapes()` traegt und liefert `[{id, name}, ...]` -- `name`
      ist der Zeichnungstyp ("horizontal_line", "trend_line", "rectangle",
      "text"). Ein Chart ohne Zeichnungen liefert `[]`, kein Fehler.
    - FALLE 1: `getAllShapes()` liefert KEINE Punkte. Die muessen je Eintrag
      ueber `chart.getShapeById(id).getPoints()` nachgezogen werden --
      `chart_draw_list.js` tut das in EINER Injektion, nicht in N
      CDP-Roundtrips.
    - FALLE 2: `chart.getShapeById(id)` WIRFT bei unbekannter ID
      ("Error: There is no such shape") statt `null`/`undefined`/leerem
      Objekt zu liefern -- das ist der Fehlerfall, den `tv_draw_get_properties`
      in `ok:false` uebersetzt.
    - FALLE 3: die Werte aus `getPoints()`/`getProperties()` sind locale-frei
      (gemessen: gesetzt 61234.56, zurueckgelesen 61234.56, `typeof "number"`
      bei de_DE-Oberflaeche) -- keine gerenderten Anzeigestrings.
    - `getProperties()` liefert unterschiedliche Schluessel je Typ (u. a.
      horizontal_line: linecolor/textcolor/linewidth/...; rectangle:
      color/fillBackground/backgroundColor/...; text: color/backgroundColor/...).

Alle drei Tools sind rein lesend. `tv_draw_list_drawings`/`tv_draw_get_properties`
fassen den Chart an (kein Chart-Lock noetig, kein Zustandsschutz fuer eigene
Nebenwirkungen); `tv_draw_list_available_tools` liest nicht einmal den Chart -- es gibt
`draw_tools_table.DRAW_TOOLS` unveraendert zurueck, dieselbe Quelle, gegen die
`tv_draw_create_drawing` seinen `type` prueft (`draw_write.py`).
"""

from __future__ import annotations

from collections import Counter
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .draw_tools_table import DRAW_TOOLS
from .field_selection import KEYWORD_ALL, Field, FieldSpec
from .registry import Param, SmokeCall, tool

# Reihenfolge der Gruppen, wie sie in DRAW_TOOLS zuerst auftauchen -- dieselbe
# Reihenfolge, in der TradingView sie im Zeichen-Menue zeigt.
_GROUP_ORDER: tuple[str, ...] = tuple(dict.fromkeys(entry.group for entry in DRAW_TOOLS))

# Feldauswahl. `points`
# nur auf Anforderung -- wer die Liste braucht, um eine `drawing_id` zu finden,
# kommt mit id/type aus; die Koordinaten holt `tv_draw_get_properties` gezielt
# je Zeichnung. Beide bestehenden Tests, die `points` lesen, rufen die
# Kernfunktion direkt auf (bypassen die Feldauswahl) -- keine Fixture-Aenderung
# noetig.
DRAW_LIST_DRAWINGS_FIELDS = FieldSpec(
    fields=(
        Field("id", standard=True, in_list="shapes"),
        Field("type", standard=True, in_list="shapes"),
        Field("points", in_list="shapes"),
    ),
)

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)


@tool(
    name="tv_draw_list_drawings",
    description=(
        "Listet alle Zeichnungen des aktiven Charts -- je Eintrag Zeichnungs-ID "
        "und Typ. Ein Chart ohne Zeichnungen liefert eine leere Liste, kein "
        "Fehler. Liefert ohne weitere Angabe je Zeichnung id und type; die "
        "Punkte (points) kommen nur auf Anforderung (fields, z. B. "
        "['+points'] oder ['alles']) -- für eine bestimmte Zeichnung liefert "
        "tv_draw_get_properties sie ohnehin gezielt."
    ),
    side_effects="keine -- rein lesend",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data.shapes ist eine Liste von {id, type, points}. "
        "Standard-Set je Zeichnung: id, type. Nur auf Anforderung: points. "
        "Diagnosefelder hat dieses Tool keine"
    ),
    params=_BROWSER_PARAMS,
    fields=DRAW_LIST_DRAWINGS_FIELDS,
)
async def draw_list_drawings(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    result = await client.evaluate(render_js("chart_draw_list"))
    if not result.get("ok"):
        return build_result(
            False, result.get("reason", "exception"), data={"detail": result.get("error", "")}
        )

    return build_result(True, "ok", data={"shapes": result.get("shapes", [])})


@tool(
    name="tv_draw_get_properties",
    description=(
        "Liest Eigenschaften und Punkte einer Zeichnung per Zeichnungs-ID (aus "
        "tv_draw_list_drawings). Eine nicht vorhandene ID meldet ok:false mit Grund, "
        "kein leerer Erfolg."
    ),
    side_effects="keine -- rein lesend",
    smoke=SmokeCall(params={"drawing_id": "NICHT_VORHANDENE_ZEICHNUNG_XYZ123"}),
    returns="Kontrakt-Ergebnis; data trägt id, properties, points",
    params=(
        Param("drawing_id", str, required=True, description="Zeichnungs-ID (aus tv_draw_list_drawings)"),
        *_BROWSER_PARAMS,
    ),
)
async def draw_get_properties(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    drawing_id = overrides.get("drawing_id")
    if not isinstance(drawing_id, str) or not drawing_id.strip():
        return build_result(False, "invalid_parameter", data={"detail": "drawing_id ist Pflicht"})
    drawing_id = drawing_id.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    expression = render_js("chart_draw_get_properties", SHAPE_ID=safe_string(drawing_id))
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "exception"),
            data={"detail": result.get("error", ""), "drawing_id": drawing_id},
        )

    return build_result(
        True,
        "ok",
        data={
            "id": result.get("id"),
            "properties": result.get("properties"),
            "points": result.get("points"),
        },
    )


def _to_dicts(entries) -> list[dict]:
    return [
        {"group": entry.group, "label": entry.label, "type": entry.type, "points": entry.points}
        for entry in entries
    ]


def _group_summary() -> list[dict]:
    """Die sechs Gruppennamen mit ihrer Anzahl, in Menue-Reihenfolge."""
    counts = Counter(entry.group for entry in DRAW_TOOLS)
    return [{"group": name, "count": counts[name]} for name in _GROUP_ORDER]


@tool(
    name="tv_draw_list_available_tools",
    description=(
        "Liefert die Werkzeugliste für tv_draw_create_drawing, gruppiert wie im "
        "TradingView-Zeichen-Menü. Ohne group nur die sechs Gruppennamen mit ihrer "
        "Anzahl (group, count) -- nicht die 87 Einträge. Mit group=<Gruppenname> "
        "deren Werkzeuge: Gruppe, Anzeigename, type (der Wert, den "
        "tv_draw_create_drawing als type erwartet) und Punkte ('beliebig' bei "
        f"freihändigen Werkzeugen wie polyline). group={KEYWORD_ALL!r} liefert "
        "unverändert die vollständige Tabelle (87 Einträge). Eine unbekannte "
        "Gruppe meldet ok:false und nennt die sechs gültigen Namen. Dieselbe "
        "Quelle, gegen die tv_draw_create_drawing seinen type prüft -- keine "
        "zweite Liste, kein Raten des richtigen Namens."
    ),
    side_effects="keine -- liest nur die eingebaute Werkzeugliste, kein Chart-Zugriff",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; ohne group: data.groups ist eine Liste von "
        "{group, count}. Mit group (einschließlich 'alles'): data.tools ist "
        "eine Liste von {group, label, type, points}, data.count deren Anzahl."
    ),
    params=(
        Param(
            "group",
            str,
            description=(
                "Gruppenname (siehe die Gruppenliste ohne Angabe) oder "
                f"{KEYWORD_ALL!r} für die vollständige Tabelle. Ohne Angabe: "
                "nur die sechs Gruppennamen mit ihrer Anzahl."
            ),
        ),
    ),
)
async def draw_list_available_tools(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    group = overrides.get("group")
    group = group.strip() if isinstance(group, str) else ""

    if not group:
        return build_result(True, "ok", data={"groups": _group_summary()})

    if group == KEYWORD_ALL:
        tools = _to_dicts(DRAW_TOOLS)
        return build_result(True, "ok", data={"tools": tools, "count": len(tools)})

    if group not in _GROUP_ORDER:
        # Gruppennamen tragen selbst Kommas ("Linien, Kanaele, Pitchforks") --
        # ohne eigene Anfuehrungszeichen liest sich die Aufzaehlung wie acht
        # oder neun Namen statt sechs. Jeder Name deshalb einzeln in repr().
        quoted_groups = ", ".join(repr(name) for name in _GROUP_ORDER)
        return build_result(
            False,
            "unknown_group",
            data={
                "detail": (
                    f"Unbekannte Gruppe {group!r}. Gueltige Gruppen: "
                    f"{quoted_groups} -- dazu {KEYWORD_ALL!r} fuer alles."
                ),
                "requested": group,
                "known_groups": list(_GROUP_ORDER),
            },
        )

    tools = _to_dicts(entry for entry in DRAW_TOOLS if entry.group == group)
    return build_result(True, "ok", data={"tools": tools, "count": len(tools)})
