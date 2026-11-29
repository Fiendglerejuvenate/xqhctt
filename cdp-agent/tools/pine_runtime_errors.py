"""`tv_pine_get_runtime_errors`.

Schliesst die Luecke aus: ein Pine-Skript kann sauber
kompilieren und trotzdem beim Rechnen scheitern (Array-Zugriff ausserhalb der
Grenzen, `runtime.error()`, ungueltige `request.*`-Aufrufe). `pine_get_compile_errors`
liest nur die Monaco-Marker (Compile-Zeit) und sieht das nicht; die Editor-
Konsole enthaelt den Fehler ebenfalls nicht (gemessen --
`pine_get_console` bleibt deshalb verworfen).

Gemessen (24.07.2026): `dataSources()[i].status()` liefert strukturiert und
locale-frei `{type: 2}` im Normalfall bzw. `{type: 3, errorDescription: {error,
ctx, stack_trace, title}}` im Fehlerfall. `error` ist eine Vorlage mit
`{platzhalter}`-Stellen (z. B. "Error on bar {bar_index}: In
'array.{funcName}()' function. Index {index} is out of bounds..."), deren
Werte in `ctx` liegen -- `_resolve_message()` setzt sie ein.

**Korrigierte Messung (24.07.2026, Nacharbeit gegen den echten
Live-Pfad):** die urspruengliche-Frage-10-Notiz zeichnete `code` als
Geschwisterfeld von `error`/`ctx` auf (`errorDescription.code`). Der echte
Live-Aufruf (`pine_set_editor_source` -> `pine_compile_and_add_to_chart` -> dieser Weg, RE10045) zeigt
`code` tatsaechlich ALS TEIL VON `ctx` (`errorDescription.ctx.code`), es gibt
KEIN `errorDescription.code`. `_build_entry()` liest deshalb beide moeglichen
Stellen (`errorDescription.code` zuerst, sonst `ctx.code`) -- robust gegen
beide Formen, ohne die fruehere Notiz blind zu uebernehmen.

Ausgeblendete Studies (`visible:false`) liefern gemessen WEDER type 2 NOCH
type 3, sondern `{type: 0}` -- kein belegbarer fehlerfreier Zustand. Jeder
`status.type`, der nicht 2 oder 3 ist, bleibt deshalb `has_runtime_error:
null` (kein stilles `false`,-Regel) -- das deckt den ausgeblendeten Fall
strukturell ab, ohne extra auf `visible` zu verzweigen.

Reiner Lesezugriff wie `data_studies.py` (Vorbild): kein Chart-Lock, keine
Sichtbarkeitsaenderung, `side_effects` bleibt leer.

**Der Zeitpunkt gehoert dem Aufrufer, und `false` ist eine Momentaufnahme.**
Dieser Weg liest den Zustand, den TradingView
GERADE fuehrt. Ein Laufzeitfehler entsteht aber erst, waehrend das Skript
ueber die Kerzen rechnet -- wie lange das dauert, haengt am Skript (Schleifen,
`request.security`, Historienlaenge) und ist vorher unbekannt. Ob ein noch
rechnendes Skript hier schon `type 2` meldet oder etwas anderes, ist NICHT
gemessen; `has_runtime_error: false` belegt deshalb "im Moment der Abfrage
kein Fehler eingetragen" und nicht "das Skript ist fehlerfrei
durchgelaufen". Wer sicher gehen will, fragt erneut. Genau deshalb haengt
dieser Weg nicht mehr automatisch an `pine_compile_and_add_to_chart` (s.
dortiger Moduldocstring): eine Automatik muesste raten, wann sie fragt, und
haette ihr Schweigen als Freibrief ausgegeben.
"""

from __future__ import annotations

import re
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool

# Gemessen 24.07.2026, s. Moduldocstring (dataSources()[i].status().type).
STATUS_TYPE_NORMAL = 2
STATUS_TYPE_RUNTIME_ERROR = 3

# Feldauswahl.
# `visible` bleibt Standard-Set (Korrektur 20.08.2026): eine
# ausgeblendete Study liefert leer -- ohne das Feld sieht das wie ein Fehler
# aus. `raw` ist die unverarbeitete Rohantwort hinter code/message/line --
# beschreibt die interne Darstellung, kein zusaetzliches Fachdatum.
RUNTIME_ERRORS_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("has_runtime_error", standard=True, in_list="indicators"),
        Field("code", standard=True, in_list="indicators"),
        Field("message", standard=True, in_list="indicators"),
        Field("line", standard=True, in_list="indicators"),
        Field("raw", kind=DIAGNOSTIC, in_list="indicators"),
        Field("count", standard=True),
    ),
)

_PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")


def _resolve_message(template: Optional[str], ctx: Optional[dict]) -> Optional[str]:
    """Setzt `{funcName}`/`{index}`/`{size}`/... aus `ctx` in die
    Fehlermeldung ein. Ein Platzhalter ohne passenden Schluessel in `ctx`
    bleibt woertlich stehen -- lieber sichtbar als eine Ausnahme oder eine
    erfundene Fuellung; fuer den gemessenen RE10045-Fall deckt `ctx` alle in
    `error` verwendeten Platzhalter ab."""
    if not template:
        return template
    ctx = ctx or {}
    return _PLACEHOLDER_RE.sub(lambda m: str(ctx.get(m.group(1), m.group(0))), template)


