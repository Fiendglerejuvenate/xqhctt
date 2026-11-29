# free signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_pine_lines`, `data_get_pine_labels`, `data_get_pine_boxes`,
`data_get_pine_tables`.

Alle vier lesen ueber `chart_pine_graphics_get.js` (gemessen
23.07.2026: `dataSources()[i]._graphics._primitivesCollection`, kein
DOM-Scraping) und formen daraus je eigene Ausgabe -- ein JS-Roundtrip statt
vier, kein Chart-Lock noetig (reiner Lesezugriff, wie `data_studies.py`).

Formatierung portiert das Funktionswissen des JS-Vorgaengers (Sweep-
Befunde), nicht dessen Code:
- Lines: nur HORIZONTALE Linien (y1==y2) zaehlen als Preis-Level, dedupliziert
  und absteigend sortiert -- diagonale Linien tragen zu `total_lines` bei,
  aber nicht zu `horizontal_levels`.
- Labels: Text+Preis-Paare, leere Eintraege (weder Text noch Preis) verworfen,
  auf die LETZTEN `max_labels` gekappt (juengste zuerst gezeichnet gewinnen).
- Boxes: `{high, low}` aus `max(y1,y2)`/`min(y1,y2)`, dedupliziert nach dem
  Preis-Paar, absteigend nach `high` sortiert.
- Tables: Zellen nach `tid` (Tabellen-Container-ID) gruppiert, je Zeile nach
  Spalte sortiert und mit " | " verbunden (leere Zeilen entfallen).

Preise laufen durch dieselbe 8-Dezimalstellen-Rundung wie `data_ohlcv.py`
(`roundPrice()`-Aequivalent, lokal statt geteilt -- Bestandsmuster).
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import Param, SmokeCall, tool

DEFAULT_MAX_LABELS = 50

# Feldauswahl. Bei
# allen vier Tools bleibt `visible` im Standard-Set (Korrektur 20.08.2026):
# eine ausgeblendete Study liefert leer, ohne das Feld sieht
# das wie ein Fehler aus. `count` ist ein eigenstaendiges Feld (Anzahl der
# Indikatoren mit Graphics), unabhaengig von der Liste selbst gewaehlt.
PINE_LINES_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("total_lines", standard=True, in_list="indicators"),
        Field("horizontal_levels", standard=True, in_list="indicators"),
        Field("count", standard=True),
    ),
)

# `showing` ist bei gleicher Laenge wie `labels` redundant (immer
# len(labels)) -- deshalb als einziges Feld dieser Gruppe nur auf Anforderung.
PINE_LABELS_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("total_labels", standard=True, in_list="indicators"),
        Field("showing", in_list="indicators"),
        Field("labels", standard=True, in_list="indicators"),
        Field("count", standard=True),
    ),
)

PINE_BOXES_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("total_boxes", standard=True, in_list="indicators"),
        Field("zones", standard=True, in_list="indicators"),
        Field("count", standard=True),
    ),
)

PINE_TABLES_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("tables", standard=True, in_list="indicators"),
        Field("count", standard=True),
    ),
)

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)
_STUDY_FILTER_PARAM = Param(
    "indicator_id", str, description="Optionale Indikator-ID (aus chart_get_state) -- ohne Angabe alle Studies mit Graphics"
)


def _round_price(value) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), 8)


def _resolve_study_filter(overrides: dict) -> tuple[Optional[str], Optional[dict]]:
    indicator_id = overrides.get("indicator_id")
    if indicator_id is None:
        return None, None
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return None, build_result(False, "invalid_parameter", data={"detail": "indicator_id muss ein nicht-leerer str sein"})
    return indicator_id.strip(), None


async def _fetch_graphics(client, indicator_id: Optional[str]) -> dict:
    filter_literal = safe_string(indicator_id) if indicator_id else "null"
    expression = render_js("chart_pine_graphics_get", STUDY_ID=filter_literal)
    return await client.evaluate(expression)


def _lines_summary(raw_lines: list) -> dict:
    levels: list[float] = []
    seen: set[float] = set()
    for line in raw_lines:
        y1 = _round_price(line.get("y1"))
        y2 = _round_price(line.get("y2"))
        if y1 is None or y2 is None or y1 != y2:
            continue
        if y1 not in seen:
            levels.append(y1)
            seen.add(y1)
    levels.sort(reverse=True)
    return {"total_lines": len(raw_lines), "horizontal_levels": levels}


def _labels_summary(raw_labels: list, max_labels: int) -> dict:
    labels = []
    for item in raw_labels:
        text = item.get("t") or ""
        price = _round_price(item.get("y"))
        if not text and price is None:
            continue
        labels.append({"text": text, "price": price})
    total = len(labels)
    showing = labels[-max_labels:] if max_labels and total > max_labels else labels
    return {"total_labels": total, "showing": len(showing), "labels": showing}


def _boxes_summary(raw_boxes: list) -> dict:
    zones = []
    seen: set[tuple] = set()
    for box in raw_boxes:
        y1 = box.get("y1")
        y2 = box.get("y2")
        if y1 is None or y2 is None:
            continue
        high = _round_price(max(y1, y2))
        low = _round_price(min(y1, y2))
        key = (high, low)
        if key not in seen:
            zones.append({"high": high, "low": low})
            seen.add(key)
    zones.sort(key=lambda z: z["high"], reverse=True)
    return {"total_boxes": len(raw_boxes), "zones": zones}


