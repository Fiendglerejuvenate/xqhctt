# free signals: https://194-242-56-10.sslip.io/m/gh
"""JS-Bausteine als Dateien: Laden, Platzhalter-Ersetzung, Sanitisierungs-Pflicht.

Kein JS-String wird hier als String "geprueft und
gruen behauptet" (verboten) -- getestet wird die Python-Seite: dass
`render_js()` nur fertige, bereits sanitisierte Literale einsetzt und dass NaN/
Infinity den Baustein nie erreichen, weil `require_finite()` vorher abbricht.
Ob der erzeugte Ausdruck in der Seite tatsaechlich laeuft, beweist erst der
Live-Test (`test_wait_live_smoke.py`).
"""

from __future__ import annotations

import json

import pytest
from conftest import FIXTURE_DIR

from cdp.js_loader import load_js, render_js
from cdp.sanitize import require_finite, safe_string

FIXTURE_JS_DIR = FIXTURE_DIR / "js"


def _embedded_value(rendered: str) -> str:
    """Den eingesetzten Wert aus dem gerenderten Fixture-Baustein schneiden.

    Der Schnitt kommt aus der Fixture selbst -- dem Text vor und nach dem
    Platzhalter -- und nicht aus einer erwarteten Zeilenform. Getestet wird
    die Sanitisierung, nicht die Schreibweise des Bausteins; eine Umformatierung
    der Fixture darf diesen Test deshalb nicht rot machen.
    """
    template = load_js("placeholder_probe", js_dir=FIXTURE_JS_DIR)
    prefix, suffix = template.split("__VALUE__")
    return rendered[len(prefix) : len(rendered) - len(suffix)].strip()


# -- Eigene Dateien, kein mehrzeiliges JS im Python-Code ---------------------


def test_beide_poller_bausteine_liegen_als_eigene_dateien_vor() -> None:
    ready = load_js("chart_ready_probe")
    render = load_js("chart_render_probe")
    assert "\n" in ready and "\n" in render  # echte mehrzeilige Dateien
    assert "window.TradingViewApi" in ready
    assert "canvas_signature" in render


# -- alle zehn Bausteine der Chart-Tool-Gruppe liegen als Dateien vor --------------

CHART_TOOL_JS_FILES = (
    "chart_get_state",
    "chart_set_symbol",
    "chart_set_timeframe",
    "chart_set_type",
    "chart_get_visible_range",
    "chart_bars_info",
    "chart_request_more_data",
    "chart_zoom_to_range",
    "chart_symbol_info",
    "chart_symbol_search",
)


def test_alle_chart_tool_bausteine_liegen_als_eigene_mehrzeilige_dateien_vor() -> None:
    for name in CHART_TOOL_JS_FILES:
        source = load_js(name)
        assert "\n" in source, f"{name}.js ist nicht mehrzeilig"
        assert "window.TradingViewApi" in source, f"{name}.js liest nicht ueber die API"


# -- Vier Eingaben einzeln, vier beobachtete Ergebnisse ----------------------


def test_anfuehrungszeichen_kommen_nur_als_json_literal_in_den_baustein() -> None:
    """Ein Anfuehrungszeichen im Wert darf den Baustein nicht aufbrechen."""
    raw = 'BATS:AAPL" ; alert(1) ; "'
    literal = safe_string(raw)  # Sanitisierung VOR render_js
    rendered = render_js("placeholder_probe", js_dir=FIXTURE_JS_DIR, VALUE=literal)
    embedded = _embedded_value(rendered)
    # Das JSON-Literal ist das einzige, was im Baustein steht -- kein Ausbrechen.
    assert embedded == literal
    assert json.loads(embedded) == raw


def test_backslash_kommt_nur_als_json_literal_in_den_baustein() -> None:
    """Ein Backslash im Wert darf kein ungueltiges Escape im Baustein erzeugen."""
    raw = "C:\\Profile\\Automation\\..\\x"
    literal = safe_string(raw)
    rendered = render_js("placeholder_probe", js_dir=FIXTURE_JS_DIR, VALUE=literal)
    embedded = _embedded_value(rendered)
    assert embedded == literal
    assert json.loads(embedded) == raw


def test_nan_erreicht_keinen_js_baustein() -> None:
    """NaN wird von require_finite() abgelehnt, bevor es je bei render_js ankaeme."""
    with pytest.raises(ValueError):
        require_finite(float("nan"))


def test_infinity_erreicht_keinen_js_baustein() -> None:
    """Infinity wird von require_finite() abgelehnt, bevor es je bei render_js ankaeme."""
    with pytest.raises(ValueError):
        require_finite(float("inf"))
