# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test gegen einen laufenden Windows-Browser.

Hier — und nur hier — wird bewiesen, was ein Mock nicht beweisen kann: dass der
Debug-Port erreichbar ist, dass CDP antwortet und dass der injizierte
JavaScript-Ausdruck in der echten TradingView-Seite greift.

Voraussetzung (von Hand herzustellen, dafuer gibt es den Launcher):
    Ein Chromium-Browser laeuft mit --remote-debugging-port und eigenem
    --user-data-dir, und darin ist eine TradingView-Chartseite offen.

Ein normaler Testlauf ueberspringt diese Datei (`addopts = -m "not live"`).
Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live

Fehlt der Browser, schlagen diese Tests fehl — sie werden bewusst **nicht**
uebersprungen. Ein uebersprungener Live-Test beweist nichts und darf nicht als
Erfolg durchgehen.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from cdp import connection, discovery
from cdp.client import PAGE_PING, CdpClient
from cdp.errors import CdpConnectionError
from cdp.sanitize import safe_string
from browsers import detect_browsers
from config import load_config
from tools import health

pytestmark = pytest.mark.live

# Symbol und Aufloesung des aktiven Charts — Vergleichspunkt fuer die Zusicherung
# "der Health-Check veraendert den Chart-Zustand nicht".
CHART_STATE_JS = (
    "(function () {"
    " var chart = window.TradingViewApi.activeChart();"
    " return [chart.symbol(), chart.resolution()];"
    "})()"
)


async def _page_ws_url() -> str:
    config = load_config()
    try:
        targets = await discovery.fetch_targets(config.debug_port)
    except CdpConnectionError as exc:
        pytest.fail(
            f"Kein Browser mit Debug-Port auf {config.debug_port}: {exc}. "
            "Browser von Hand mit --remote-debugging-port starten und eine "
            "TradingView-Chartseite oeffnen."
        )
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    if not pages:
        pytest.fail(
            f"Browser laeuft, aber keiner der {len(targets)} Tabs zeigt auf "
            f"{health.TRADINGVIEW_URL_FRAGMENT}."
        )
    # Die Startseite traegt zwar ein TradingViewApi, aber kein activeChart —
    # fuer die Live-Tests braucht es eine echte Chartseite.
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    if not charts:
        pytest.fail(
            "Kein Chart-Tab offen, nur: "
            + ", ".join(page.get("url", "?") for page in pages)
            + " — bitte eine /chart/-Seite oeffnen."
        )
    return charts[0]["webSocketDebuggerUrl"]


def test_live_health_check_meldet_alle_vier_stufen_gruen() -> None:
    async def scenario() -> None:
        try:
            result = await health.system_get_health()
        finally:
            await connection.close_all()
        details = {check["name"]: check for check in result["checks"]}
        assert result["status"] == "ok", details
        assert all(check["status"] == "ok" for check in result["checks"]), details

    asyncio.run(scenario())


def test_live_zwanzig_parallele_evaluates_werden_korrekt_zugeordnet() -> None:
    """20 Requests, 0 Fehlzuordnungen."""

    async def scenario() -> None:
        client = CdpClient(await _page_ws_url(), ping=PAGE_PING)
        await client.connect()
        try:
            expressions = [f"({index} * 7) + 1" for index in range(20)]
            values = await asyncio.gather(*(client.evaluate(js) for js in expressions))
            assert values == [(index * 7) + 1 for index in range(20)]
        finally:
            await client.close()

    asyncio.run(scenario())


def test_live_reconnect_an_dieselbe_target_url() -> None:
    """Der gemessene CDP-Vorteil: erneut verbinden genuegt, ohne Sonderbehandlung."""

    async def scenario() -> None:
        ws_url = await _page_ws_url()
        client = CdpClient(ws_url, ping=PAGE_PING)
        try:
            for runde in range(3):
                await client.connect()
                assert await client.ping() is True, f"Ping in Runde {runde} gescheitert"
                assert await client.evaluate("1 + 1") == 2
                await client.close()
                assert not client.connected
        finally:
            await client.close()

    asyncio.run(scenario())


def test_live_injizierter_ausdruck_findet_tradingview_api() -> None:
    """Prueft den echten JS-String — als String haette ein Unit-Test nichts bewiesen."""

    async def scenario() -> None:
        client = CdpClient(await _page_ws_url(), ping=PAGE_PING)
        await client.connect()
        try:
            assert await client.evaluate(health._api_probe_expression()) == health.API_READY
            # Ein Name mit Anfuehrungszeichen darf den Ausdruck nicht zerreissen.
            literal = safe_string('nicht"vorhanden\\')
            assert await client.evaluate(f"typeof window[{literal}] === 'undefined'") is True
        finally:
            await client.close()

    asyncio.run(scenario())


def test_live_health_check_laesst_den_chart_zustand_unveraendert() -> None:
    async def scenario() -> None:
        client = CdpClient(await _page_ws_url(), ping=PAGE_PING)
        await client.connect()
        try:
            before = await client.evaluate(CHART_STATE_JS)
            await health.system_get_health()
            after = await client.evaluate(CHART_STATE_JS)
        finally:
            await client.close()
            await connection.close_all()
        assert before == after, f"Chart-Zustand veraendert: {before} -> {after}"

    asyncio.run(scenario())


def test_live_auto_erkennung_findet_echte_installationen() -> None:
    """Der Browser-Katalog ist eine Behauptung ueber die Wirklichkeit.

    Die Mock-Tests belegen die Auswahllogik, nicht dass die hinterlegten
    Installationspfade real stimmen — dieselbe Trennung wie bei den JS-Strings.
    """
    found = detect_browsers()
    assert found, "kein Browser an den bekannten Pfaden gefunden — Katalog veraltet?"
    for browser in found:
        assert Path(browser.path).is_file()
        assert Path(browser.path).name.lower() == browser.process_name


def test_live_konfiguration_loest_auf_und_passt_zum_health_check() -> None:
    """Was aufgeloest wurde, ist auch das, womit der Health-Check arbeitet."""
    config = load_config()
    result = asyncio.run(health.system_get_health())
    asyncio.run(connection.close_all())
    assert result["browser"] == config.browser
    assert result["port"] == config.debug_port
    assert result["sources"]["browser"] in {"cli-flag", "prozess-env", ".env", "auto-erkennung"}
