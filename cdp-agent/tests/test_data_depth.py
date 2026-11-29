# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_market_depth` -- Kontraktform und sauberes Scheitern ohne echten Browser.
Ob `bottomWidgetBar`/DOM-Zeilen in der echten Seite existieren,
beweist erst `test_data_live_smoke.py` -- gemessen (22.07.2026):
BINANCE:BTCUSDT ohne verbundenen Broker liefert `no_depth_data`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import data_depth


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_depth, "resolve_chart_client", fake_resolver)


def test_data_get_market_depth_ohne_zeilen_meldet_ok_false_mit_grund_statt_ausnahme(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_depth_data", "open_attempted": True}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_depth.data_get_market_depth({}))

    assert result["ok"] is False
    assert result["status"] == "no_depth_data"
    assert result["data"]["open_attempted"] is True
    assert set(result) == {"ok", "status", "warnings", "side_effects", "data"}


def test_data_get_market_depth_mit_zeilen_liefert_bids_und_asks(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "bids": [{"price_display": "67.943,50", "size_display": "1,2"}],
                "asks": [{"price_display": "67.944,00", "size_display": "0,8"}],
                "open_attempted": True,
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_depth.data_get_market_depth({}))

    assert result["ok"] is True, result
    assert result["data"]["bids"][0]["price_display"] == "67.943,50"
    assert result["data"]["asks"][0]["price_display"] == "67.944,00"
    # Felder heissen ausdruecklich *_display -- keine als Zahl getarnten Strings.
    assert "price" not in result["data"]["bids"][0]
    assert "size" not in result["data"]["bids"][0]


def test_data_get_market_depth_reicht_fehlerreason_ohne_ausnahme_durch(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_api"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_depth.data_get_market_depth({}))

    assert result["ok"] is False
    assert result["status"] == "no_api"
