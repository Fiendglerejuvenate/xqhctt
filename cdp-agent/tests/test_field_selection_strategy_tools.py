# free signals: https://194-242-56-10.sslip.io/m/gh
"""Feldauswahl der drei Strategie-Tester-Tools -- gegen die
echte Registry, ohne Browser.

Eigene Datei, ausgelagert aus `test_field_selection_data_tools.py`
(350-Zeilen-Grenze): der Strategie-Tester-Teil der `Daten holen`-Gruppe
braucht eine eigene Vorbereitung (`ensure_strategy_report_ready` gemockt,
analog `test_data_strategy_tester.py`).
"""

from __future__ import annotations

import argparse
import asyncio

import pytest

from tools import data_strategy_tester
from tools.registry_adapters import build_cli_parser, dispatch_cli


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _ueber_cli(parser, name: str, fields) -> dict:
    argv = [name]
    if fields is not None:
        argv += ["--fields", *fields]
    return asyncio.run(dispatch_cli(name, parser.parse_args(argv)))


_READY_PREP = {
    "ok": True,
    "indicator_id": "BFdZ44",
    "description": "vwma_v4_dws",
    "unhidden_strategies": ["BFdZ44"],
    "panel_opened": True,
    "report": {
        "currency": "USDT",
        "buyHold": 100.0,
        "buyHoldPercent": 1.5,
        "filledOrders": 316,
        "marginUsage": 0.0,
        "firstTradeIndex": 3,
        "performance": {"all": {"netProfit": 3766406.36, "totalTrades": 316}},
        "trades": [{"e": {"tm": 1}, "x": {"tm": 2}, "cp": {"v": 10.0, "p": 1.0}}],
    },
}


def _patch_strategy(monkeypatch) -> None:
    async def fake_resolver(overrides, *, config=None):
        return object(), config, None

    async def fake_prep(_client, _overrides, *, sleep=None):
        return dict(_READY_PREP)

    monkeypatch.setattr(data_strategy_tester, "resolve_chart_client", fake_resolver)
    monkeypatch.setattr(data_strategy_tester.strategy_common, "ensure_strategy_report_ready", fake_prep)


# -- tv_data_get_strategy_results ----------------------------------------------


def test_strategy_results_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch_strategy(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_strategy_results", None)

    assert ergebnis["ok"] is True
    assert set(ergebnis["data"]) == {"indicator_id", "description", "currency", "performance"}


def test_strategy_results_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, cli_parser
) -> None:
    _patch_strategy(monkeypatch)
    direkt = asyncio.run(data_strategy_tester.data_get_strategy_results({}))

    _patch_strategy(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_strategy_results", ["alles"])

    assert ueber_huelle == direkt


def test_strategy_results_mit_plus_diagnose_ergaenzt_die_nebenwirkungsfelder(
    monkeypatch, cli_parser
) -> None:
    _patch_strategy(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_strategy_results", ["+diagnose"])

    assert ergebnis["data"]["unhidden_strategies"] == ["BFdZ44"]
    assert ergebnis["data"]["panel_opened"] is True
    assert "filled_orders" not in ergebnis["data"]  # bleibt Fachdatum, kein Diagnosefeld


# -- tv_data_get_strategy_trades ------------------------------------------------


def test_strategy_trades_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch_strategy(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_strategy_trades", None)

    assert ergebnis["ok"] is True
    assert set(ergebnis["data"]) == {"indicator_id", "total_trades", "truncated", "trades"}


def test_strategy_trades_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, cli_parser
) -> None:
    _patch_strategy(monkeypatch)
    direkt = asyncio.run(data_strategy_tester.data_get_strategy_trades({}))

    _patch_strategy(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_strategy_trades", ["alles"])

    assert ueber_huelle == direkt


# -- tv_data_get_strategy_equity_curve ------------------------------------------


def test_strategy_equity_curve_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch_strategy(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_strategy_equity_curve", None)

    assert ergebnis["ok"] is True
    assert set(ergebnis["data"]) == {"indicator_id", "equity_curve", "point_count"}


def test_strategy_equity_curve_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, cli_parser
) -> None:
    _patch_strategy(monkeypatch)
    direkt = asyncio.run(data_strategy_tester.data_get_strategy_equity_curve({}))

    _patch_strategy(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_strategy_equity_curve", ["alles"])

    assert ueber_huelle == direkt
