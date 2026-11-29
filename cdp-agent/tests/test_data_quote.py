# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`data_get_symbol_quote_by_chart_switch` -- Kontraktform, Rollback-Logik und Lock ohne echten Browser.
Ob das Symbolwechseln in der echten Seite greift und ob zwei
gleichzeitige Aufrufe wirklich seriell laufen, beweist erst
`test_data_live_smoke.py`.

`ScriptedClient` spult die `evaluate()`-Aufrufe in der bekannten Reihenfolge
ab, wie in `tests/test_chart_control.py`: chart_get_state.js
(Zustand lesen) -> [chart_set_symbol.js, ready-Poller(2x), chart_get_state.js
Rueckleseung] (nur bei Fremdsymbol) -> chart_quote_get.js -> [dieselbe
Wechsel-Sequenz fuer den Restore] (nur bei Fremdsymbol).
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import data_quote

READY_PROBE = {"ready_api": True, "loading": False, "symbol": "X", "bar_count": 500}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_quote, "resolve_chart_client", fake_resolver)


def _state(symbol: str, resolved: bool = True, bar_count: int = 500) -> dict:
    return {
        "ok": True,
        "symbol": symbol,
        "resolution": "1D",
        "chart_type": 9,
        "studies": [],
        "bar_count": bar_count,
        "symbol_resolved": resolved,
    }


def _quote(symbol: str = "BINANCE:BTCUSDT") -> dict:
    return {
        "ok": True,
        "symbol": symbol,
        "resolution": "1D",
        "time": 1700000000,
        "open": 1.123456789,
        "high": 1.2,
        "low": 1.0,
        "close": 1.15,
        "volume": 42.0,
    }


# -- Ohne Fremdsymbol: kein Symbolwechsel, kein Lock-Umweg ueber chart_control --


def test_data_get_symbol_quote_by_chart_switch_ohne_symbol_liest_aktuelles_symbol_ohne_wechsel(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _state("BINANCE:BTCUSDT"),  # read_chart_state
            _quote(),  # chart_quote_get.js
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({}))

    assert result["ok"] is True, result
    assert result["data"]["symbol_used"] == "BINANCE:BTCUSDT"
    assert result["data"]["original_symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["restored"] is True
    assert result["side_effects"] == []  # kein Wechsel -- keine Nebenwirkung behauptet
    assert result["data"]["open"] == 1.12345679  # 8-Dezimalstellen-Rundung
    assert len(client.expressions) == 2  # kein Symbolwechsel-Aufruf


def test_data_get_symbol_quote_by_chart_switch_mit_gleichem_symbol_wie_aktuell_wechselt_nicht(monkeypatch) -> None:
    client = ScriptedClient([_state("BINANCE:BTCUSDT"), _quote()])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "BINANCE:BTCUSDT"}))

    assert result["ok"] is True, result
    assert result["side_effects"] == []
    assert len(client.expressions) == 2


# -- Fremdsymbol: wechselt, liest, stellt zurueck ------------------------------


