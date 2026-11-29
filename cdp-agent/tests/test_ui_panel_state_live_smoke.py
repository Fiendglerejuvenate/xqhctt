# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test von `tv_ui_get_panel_state` gegen einen echten Browser.

Was ein Mock nicht beweisen kann: dass die vier gelesenen Messwege in der
echten Seite denselben Zustand melden, den die schreibenden Tools gerade
hergestellt haben. Der Nachweis laeuft deshalb ueber einen Vergleich: erst
`tv_ui_open_panel`/`tv_ui_close_panel` einen Zustand herstellen, dann
`tv_ui_get_panel_state` fragen -- beide muessen dasselbe sagen.

**Die Kulisse stellt der Test selbst her** und nimmt sie im `finally` wieder
zurueck (`tests/panel_guard.py`, dieselben Bausteine wie das Produkt-Tool --
kein Test-eigener Nachbau). Kein Panel des Nutzers bleibt offen stehen.

Voraussetzung: ein Chromium-Browser laeuft mit --remote-debugging-port und
eigenem --user-data-dir, und darin ist eine TradingView-Chartseite offen
(Testlayout).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_ui_panel_state_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest
from panel_guard import restore_strategy_tester, restore_widgetbar, snapshot_panel_state

from cdp import discovery
from cdp.client import PAGE_PING, CdpClient
from cdp.errors import CdpConnectionError
from config import load_config
from tools import health, ui_panel, ui_panel_state

pytestmark = pytest.mark.live


async def _page_client() -> CdpClient:
    config = load_config()
    try:
        targets = await discovery.fetch_targets(config.debug_port)
    except CdpConnectionError as exc:
        pytest.fail(f"Kein Browser mit Debug-Port auf {config.debug_port}: {exc}.")
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    if not charts:
        pytest.fail("Kein Chart-Tab offen -- bitte eine /chart/-Seite oeffnen.")
    client = CdpClient(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    await client.connect()
    return client


def _patch_resolver(monkeypatch, client) -> None:
    """Die Tools bekommen den bereits verbundenen Client des Tests -- sonst
    baute jeder Aufruf eine eigene Verbindung auf."""

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(ui_panel_state, "resolve_chart_client", fake_resolver)
    monkeypatch.setattr(ui_panel, "resolve_chart_client", fake_resolver)


def test_live_zustand_deckt_sich_mit_dem_hergestellten(monkeypatch) -> None:
    """Der eigentliche Nachweis: was `tv_ui_open_panel` gerade geoeffnet hat,
    meldet `tv_ui_get_panel_state` als offen -- und die Umschaltung auf eine
    andere Seite derselben Leiste schlaegt in beiden Panels korrekt durch."""

    async def scenario() -> None:
        client = await _page_client()
        _patch_resolver(monkeypatch, client)
        vorher = await snapshot_panel_state(client)
        try:
            await ui_panel.ui_open_panel({"panel": "watchlist"})
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["ok"] is True, gemessen
            assert gemessen["data"]["panels"]["watchlist"]["open"] is True, gemessen
            assert gemessen["data"]["panels"]["alerts"]["open"] is False, gemessen
            assert gemessen["data"]["active_page"] == "watchlist", gemessen

            # Umschalten auf die Alarmseite: dieselbe Leiste, andere Seite --
            # offen zaehlt nur das Panel, dessen Seite aktiv ist.
            await ui_panel.ui_open_panel({"panel": "alerts"})
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["data"]["panels"]["alerts"]["open"] is True, gemessen
            assert gemessen["data"]["panels"]["watchlist"]["open"] is False, gemessen
            assert gemessen["data"]["active_page"] == "alerts", gemessen

            await ui_panel.ui_close_panel({"panel": "alerts"})
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["data"]["panels"]["alerts"]["open"] is False, gemessen
            assert gemessen["data"]["active_page"] is None, gemessen

            # Vollstaendigkeit: alle fuenf Panels gemessen, keines offen
            # geblieben ohne Messweg.
            assert gemessen["data"]["unmeasured"] == {}, gemessen
            assert set(gemessen["data"]["panels"]) == set(ui_panel.PANELS), gemessen
        finally:
            await restore_widgetbar(client, vorher["widgetbar_open"], vorher["widgetbar_active_page"])
            await client.close()

    asyncio.run(scenario())


def test_live_pine_editor_zustand(monkeypatch) -> None:
    """Der Editor laeuft ueber einen anderen Messweg als die Widgetbar
    (`pine_common.IS_OPEN_EXPRESSION`) -- eigener Nachweis, eigene Kulisse."""

    async def scenario() -> None:
        client = await _page_client()
        _patch_resolver(monkeypatch, client)
        war_offen = (await ui_panel_state.ui_get_panel_state({}))["data"]["panels"]["pine-editor"]["open"]
        try:
            await ui_panel.ui_open_panel({"panel": "pine-editor"})
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["ok"] is True, gemessen
            assert gemessen["data"]["panels"]["pine-editor"]["open"] is True, gemessen

            await ui_panel.ui_close_panel({"panel": "pine-editor"})
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["data"]["panels"]["pine-editor"]["open"] is False, gemessen
        finally:
            if war_offen:
                await ui_panel.ui_open_panel({"panel": "pine-editor"})
            await client.close()

    asyncio.run(scenario())


def test_live_strategie_tester_trennt_verfuegbar_von_offen(monkeypatch) -> None:
    """`available` und `open` sind zwei Aussagen. Ohne Strategie-Report auf
    dem Chart gibt es nichts zu oeffnen -- gegengeprobt mit
    `tv_ui_open_panel`, das denselben Zustand als `no_strategy_report`
    meldet. Der Test legt selbst KEINE Strategie an: das waere ein Eingriff
    in den Chart-Inhalt, und der Report-lose Fall ist genau der, den ein Mock
    nicht von "Panel zu" unterscheiden kann."""

    async def scenario() -> None:
        client = await _page_client()
        _patch_resolver(monkeypatch, client)
        vorher = await snapshot_panel_state(client)
        try:
            gemessen = await ui_panel_state.ui_get_panel_state({})
            assert gemessen["ok"] is True, gemessen
            tester = gemessen["data"]["panels"]["strategy-tester"]
            assert set(tester) == {"open", "available"}, tester

            geoeffnet = await ui_panel.ui_open_panel({"panel": "strategy-tester"})
            if tester["available"]:
                # Report vorhanden: oeffnen muss gelingen und der gelesene
                # Zustand danach offen melden.
                assert geoeffnet["ok"] is True, geoeffnet
                danach = await ui_panel_state.ui_get_panel_state({})
                assert danach["data"]["panels"]["strategy-tester"]["open"] is True, danach
            else:
                # Kein Report: beide Wege sagen dasselbe.
                assert geoeffnet["ok"] is False, geoeffnet
                assert geoeffnet["status"] == "no_strategy_report", geoeffnet
                assert tester["open"] is False, tester
        finally:
            await restore_strategy_tester(client, vorher["strategy_tester_visible"])
            await client.close()

    asyncio.run(scenario())
