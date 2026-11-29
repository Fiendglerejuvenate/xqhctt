# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`data_get_strategy_results`, `data_get_strategy_trades`, `data_get_strategy_equity_curve` ohne
echten Browser.

`strategy_common.ensure_strategy_report_ready()` ist bereits eigenstaendig
getestet (`test_strategy_common.py`) -- hier wird sie gemockt, damit diese
Tests nur die TOOL-eigene Logik pruefen: Kennzahlen-Durchreichung, Trade-
Deckel, Equity-Kurven-Bau, Kontraktform, Nebenwirkungs-Deklaration.
"""

from __future__ import annotations

import asyncio

from tools import data_strategy_tester as dst


def _patch_resolver(monkeypatch, client=None) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(dst, "resolve_chart_client", fake_resolver)


def _patch_prep(monkeypatch, prep: dict) -> None:
    async def fake_prep(_client, _overrides, *, sleep=None):
        return prep

    monkeypatch.setattr(dst.strategy_common, "ensure_strategy_report_ready", fake_prep)


_READY_PREP = {
    "ok": True,
    "indicator_id": "BFdZ44",
    "description": "vwma_v4_dws",
    "unhidden_strategies": [],
    "panel_opened": False,
    "report": {
        "currency": "USDT",
        "buyHold": 100.0,
        "buyHoldPercent": 1.5,
        "filledOrders": 316,
        "marginUsage": 0.0,
        "firstTradeIndex": 3,
        "performance": {"all": {"netProfit": 3766406.36, "totalTrades": 316}},
        "trades": [],
    },
}


def _failure_prep(reason: str = "no_strategy_on_chart") -> dict:
    return {
        "ok": False,
        "reason": reason,
        "detail": "keine Quelle mit isTVScriptStrategy=true",
        "indicator_id": None,
        "unhidden_strategies": [],
        "panel_opened": False,
    }


# -- data_get_strategy_results ------------------------------------------------


def test_strategy_results_liefert_kennzahlen(monkeypatch) -> None:
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, _READY_PREP)

    result = asyncio.run(dst.data_get_strategy_results({}))

    assert result["ok"] is True
    assert result["data"]["indicator_id"] == "BFdZ44"
    assert result["data"]["currency"] == "USDT"
    assert result["data"]["performance"] == {"all": {"netProfit": 3766406.36, "totalTrades": 316}}
    assert result["data"]["margin_usage"] == 0.0
    assert "trades" not in result["data"]  # Trades sind data_get_strategy_trades vorbehalten
    assert result["side_effects"] == []


def test_strategy_results_fehlende_felder_sind_kein_fehler(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    del prep["report"]["marginUsage"]  # Praezisierung 3: Feldmenge ist strategieabhaengig
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_results({}))

    assert result["ok"] is True
    assert result["data"]["margin_usage"] is None  # durchgereicht, kein Absturz


def test_strategy_results_chart_ohne_strategie(monkeypatch) -> None:
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, _failure_prep())

    result = asyncio.run(dst.data_get_strategy_results({}))

    assert result["ok"] is False
    assert result["status"] == "no_strategy_on_chart"
    assert result["data"]["unhidden_strategies"] == []


def test_strategy_results_deklariert_unhide_und_panel_side_effects(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["unhidden_strategies"] = ["BFdZ44"]
    prep["panel_opened"] = True
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_results({}))

    assert result["ok"] is True
    assert set(result["side_effects"]) == {"strategie_eingeblendet", "panel_geoeffnet"}
    assert result["data"]["unhidden_strategies"] == ["BFdZ44"]
    assert result["data"]["panel_opened"] is True


# -- data_get_strategy_trades: Deckel bei 20 ----------------------------------


def _trade(i: int) -> dict:
    return {
        "e": {"c": "Entry", "p": 1.0 + i, "tm": 1000 + i, "b": i, "tp": "le"},
        "x": {"c": "Exit", "p": 1.1 + i, "tm": 2000 + i, "b": i + 1, "tp": "lx"},
        "q": 1,
        "tp": {"v": 0.1, "p": 1.0},
        "cp": {"v": float(i), "p": float(i)},
        "rn": {"v": 0.2, "p": 2.0},
        "dd": {"v": 0.0, "p": 0.0},
        "v": 1.0,
        "cm": 0.01,
    }


def test_trades_ohne_deckel_unter_grenze(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    prep["report"]["trades"] = [_trade(i) for i in range(5)]
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_trades({}))

    assert result["ok"] is True
    assert result["data"]["total_trades"] == 5
    assert result["data"]["truncated"] is False
    assert len(result["data"]["trades"]) == 5


def test_trades_deckelt_bei_20_und_meldet_truncated(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    prep["report"]["trades"] = [_trade(i) for i in range(50)]
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_trades({}))

    assert result["ok"] is True
    assert result["data"]["total_trades"] == 50
    assert result["data"]["truncated"] is True
    assert len(result["data"]["trades"]) == dst.MAX_TRADES == 20
    assert result["data"]["trades"][0] == _trade(0)


def test_trades_chart_ohne_strategie(monkeypatch) -> None:
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, _failure_prep())

    result = asyncio.run(dst.data_get_strategy_trades({}))

    assert result["ok"] is False
    assert result["status"] == "no_strategy_on_chart"


# -- data_get_strategy_equity_curve: trade-diskrete Kurve aus trades[].cp ----


def test_equity_baut_kurve_aus_cp_und_zeitstempel(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    prep["report"]["trades"] = [_trade(0), _trade(1)]
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_equity_curve({}))

    assert result["ok"] is True
    curve = result["data"]["equity_curve"]
    assert len(curve) == 2
    assert curve[0] == {"time": 2000, "cumulative_profit": 0.0, "cumulative_profit_percent": 0.0}
    assert curve[1] == {"time": 2001, "cumulative_profit": 1.0, "cumulative_profit_percent": 1.0}
    assert result["data"]["point_count"] == 2
    assert "trade-diskret" in result["data"]["note"]


def test_equity_nutzt_entry_zeit_wenn_trade_noch_offen(monkeypatch) -> None:
    open_trade = _trade(0)
    del open_trade["x"]  # noch offener Trade -- kein Exit
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    prep["report"]["trades"] = [open_trade]
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_equity_curve({}))

    assert result["ok"] is True
    assert result["data"]["equity_curve"][0]["time"] == 1000  # e.tm statt x.tm


def test_equity_deklariert_unhide_side_effect_das_der_vorgaenger_verschwieg(monkeypatch) -> None:
    prep = dict(_READY_PREP)
    prep["report"] = dict(_READY_PREP["report"])
    prep["report"]["trades"] = []
    prep["unhidden_strategies"] = ["BFdZ44"]
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, prep)

    result = asyncio.run(dst.data_get_strategy_equity_curve({}))

    assert result["ok"] is True
    assert "strategie_eingeblendet" in result["side_effects"]
    assert result["data"]["unhidden_strategies"] == ["BFdZ44"]


def test_equity_chart_ohne_strategie(monkeypatch) -> None:
    _patch_resolver(monkeypatch)
    _patch_prep(monkeypatch, _failure_prep())

    result = asyncio.run(dst.data_get_strategy_equity_curve({}))

    assert result["ok"] is False
    assert result["status"] == "no_strategy_on_chart"
