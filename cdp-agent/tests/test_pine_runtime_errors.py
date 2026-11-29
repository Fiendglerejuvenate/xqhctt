"""`pine_get_runtime_errors` -- Laufzeitfehler ueber
`dataSources()[i].status()`, locale-frei, ohne echten Browser. Der reale
Lesepfad (`s.status()` liefert wirklich `{type:2}`/`{type:3}`/`{type:0}` bei
ausgeblendeten Studies) ist live gemessen (s. `tools/pine_runtime_errors.py`-
Moduldocstring) und wird durch `test_pine_live_smoke.py::test_live_pine_get_runtime_errors_*`
bewiesen -- hier wird ausschliesslich die Interpretationslogik (`_build_entry`,
`_resolve_message`, `_extract_line`) und das Tool-Verhalten (Filter,
study_not_found, side_effects) geprueft.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_runtime_errors


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_runtime_errors, "resolve_chart_client", fake_resolver)


# Live gemessen (24.07.2026, gegen den echten
# Werkzeug-Pfad, RE10045): `code` liegt IN `ctx`, nicht als Geschwisterfeld
# von `error` (Korrektur der urspruenglichen Notiz, s.
# `tools/pine_runtime_errors.py`-Moduldocstring). `error` traegt zusaetzlich
# den `{bar_index}`-Platzhalter.
_ERROR_STATUS = {
    "type": 3,
    "errorDescription": {
        "error": "Error on bar {bar_index}: In 'array.{funcName}()' function. Index {index} is out of bounds, array size is {size}.",
        "ctx": {"funcName": "get", "index": 5, "code": "RE10045", "size": 0, "bar_index": 0},
        "stack_trace": [{"n": "#main", "p": 4}],
        "title": "Runtime error",
        "showReportItButton": False,
    },
}

# Hypothetische Form aus der urspruenglichen (unkorrigierten)-Notiz --
# deckt den Fallback in `_build_entry()` ab, falls eine andere Fehlerart
# `code` doch als Geschwisterfeld liefert.
_ERROR_STATUS_SIBLING_CODE = {
    "type": 3,
    "errorDescription": {
        "code": "RE99999",
        "error": "Ein anderer Fehler.",
        "ctx": {},
        "stack_trace": [{"n": "#main", "p": 1}],
        "title": "Runtime error",
    },
}


# -- _resolve_message: Platzhalter-Aufloesung, isoliert ------------------------


def test_resolve_message_setzt_alle_platzhalter_aus_ctx_ein() -> None:
    template = "In 'array.{funcName}()' function. Index {index} is out of bounds, array size is {size}."
    ctx = {"funcName": "get", "index": 5, "size": 0, "bar_index": 0}

    resolved = pine_runtime_errors._resolve_message(template, ctx)

    assert resolved == "In 'array.get()' function. Index 5 is out of bounds, array size is 0."
    assert "{" not in resolved and "}" not in resolved


def test_resolve_message_ohne_ctx_laesst_unbekannten_platzhalter_stehen() -> None:
    resolved = pine_runtime_errors._resolve_message("Fehler bei {unknown}.", {})
    assert resolved == "Fehler bei {unknown}."  # kein Rateergebnis -- unveraendert sichtbar


def test_resolve_message_ohne_template_liefert_none() -> None:
    assert pine_runtime_errors._resolve_message(None, {"a": 1}) is None


# -- _extract_line ---------------------------------------------------------------


def test_extract_line_liest_p_aus_erstem_stack_frame() -> None:
    assert pine_runtime_errors._extract_line([{"n": "#main", "p": 4}]) == 4


def test_extract_line_ohne_stack_trace_liefert_none() -> None:
    assert pine_runtime_errors._extract_line([]) is None
    assert pine_runtime_errors._extract_line(None) is None


# -- _build_entry: type 2 / type 3 / unbekannt (visible:false) -----------------


def test_build_entry_type_2_ist_fehlerfrei() -> None:
    entry = pine_runtime_errors._build_entry(
        {"study_id": "BFdZ44", "description": "vwma_v4_dws", "visible": True, "status": {"type": 2}}
    )
    assert entry["has_runtime_error"] is False
    assert entry["code"] is None
    assert entry["message"] is None
    assert entry["line"] is None
    assert entry["raw"] == {"type": 2}


def test_build_entry_type_3_liefert_aufgeloeste_meldung_code_und_zeile() -> None:
    entry = pine_runtime_errors._build_entry(
        {"study_id": "NEU01", "description": "TV_MCP_LIVE_TEST_RUNTIME_ERROR", "visible": True, "status": _ERROR_STATUS}
    )
    assert entry["has_runtime_error"] is True
    assert entry["code"] == "RE10045"
    assert "{" not in entry["message"] and "}" not in entry["message"]
    assert "array.get()" in entry["message"]
    assert "Index 5" in entry["message"]
    assert "array size is 0" in entry["message"]
    assert "Error on bar 0" in entry["message"]  # bar_index-Platzhalter ebenfalls aufgeloest
    assert entry["line"] == 4
    assert entry["raw"] == _ERROR_STATUS  # Rohfelder unveraendert daneben


def test_build_entry_liest_code_notfalls_als_geschwisterfeld_von_errordescription() -> None:
    """Fallback fuer den Fall, dass 'code' NICHT in ctx liegt, sondern direkt
    auf errorDescription (die urspruengliche, unkorrigierte Notiz)."""
    entry = pine_runtime_errors._build_entry(
        {"study_id": "X", "description": "d", "visible": True, "status": _ERROR_STATUS_SIBLING_CODE}
    )
    assert entry["code"] == "RE99999"


def test_build_entry_unbekannter_status_type_bleibt_null_statt_stillem_false() -> None:
    """Gemessen (24.07.2026): ausgeblendete Studies liefern weder type 2 noch
    type 3, sondern type 0 -- kein belegbarer fehlerfreier Zustand."""
    entry = pine_runtime_errors._build_entry(
        {"study_id": "BFdZ44", "description": "vwma_v4_dws", "visible": False, "status": {"type": 0}}
    )
    assert entry["has_runtime_error"] is None
    assert entry["visible"] is False


# -- pine_get_runtime_errors: Tool-Verhalten ------------------------------------


def test_runtime_errors_ohne_study_id_liefert_alle_studies(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {"study_id": "BFdZ44", "description": "vwma_v4_dws", "visible": True, "status": {"type": 2}},
                    {"study_id": "NEU01", "description": "TV_MCP_LIVE_TEST_RUNTIME_ERROR", "visible": True, "status": _ERROR_STATUS},
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({}))

    assert result["ok"] is True, result
    assert result["side_effects"] == []  # reiner Lesezugriff
    assert result["data"]["count"] == 2
    by_id = {s["indicator_id"]: s for s in result["data"]["indicators"]}
    assert by_id["BFdZ44"]["has_runtime_error"] is False
    assert by_id["NEU01"]["has_runtime_error"] is True
    assert by_id["NEU01"]["code"] == "RE10045"


def test_runtime_errors_mit_study_id_filtert_den_injizierten_ausdruck(monkeypatch) -> None:
    client = ScriptedClient(
        [{"ok": True, "studies": [{"study_id": "BFdZ44", "visible": True, "status": {"type": 2}}]}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({"indicator_id": "BFdZ44"}))

    assert result["ok"] is True, result
    assert result["data"]["count"] == 1
    assert '"BFdZ44"' in client.expressions[0]


def test_runtime_errors_mit_study_id_ohne_treffer_meldet_study_not_found(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "studies": []}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({"indicator_id": "NOPE"}))

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


def test_runtime_errors_lehnt_leeren_study_id_string_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerem study_id")

    monkeypatch.setattr(pine_runtime_errors, "resolve_chart_client", fail_if_called)

    result = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({"indicator_id": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_runtime_errors_js_baustein_scheitert_meldet_ok_false(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_api"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({}))

    assert result["ok"] is False
    assert result["status"] == "no_api"