def test_data_get_symbol_quote_by_chart_switch_mit_fremdsymbol_wechselt_liest_und_stellt_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _state("BINANCE:BTCUSDT"),  # read_chart_state (original)
            {"ok": True, "before": "BINANCE:BTCUSDT"},  # chart_set_symbol.js -> AAPL
            READY_PROBE,
            READY_PROBE,  # wait_for_chart_ready 2x stabil
            _state("BATS:AAPL"),  # chart_get_state.js Rueckleseung nach Wechsel
            _quote("BATS:AAPL"),  # chart_quote_get.js
            {"ok": True, "before": "BATS:AAPL"},  # chart_set_symbol.js -> zurueck
            READY_PROBE,
            READY_PROBE,  # wait_for_chart_ready 2x stabil (Restore)
            _state("BINANCE:BTCUSDT"),  # chart_get_state.js Rueckleseung nach Restore
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "AAPL"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["symbol_used"] == "BATS:AAPL"
    assert result["data"]["original_symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["requested_symbol"] == "AAPL"
    assert result["data"]["restored"] is True
    assert result["side_effects"] == ["symbol_gewechselt_und_zurueckgestellt"]
    # Der letzte Set-Symbol-Aufruf muss das URSPRUENGLICHE Symbol adressieren.
    assert '"BINANCE:BTCUSDT"' in client.expressions[6]


def test_data_get_symbol_quote_by_chart_switch_nicht_aufloesbares_fremdsymbol_meldet_symbol_not_found(monkeypatch) -> None:
    """`set_symbol_locked_body` stellt bei einem nicht aufloesbaren Symbol schon
    SELBST zurueck -- `data_get_symbol_quote_by_chart_switch` darf keinen zweiten Restore-Versuch machen."""
    invalid_probe = {"ready_api": True, "loading": False, "symbol": "GARBAGE", "bar_count": 0}
    client = ScriptedClient(
        [
            _state("BINANCE:BTCUSDT"),  # read_chart_state (original)
            {"ok": True, "before": "BINANCE:BTCUSDT"},  # chart_set_symbol.js -> GARBAGE
            invalid_probe,
            invalid_probe,  # wait_for_chart_ready 2x stabil bei bar_count 0
            _state("GARBAGE", resolved=False, bar_count=0),  # Zustand nach dem Wechsel
            {"ok": True, "before": "GARBAGE"},  # interner Rollback (set_symbol_locked_body)
            READY_PROBE,
            READY_PROBE,  # wait_for_chart_ready nach dem internen Rollback
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "GARBAGE"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "symbol_not_found"
    assert result["data"]["original_symbol"] == "BINANCE:BTCUSDT"
    # Genau 8 evaluate()-Aufrufe (Wechsel + interner Rollback in set_symbol_locked_body) --
    # KEIN zusaetzlicher Restore-Versuch von data_get_symbol_quote_by_chart_switch selbst obendrauf.
    assert len(client.expressions) == 8


# -- Erzwungener Fehler mitten im Lauf: Restore passiert trotzdem --------------


def test_data_get_symbol_quote_by_chart_switch_erzwungener_fehler_mitten_im_lauf_stellt_trotzdem_zurueck(monkeypatch) -> None:
    class FailingClient(ScriptedClient):
        async def evaluate(self, expression, **kwargs):
            response = await super().evaluate(expression, **kwargs)
            if "lastIndex" in expression and "lastBar" in expression:
                raise RuntimeError("erzwungener Fehler mitten im Lauf")
            return response

    client = FailingClient(
        [
            _state("BINANCE:BTCUSDT"),  # read_chart_state
            {"ok": True, "before": "BINANCE:BTCUSDT"},  # chart_set_symbol.js -> AAPL
            READY_PROBE,
            READY_PROBE,
            _state("BATS:AAPL"),  # Zustand nach Wechsel
            {},  # chart_quote_get.js -- wird durch die Ausnahme nie ausgewertet
            {"ok": True, "before": "BATS:AAPL"},  # Restore: chart_set_symbol.js -> zurueck
            READY_PROBE,
            READY_PROBE,
            _state("BINANCE:BTCUSDT"),  # Zustand nach Restore
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "AAPL"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "quote_exception"
    assert result["data"]["restored"] is True
    assert result["data"]["original_symbol"] == "BINANCE:BTCUSDT"
    assert result["side_effects"] == ["symbol_gewechselt_und_zurueckgestellt"]
    assert '"BINANCE:BTCUSDT"' in client.expressions[6]


# -- Parameterpruefung / Fehlerdurchreichung -----------------------------------


def test_data_get_symbol_quote_by_chart_switch_lehnt_leeren_symbol_string_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerem symbol")

    monkeypatch.setattr(data_quote, "resolve_chart_client", fail_if_called)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_data_get_symbol_quote_by_chart_switch_meldet_chart_state_unavailable(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "kaputt"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({}))

    assert result["ok"] is False
    assert result["status"] == "chart_state_unavailable"


def test_data_get_symbol_quote_by_chart_switch_ohne_bars_meldet_reason_aus_dem_js_baustein(monkeypatch) -> None:
    client = ScriptedClient([_state("BINANCE:BTCUSDT"), {"ok": False, "reason": "no_bars"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_quote.data_get_symbol_quote_by_chart_switch({}))

    assert result["ok"] is False
    assert result["status"] == "no_bars"


def test_round_price_laesst_none_unveraendert() -> None:
    """`_round_price` darf bei fehlenden Feldern (`None`) nicht werfen."""
    assert data_quote._round_price(None) is None
