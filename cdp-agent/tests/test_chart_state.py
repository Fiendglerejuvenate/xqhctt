# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`chart_get_state` -- Kontraktform und Entscheidungslogik, ohne echten Browser.
Ob die injizierten JS-Pfade (`activeChart()`, `dataSources()`)
in der echten Seite greifen, beweist erst `test_chart_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import chart_state

READY_STATE = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [{"id": "9MwEkq", "name": "Volatility Bands", "visible": True}],
    "bar_count": 300,
    "symbol_resolved": True,
    "error_card_present": False,
    "layout": {"id": 12345, "name": "Testlayout", "url": "aBcDeFgH"},
}


def _patch_resolver(monkeypatch, client, *, failure=None) -> None:
    async def fake_resolver(overrides, *, config=None):
        return (None, config, failure) if failure is not None else (client, config, None)

    monkeypatch.setattr(chart_state, "resolve_chart_client", fake_resolver)


def test_chart_get_state_liefert_symbol_timeframe_typ_und_studies(monkeypatch) -> None:
    client = ScriptedClient([READY_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_state.chart_get_state({}))

    assert result["ok"] is True
    assert result["status"] == "ok"
    assert result["data"]["symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["resolution"] == "1D"
    assert result["data"]["chart_type"] == 9
    assert result["data"]["indicators"] == READY_STATE["studies"]
    assert result["data"]["bar_count"] == 300
    assert result["data"]["symbol_resolved"] is True
    # Kontraktform vollstaendig.
    assert set(result) == {"ok", "status", "warnings", "side_effects", "data"}


def test_chart_get_state_nennt_das_geladene_layout(monkeypatch) -> None:
    """Das Layout-Feld ist die einzige Auskunft darueber, auf WELCHEM Layout
    ein Folgeaufruf landen wuerde -- ohne sie arbeitet ein Aufrufer unbemerkt
    auf einem fremden Layout des Nutzers, waehrend jedes schreibende Tool
    `ok: true` meldet. Feldgleich mit dem STANDARD-SET von `tv_layout_list`
    (id/name/url), nicht dessen Vollform, damit beides ohne Uebersetzung
    zusammenpasst."""
    client = ScriptedClient([READY_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_state.chart_get_state({}))

    assert result["data"]["layout"] == {"id": 12345, "name": "Testlayout", "url": "aBcDeFgH"}


def test_chart_get_state_layout_ist_none_wenn_der_chart_an_keines_gebunden_ist(monkeypatch) -> None:
    """Ein ungespeicherter Chart haengt an keinem Layout -- das ist eine
    Aussage, kein Fehler: `ok` bleibt wahr, das Feld steht auf `None`."""
    ungebunden = {**READY_STATE, "layout": None}
    client = ScriptedClient([ungebunden])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_state.chart_get_state({}))

    assert result["ok"] is True
    assert result["data"]["layout"] is None


def test_chart_get_state_meldet_fehlschlag_ohne_ausnahme_wenn_api_fehlt(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_state.chart_get_state({}))

    assert result["ok"] is False
    assert result["status"] == "chart_state_unavailable"


def test_chart_get_state_reicht_setup_fehlschlag_unveraendert_durch(monkeypatch) -> None:
    """Scheitert `tv_system_ensure_chart_session_ready` (z. B. kein Browser), meldet das Tool denselben
    Grund, statt selbst einen zu erfinden oder eine Ausnahme zu werfen."""
    failure = {
        "ok": False,
        "status": "browser_not_running",
        "warnings": [],
        "side_effects": [],
        "data": {"detail": "kein Prozess"},
    }
    _patch_resolver(monkeypatch, ScriptedClient([]), failure=failure)

    result = asyncio.run(chart_state.chart_get_state({}))

    assert result == failure


def test_read_chart_state_reicht_fehlendes_ergebnis_als_ok_false_durch() -> None:
    """`client.evaluate()` liefert `None` (kein Snapshot) -- kein Absturz."""
    client = ScriptedClient([None])

    result = asyncio.run(chart_state.read_chart_state(client))

    assert result == {"ok": False}
