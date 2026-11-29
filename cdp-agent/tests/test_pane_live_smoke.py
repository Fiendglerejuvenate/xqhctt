# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Panes gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`multichart_set_grid` das Raster wirklich aendert (Ground Truth `.chart-container`
im DOM, nicht die intern nie schrumpfende `getAll().length`), dass `multichart_set_active_chart`
eine Pane per echtem Mausklick wirklich aktiviert und dass `chart_set_symbol`
mit `chart_index` im Mehr-Pane-Raster das gemeinte Chart-Feld trifft (der
injizierte Baustein arbeitet auf `activeChart()` -- dass der Fokus davor also
wirklich umschaltet, kann nur der Live-Lauf zeigen).

Jeder Test benutzt `protected_chart_state` (um Raster-Zustand erweitert) --
ein waehrend des Tests geaendertes Pane-Raster steht danach wieder auf
Einzelraster, auch wenn ein Test mit einer Ausnahme abbricht. Der
Mehr-Pane-Test raeumt zusaetzlich SELBST auf (eigenes
try/finally), damit der Endzustand auch bei einer fehlschlagenden Assertion
sofort wieder stimmt.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pane_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import chart_control, pane_manage

pytestmark = pytest.mark.live


# -- multichart_list_charts im Einzelraster --------------------------------------------------------


def test_live_pane_list_im_einzelraster(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await pane_manage.multichart_list_charts({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["pane_count"] == 1
    assert result["data"]["panes"][0]["active"] is True
    assert result["data"]["panes"][0]["symbol"] == protected_chart_state["symbol"]


# -- Mehr-Pane-Raster: Fokus und chart_set_symbol mit chart_index -------------------


def test_live_chart_set_symbol_mit_chart_index_trifft_das_gemeinte_chart_feld(
    protected_chart_state,
) -> None:
    async def scenario() -> dict:
        results: dict = {}
        try:
            layout_result = await pane_manage.multichart_set_grid({"layout": "2h"})
            assert layout_result["ok"] is True, layout_result
            results["pane_count_after_layout"] = layout_result["data"]["pane_count"]
            assert results["pane_count_after_layout"] == 2

            before = await pane_manage.multichart_list_charts({})
            assert before["ok"] is True, before
            results["before_panes"] = before["data"]["panes"]

            # Gemessen (22.07.2026): ein neu entstandenes Pane-Widget kann das
            # Symbol eines FRUEHEREN Rasters weitertragen (TradingView reicht
            # Chart-Widgets wieder, statt sie zurueckzusetzen) -- das Ziel-Symbol
            # deshalb erst NACH dem Raster-Wechsel bestimmen, garantiert
            # abweichend vom tatsaechlichen aktuellen Stand der Ziel-Pane.
            current_pane1_symbol = before["data"]["panes"][1]["symbol"]
            other_symbol = "COINBASE:ETHUSD" if current_pane1_symbol != "COINBASE:ETHUSD" else "BINANCE:BTCUSDT"

            # Chart-Feld 1 ist nach setLayout() NICHT aktiv (Feld 0 ist es) --
            # der Aufruf muss es also selbst fokussieren, sonst landet das
            # Symbol im aktiven Feld 0. Genau das ist hier zu beweisen.
            set_result = await chart_control.chart_set_symbol(
                {"symbol": other_symbol, "chart_index": 1}
            )
            assert set_result["ok"] is True, set_result
            results["set_result"] = set_result["data"]
            results["set_side_effects"] = set_result["side_effects"]
            results["other_symbol"] = other_symbol

            after = await pane_manage.multichart_list_charts({})
            assert after["ok"] is True, after
            results["after_panes"] = after["data"]["panes"]

            # Feld 0 ist durch den Aufruf oben inaktiv geworden -- zurueck
            # fokussieren, und dabei den echten Klickweg von `multichart_set_active_chart`
            # pruefen (already_active muss False sein).
            focus_result = await pane_manage.multichart_set_active_chart({"chart_index": 0})
            assert focus_result["ok"] is True, focus_result
            results["focus_result"] = focus_result["data"]

            return results
        finally:
            # Aufraeumen: zurueck auf Einzelraster -- AUCH bei fehlgeschlagener
            # Assertion oben (Fixture ist zusaetzliches Sicherheitsnetz, kein
            # Ersatz fuer den expliziten Rueckbau hier).
            try:
                await pane_manage.multichart_set_grid({"layout": "single"})
            except Exception:  # noqa: BLE001 -- best-effort
                pass
            await connection.close_all()

    results = asyncio.run(scenario())

    assert results["pane_count_after_layout"] == 2
    # Das angesprochene Chart-Feld 1 traegt jetzt das neue Symbol -- nicht das
    # Feld, das zum Zeitpunkt des Aufrufs aktiv war.
    assert results["other_symbol"].split(":")[-1] in results["after_panes"][1]["symbol"]
    assert results["set_result"]["chart_index"] == 1
    assert "pane_fokussiert" in results["set_side_effects"]
    assert results["focus_result"]["already_active"] is False


# -- Fehlerpfade ----------------------------------------------------------------------


def test_live_pane_set_layout_unbekannter_code_meldet_layout_rejected(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await pane_manage.multichart_set_grid({"layout": "definitiv-kein-echter-code-xyz"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "layout_rejected"


def test_live_pane_focus_index_ausserhalb_des_rasters(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await pane_manage.multichart_set_active_chart({"chart_index": 5})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "pane_index_out_of_range"


def test_live_chart_set_symbol_chart_index_ausserhalb_des_rasters(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await chart_control.chart_set_symbol({"symbol": "AAPL", "chart_index": 5})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "pane_index_out_of_range"
