# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_ohlcv` -- Kontraktform, Rundung, Obergrenze ohne echten Browser.
Ob `bars()` in der echten Seite greift, beweist erst
`test_data_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import data_ohlcv


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_ohlcv, "resolve_chart_client", fake_resolver)


def _bars_response(bars, total_available=None):
    return {
        "ok": True,
        "bars": bars,
        "total_available": total_available if total_available is not None else len(bars),
        "symbol": "BINANCE:BTCUSDT",
        "resolution": "1D",
    }


# -- Grundfunktion, Kontraktform -----------------------------------------------


def test_data_get_ohlcv_liefert_gerundete_bars(monkeypatch) -> None:
    raw = [
        [1700000000, 1.123456789, 1.987654321, 1.000000001, 1.500000005, 42.0],
        [1700086400, 1.5, 1.6, 1.4, 1.55, 43.0],
    ]
    client = ScriptedClient([_bars_response(raw)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": 2}))

    assert result["ok"] is True, result
    assert set(result) == {"ok", "status", "warnings", "side_effects", "data"}
    bars = result["data"]["bars"]
    assert bars[0]["open"] == 1.12345679  # auf 8 Nachkommastellen gerundet
    assert bars[0]["high"] == 1.98765432
    assert bars[0]["low"] == 1.0
    assert bars[0]["close"] == 1.5
    assert bars[0]["volume"] == 42.0  # Volumen wird nicht gerundet
    assert result["data"]["symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["count"] == 2
    assert result["data"]["capped"] is False


def test_data_get_ohlcv_summary_liefert_kompakte_statistik_statt_bar_liste(monkeypatch) -> None:
    raw = [
        [1700000000, 100.0, 110.0, 95.0, 105.0, 10.0],
        [1700086400, 105.0, 120.0, 100.0, 90.0, 20.0],
    ]
    client = ScriptedClient([_bars_response(raw)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": 2, "summary": True}))

    assert result["ok"] is True, result
    assert "bars" not in result["data"]
    summary = result["data"]["summary"]
    assert summary["first_close"] == 105.0
    assert summary["last_close"] == 90.0
    assert summary["high"] == 120.0
    assert summary["low"] == 95.0
    assert summary["change"] == -15.0
    assert summary["bar_count"] == 2


# -- Obergrenze und Melden von weniger Bars als angefragt ----------------------


def test_data_get_ohlcv_kappt_auf_obergrenze_und_warnt(monkeypatch) -> None:
    raw = [[1700000000 + i * 86400, 1.0, 1.0, 1.0, 1.0, 1.0] for i in range(500)]
    client = ScriptedClient([_bars_response(raw, total_available=10000)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": 5000}))

    assert result["ok"] is True, result
    assert result["data"]["capped"] is True
    assert result["data"]["requested"] == 5000
    assert result["data"]["count"] == 500
    assert any("Obergrenze" in w for w in result["warnings"])
    # Der COUNT im injizierten Ausdruck ist die gekappte, nicht die angefragte Zahl.
    assert "500" in client.expressions[0]


def test_data_get_ohlcv_meldet_weniger_bars_als_angefragt(monkeypatch) -> None:
    raw = [[1700000000, 1.0, 1.0, 1.0, 1.0, 1.0]]
    client = ScriptedClient([_bars_response(raw, total_available=1)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": 50}))

    assert result["ok"] is True, result
    assert result["data"]["count"] == 1
    assert result["data"]["total_available"] == 1
    assert any("Weniger Bars geliefert" in w for w in result["warnings"])


# -- Parameterpruefung ohne Browserzugriff -------------------------------------


def test_data_get_ohlcv_lehnt_ungueltiges_count_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem count")

    monkeypatch.setattr(data_ohlcv, "resolve_chart_client", fail_if_called)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": 0}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_data_get_ohlcv_lehnt_nicht_numerisches_count_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem count")

    monkeypatch.setattr(data_ohlcv, "resolve_chart_client", fail_if_called)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({"count": "bogus"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_data_get_ohlcv_verwendet_default_count_ohne_angabe(monkeypatch) -> None:
    raw = [[1700000000, 1.0, 1.0, 1.0, 1.0, 1.0]]
    client = ScriptedClient([_bars_response(raw)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({}))

    assert result["ok"] is True, result
    assert result["data"]["requested"] == data_ohlcv.DEFAULT_BARS


def test_data_get_ohlcv_gibt_fehlerreason_aus_dem_js_baustein_durch(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_api"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_ohlcv.data_get_ohlcv({}))

    assert result["ok"] is False
    assert result["status"] == "no_api"
