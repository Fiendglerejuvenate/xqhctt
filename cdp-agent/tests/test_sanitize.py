# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Sanitizing vor der JS-Injektion — reine Python-Logik, hier heisst gruen etwas."""

from __future__ import annotations

import json

import pytest

from cdp.sanitize import require_finite, safe_string


@pytest.mark.parametrize(
    "value",
    [
        "",
        "BATS:AAPL",
        'Anfuehrungszeichen " mitten drin',
        "Backslash \\ und \\\" kombiniert",
        "Zeilen\numbruch\r\nund\ttab",
        "Unicode: Zuercher Groesse äöüß",
        "JS-Zeilentrenner \u2028 und \u2029",
        "</script><script>alert(1)</script>",
    ],
)
def test_safe_string_bleibt_ein_einzelnes_literal(value: str) -> None:
    literal = safe_string(value)
    assert literal.startswith('"') and literal.endswith('"')
    # Das Literal muss genau den Ausgangswert zurueckliefern.
    assert json.loads(literal) == value


def test_safe_string_escapet_js_zeilentrenner() -> None:
    # U+2028/U+2029 beenden in JavaScript ein String-Literal, in JSON nicht.
    literal = safe_string("a\u2028b\u2029c")
    assert "\u2028" not in literal
    assert "\u2029" not in literal
    assert "\\u2028" in literal and "\\u2029" in literal


@pytest.mark.parametrize("value", [1, 1.5, None, ["a"], {"a": 1}, b"bytes"])
def test_safe_string_weist_nicht_strings_ab(value) -> None:
    with pytest.raises(TypeError):
        safe_string(value)


@pytest.mark.parametrize("value,expected", [(0, 0.0), (7, 7.0), (-1.5, -1.5), (1e10, 1e10)])
def test_require_finite_laesst_endliche_zahlen_durch(value, expected) -> None:
    assert require_finite(value) == expected


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_require_finite_lehnt_nan_und_infinity_ab(value) -> None:
    # Solche Werte koennen in TradingViews Cloud persistieren.
    with pytest.raises(ValueError):
        require_finite(value)


@pytest.mark.parametrize("value", [True, False, "1", None, [1]])
def test_require_finite_lehnt_nicht_zahlen_ab(value) -> None:
    with pytest.raises(TypeError):
        require_finite(value)