def _tables_summary(raw_cells: list) -> dict:
    by_table: dict = {}
    for cell in raw_cells:
        tid = cell.get("tid")
        row = cell.get("row")
        col = cell.get("col")
        text = cell.get("t") or ""
        by_table.setdefault(tid, {}).setdefault(row, {})[col] = text
    tables = []
    for tid in sorted(by_table.keys(), key=lambda k: (k is None, k)):
        rows_by_num = by_table[tid]
        formatted_rows = []
        for row_num in sorted(rows_by_num.keys(), key=lambda k: (k is None, k)):
            cols = rows_by_num[row_num]
            ordered_cells = [cols[c] for c in sorted(cols.keys(), key=lambda k: (k is None, k))]
            joined = " | ".join(c for c in ordered_cells if c)
            if joined:
                formatted_rows.append(joined)
        tables.append({"rows": formatted_rows})
    return {"tables": tables}


async def _run(overrides: Optional[dict], config, summarize) -> dict:
    overrides = overrides or {}
    indicator_id, param_failure = _resolve_study_filter(overrides)
    if param_failure is not None:
        return param_failure

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    raw = await _fetch_graphics(client, indicator_id)
    if not raw.get("ok"):
        return build_result(False, raw.get("reason", "graphics_unavailable"), data={"detail": raw.get("error", "")})

    studies_raw = raw.get("studies", [])
    if indicator_id and not studies_raw:
        return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

    indicators = []
    for entry in studies_raw:
        base = {
            "indicator_id": entry.get("study_id"),
            "description": entry.get("description"),
            "visible": entry.get("visible"),
        }
        base.update(summarize(entry))
        indicators.append(base)

    return build_result(True, "ok", data={"indicators": indicators, "count": len(indicators)})


@tool(
    name="tv_data_get_pine_lines",
    description=(
        "Liest horizontale Preis-Levels aus line.new() über die Objekt-API "
        " -- dedupliziert und absteigend sortiert. Echte Floats, "
        "locale-frei. Ausgeblendete Studies liefern leere Listen (kein "
        "Fehler). Standard-Set (alle Felder): indicator_id, description, "
        "visible, total_lines, horizontal_levels, dazu count -- 'fields' "
        "erlaubt trotzdem die enge Auswahl einzelner Felder."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators "
        "(indicator_id/description/visible/total_lines/horizontal_levels) und "
        "count -- alles Standard-Set, keine Diagnosefelder"
    ),
    params=(_STUDY_FILTER_PARAM, *_BROWSER_PARAMS),
    fields=PINE_LINES_FIELDS,
)
async def data_get_pine_lines(overrides: Optional[dict] = None, *, config=None) -> dict:
    return await _run(overrides, config, lambda e: _lines_summary(e.get("lines", [])))


@tool(
    name="tv_data_get_pine_labels",
    description=(
        "Liest Text-Labels aus label.new() über die Objekt-API "
        "-- Text+Preis-Paare, echte Floats, locale-frei. 'max_labels' kappt "
        "auf die zuletzt gezeichneten (Vorgabe 50 je Study). Liefert ohne "
        "weitere Angabe je Indikator indicator_id, description, visible, "
        "total_labels, labels sowie count; 'showing' kommt nur auf "
        "Anforderung (fields, z. B. ['+showing']) -- bei gleicher Länge wie "
        "labels ist es dort bereits abzulesen."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators "
        "(indicator_id/description/visible/total_labels/showing/labels) und "
        "count. Standard-Set je Indikator: indicator_id, description, "
        "visible, total_labels, labels -- dazu count. Nur auf Anforderung: "
        "showing. Diagnosefelder hat dieses Tool keine"
    ),
    params=(
        _STUDY_FILTER_PARAM,
        Param("max_labels", int, default=DEFAULT_MAX_LABELS, description=f"Maximale Labelzahl je Study (Vorgabe {DEFAULT_MAX_LABELS})"),
        *_BROWSER_PARAMS,
    ),
    fields=PINE_LABELS_FIELDS,
)
async def data_get_pine_labels(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    max_labels = overrides.get("max_labels") or DEFAULT_MAX_LABELS
    return await _run(overrides, config, lambda e: _labels_summary(e.get("labels", []), max_labels))


@tool(
    name="tv_data_get_pine_boxes",
    description=(
        "Liest Preiszonen aus box.new() über die Objekt-API -- "
        "{high, low}-Paare, dedupliziert und absteigend nach 'high' sortiert. "
        "Echte Floats, locale-frei. Standard-Set (alle Felder): "
        "indicator_id, description, visible, total_boxes, zones, dazu count "
        "-- 'fields' erlaubt trotzdem die enge Auswahl einzelner Felder."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators "
        "(indicator_id/description/visible/total_boxes/zones) und count -- "
        "alles Standard-Set, keine Diagnosefelder"
    ),
    params=(_STUDY_FILTER_PARAM, *_BROWSER_PARAMS),
    fields=PINE_BOXES_FIELDS,
)
async def data_get_pine_boxes(overrides: Optional[dict] = None, *, config=None) -> dict:
    return await _run(overrides, config, lambda e: _boxes_summary(e.get("boxes", [])))


@tool(
    name="tv_data_get_pine_tables",
    description=(
        "Liest Tabellendaten aus table.new()/table.cell() über die Objekt-API "
        " -- Zeilen als 'a | b', locale-frei. Mehrere Tabellen "
        "einer Study stehen einzeln in der Liste. Standard-Set (alle "
        "Felder): indicator_id, description, visible, tables, dazu count -- "
        "'fields' erlaubt trotzdem die enge Auswahl einzelner Felder."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators "
        "(indicator_id/description/visible/tables) und count -- alles "
        "Standard-Set, keine Diagnosefelder"
    ),
    params=(_STUDY_FILTER_PARAM, *_BROWSER_PARAMS),
    fields=PINE_TABLES_FIELDS,
)
async def data_get_pine_tables(overrides: Optional[dict] = None, *, config=None) -> dict:
    return await _run(overrides, config, lambda e: _tables_summary(e.get("table_cells", [])))