def _extract_line(stack_trace) -> Optional[int]:
    """Zeilennummer aus dem ersten Stack-Frame (`p`) -- gemessen: ein
    einfacher Laufzeitfehler traegt genau einen Frame (`{n: "#main", p:
    <Zeile>}`)."""
    if not stack_trace:
        return None
    first = stack_trace[0]
    return first.get("p") if isinstance(first, dict) else None


def _build_entry(raw: dict) -> dict:
    """Uebersetzt einen rohen `status()`-Eintrag in den Tool-Kontrakt --
    Rohfelder bleiben unter `raw` unveraendert erhalten."""
    status = raw.get("status") or {}
    status_type = status.get("type")

    entry = {
        "indicator_id": raw.get("study_id"),
        "description": raw.get("description"),
        "visible": raw.get("visible"),
        "has_runtime_error": None,
        "code": None,
        "message": None,
        "line": None,
        "raw": status,
    }

    if status_type == STATUS_TYPE_NORMAL:
        entry["has_runtime_error"] = False
    elif status_type == STATUS_TYPE_RUNTIME_ERROR:
        entry["has_runtime_error"] = True
        error_description = status.get("errorDescription") or {}
        ctx = error_description.get("ctx") or {}
        # Live gemessen (s. Moduldocstring, Korrektur): 'code' liegt IN ctx,
        # nicht daneben -- errorDescription.get("code") bleibt als Fallback,
        # falls eine andere Fehlerart es doch als Geschwisterfeld liefert.
        entry["code"] = error_description.get("code", ctx.get("code"))
        entry["message"] = _resolve_message(error_description.get("error"), ctx)
        entry["line"] = _extract_line(error_description.get("stack_trace"))
    # jeder andere type (gemessen: 0 bei visible:false) bleibt
    # has_runtime_error:null -- nicht belegbar fehlerfrei, kein Rateergebnis.

    return entry


async def _fetch_status_entries(client, indicator_id: Optional[str]) -> dict:
    """Ruft den JS-Baustein auf einem bereits verbundenen Client auf."""
    filter_literal = safe_string(indicator_id) if indicator_id else "null"
    expression = render_js("pine_runtime_errors_get", STUDY_ID=filter_literal)
    return await client.evaluate(expression)


@tool(
    name="tv_pine_get_runtime_errors",
    description=(
        "Liest Pine-LAUFZEITfehler über die Roh-Objekt-API "
        "(dataSources()[i].status()), locale-frei -- deckt die Lücke, die "
        "pine_get_compile_errors (nur Compile-Zeit-Marker) und die Editor-Konsole "
        "beide nicht sehen. Liefert je Studie 'has_runtime_"
        "error'; im Fehlerfall zusätzlich 'code', eine aufgelöste "
        "Fehlermeldung (Platzhalter aus 'ctx' eingesetzt) und 'line' aus dem "
        "Stack-Trace. Ausgeblendete Studies liefern gemessen weder type 2 "
        "noch type 3 -- 'has_runtime_error' bleibt dort 'null' statt eines "
        "erratenen 'false'. Optional auf eine Study per 'indicator_id' "
        "einschränken (Indikator-ID aus chart_get_state). ZEITPUNKT "
        "BEACHTEN: gelesen wird der Zustand im Moment der Abfrage. Ein "
        "Laufzeitfehler entsteht erst, während TradingView das Skript über "
        "die Kerzen rechnet, und wie lange das dauert, ist vorher unbekannt "
        "-- 'has_runtime_error: false' heißt 'jetzt kein Fehler "
        "eingetragen', nicht 'fehlerfrei durchgelaufen'. Direkt nach dem "
        "Kompilieren aufgerufen kann der Weg einen Fehler also noch nicht "
        "sehen; im Zweifel erneut fragen. Liefert ohne weitere Angabe je "
        "Indikator indicator_id, description, visible, has_runtime_error, "
        "code, message und line, dazu count; die unveränderten Rohfelder "
        "(raw) kommen nur auf Anforderung (fields, z. B. ['+raw'])."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators "
        "(indicator_id/description/visible/has_runtime_error/code/message/line/raw), "
        "count. Standard-Set je Indikator: indicator_id, description, "
        "visible, has_runtime_error, code, message, line -- dazu count. "
        "Diagnosefeld (nur auf Anforderung): raw"
    ),
    params=(
        Param("indicator_id", str, description="Optionale Indikator-ID -- ohne Angabe alle Study-Quellen"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=RUNTIME_ERRORS_FIELDS,
)
async def pine_get_runtime_errors(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if indicator_id is not None and (not isinstance(indicator_id, str) or not indicator_id.strip()):
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id muss, wenn angegeben, ein nicht-leerer str sein"})
    indicator_id = indicator_id.strip() if indicator_id else None

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    result = await _fetch_status_entries(client, indicator_id)
    if not result.get("ok"):
        return build_result(False, result.get("reason", "runtime_errors_unavailable"), data={"detail": result.get("error", "")})

    raw_studies = result.get("studies", [])
    if indicator_id and not raw_studies:
        return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

    indicators = [_build_entry(raw) for raw in raw_studies]
    return build_result(True, "ok", data={"indicators": indicators, "count": len(indicators)})
