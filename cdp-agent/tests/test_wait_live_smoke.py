# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Warte-Poller gegen einen echten Windows-Browser.

Hier — und nur hier — wird bewiesen, was ein Mock nicht beweisen kann: dass die
injizierten JS-Schnappschuesse (`cdp/js/chart_ready_probe.js`,
`chart_render_probe.js`) in der echten TradingView-Seite greifen und dass
`_inLoadingState`/`activeChart()`/die Canvas-Signatur tatsaechlich vorhandene
Pfade sind.

Voraussetzung: ein Chromium-Browser laeuft mit --remote-debugging-port und
eigenem --user-data-dir, und darin ist eine TradingView-Chartseite offen
(siehe `test_live_smoke.py`).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_wait_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection, discovery, wait
from cdp.client import PAGE_PING, CdpClient
from cdp.errors import CdpConnectionError
from config import load_config
from tools import health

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
        pytest.fail("Kein Chart-Tab offen — bitte eine /chart/-Seite oeffnen.")
    client = CdpClient(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    await client.connect()
    return client


def test_live_wait_for_chart_ready_wird_am_bereits_geladenen_chart_sofort_fertig() -> None:
    async def scenario() -> None:
        client = await _page_client()
        try:
            result = await wait.wait_for_chart_ready(client)
        finally:
            await client.close()
        assert result["chart_ready"] is True, result
        assert result["symbol"], result
        assert isinstance(result["bar_count"], int) and result["bar_count"] > 0, result

    asyncio.run(scenario())


def test_live_wait_for_chart_render_wird_am_bereits_geladenen_chart_sofort_fertig() -> None:
    async def scenario() -> None:
        client = await _page_client()
        try:
            result = await wait.wait_for_chart_render(client)
        finally:
            await client.close()
        assert result["chart_ready"] is True, result
        assert result["symbol"], result
        assert result["resolution"], result

    asyncio.run(scenario())


def test_live_timeout_liefert_chart_ready_false_statt_zu_werfen() -> None:
    """Ein Deckel, der auf einer echten Seite garantiert nicht reicht (0 Runden bei
    absurd kurzem Timeout waere trivial gruen) -- hier: ein Deckel, der zwar eine
    Runde zulaesst, aber real nie auf zwei/drei gleiche Bar-Counts/Signaturen in
    Folge kommt, weil nur eine einzige Runde stattfindet (stable_rounds > 1)."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            result = await wait.wait_for_chart_ready(client, timeout=0.0, interval=0.05)
        finally:
            await client.close()
        assert result["chart_ready"] is False, result
        assert result["rounds"] == 1, result

    asyncio.run(scenario())


def test_live_poller_veraendert_den_chart_zustand_nicht() -> None:
    """Wie beim Health-Check: reines Lesen, kein Seiteneffekt."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            before = await client.evaluate(
                "[window.TradingViewApi.activeChart().symbol(), "
                "window.TradingViewApi.activeChart().resolution()]"
            )
            await wait.wait_for_chart_ready(client)
            await wait.wait_for_chart_render(client)
            after = await client.evaluate(
                "[window.TradingViewApi.activeChart().symbol(), "
                "window.TradingViewApi.activeChart().resolution()]"
            )
        finally:
            await client.close()
        assert before == after, f"Chart-Zustand veraendert: {before} -> {after}"

    asyncio.run(scenario())


def test_live_health_check_bleibt_unveraendert_nach_dem_wait_import() -> None:
    """Regressionsnetz: `cdp.wait` importieren stoert den bestehenden Health-Check nicht."""

    async def scenario() -> None:
        try:
            result = await health.system_get_health()
        finally:
            await connection.close_all()
        assert result["status"] == "ok", result

    asyncio.run(scenario())
