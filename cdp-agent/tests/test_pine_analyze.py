"""`pine_lint_source_text_offline` -- reine Python-Logik, kein Browser noetig."""

from __future__ import annotations

import asyncio

from tools import pine_analyze


def test_analyze_findet_array_zugriff_ausserhalb_der_grenzen() -> None:
    source = "//@version=6\nindicator('x')\narr = array.new_float(3)\nv = array.get(arr, 5)\n"

    result = pine_analyze.analyze_source(source)

    assert result["issue_count"] == 1
    assert result["diagnostics"][0]["severity"] == "error"
    assert "5" in result["diagnostics"][0]["message"]


def test_analyze_array_zugriff_innerhalb_der_grenzen_ist_sauber() -> None:
    source = "//@version=6\narr = array.new_float(3)\nv = array.get(arr, 2)\n"

    result = pine_analyze.analyze_source(source)

    assert result["issue_count"] == 0


def test_analyze_first_last_auf_leerem_array_ist_warnung_nicht_fehler() -> None:
    source = "//@version=6\narr = array.new_float(0)\nv = arr.first()\n"

    result = pine_analyze.analyze_source(source)

    assert result["issue_count"] == 1
    assert result["diagnostics"][0]["severity"] == "warning"


def test_analyze_strategy_ohne_deklaration_ist_fehler() -> None:
    source = '//@version=6\nindicator("x")\nstrategy.entry("long", strategy.long)\n'

    result = pine_analyze.analyze_source(source)

    assert any(d["severity"] == "error" and "strategy" in d["message"] for d in result["diagnostics"])


def test_analyze_strategy_mit_deklaration_ist_sauber() -> None:
    source = 'strategy("x")\nstrategy.entry("long", strategy.long)\n'

    result = pine_analyze.analyze_source(source)

    assert result["issue_count"] == 0


def test_analyze_alte_version_ist_info_nicht_fehler() -> None:
    source = "//@version=3\nstudy('x')\n"

    result = pine_analyze.analyze_source(source)

    assert any(d["severity"] == "info" for d in result["diagnostics"])
    assert not any(d["severity"] == "error" for d in result["diagnostics"])


def test_analyze_v6_ohne_befunde() -> None:
    source = '//@version=6\nindicator("smoke")\nplot(close)\n'

    result = pine_analyze.analyze_source(source)

    assert result["issue_count"] == 0
    assert result["diagnostics"] == []


# -- Tool-Wrapper: Kontrakt, keine Browser-Beruehrung -------------------------


def test_pine_analyze_tool_liefert_kontrakt_ohne_browserzugriff() -> None:
    result = asyncio.run(pine_analyze.pine_lint_source_text_offline({"source": '//@version=6\nindicator("x")\nplot(close)'}))

    assert result["ok"] is True, result
    assert result["data"]["issue_count"] == 0
    assert result["side_effects"] == []


def test_pine_analyze_lehnt_leeren_quelltext_ab() -> None:
    result = asyncio.run(pine_analyze.pine_lint_source_text_offline({"source": "   "}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_pine_analyze_lehnt_fehlenden_quelltext_ab() -> None:
    result = asyncio.run(pine_analyze.pine_lint_source_text_offline({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
