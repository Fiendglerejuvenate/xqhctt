# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der beiden Klick-Tools gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`cdp/js/ui_click_element_probe.js` in der echten Seite misst statt zu raten,
dass ein per `Input.dispatchMouseEvent` abgesetzter Klick tatsaechlich auf dem
gemessenen Element landet, und dass die Verdeckungsprueflogik im echten DOM
greift.

**Die Kulisse legt der Test selbst an** (`tests/js/ui_click_testziel_anlegen.js`):
ein eigenes, klickbares `div` mit eigenem Klickzaehler. Kein Bedienelement des
Nutzers wird angeklickt -- ein echter TradingView-Knopf haette eine echte
Wirkung (Panel, Dialog, Symbolwechsel), und bewiesen werden soll hier nur,
dass der Klick dort ankommt, wo das Tool ihn gemessen hat. Der Zaehler macht
genau das beobachtbar. Jeder Test raeumt seine Kulisse im `finally` wieder ab.

Voraussetzung: ein Chromium-Browser laeuft mit --remote-debugging-port und
eigenem --user-data-dir, und darin ist eine TradingView-Chartseite offen
(Testlayout).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_ui_click_live_smoke.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from cdp import discovery
from cdp.client import PAGE_PING, CdpClient
from cdp.errors import CdpConnectionError
from cdp.js_loader import load_js
from config import load_config
from tools import health, ui_click

pytestmark = pytest.mark.live

JS_DIR = Path(__file__).resolve().parent / "js"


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


async def _kulisse_anlegen(client) -> dict:
    result = await client.evaluate(load_js("ui_click_testziel_anlegen", js_dir=JS_DIR))
    assert result.get("ok"), result
    return result


async def _klicks(client) -> int:
    result = await client.evaluate(load_js("ui_click_zaehler_lesen", js_dir=JS_DIR))
    assert result.get("ok"), result
    return result["klicks"]


async def _abraeumen(client) -> None:
    await client.evaluate(load_js("ui_click_testziel_entfernen", js_dir=JS_DIR))


SELEKTOR = '[data-name="tv-mcp-live-klickziel"]'


def test_live_click_element_landet_auf_dem_gemessenen_element() -> None:
    """Der eigentliche Nachweis: nach dem Tool-Aufruf hat das Testziel einen
    Klick mehr -- der echte Mausklick ist dort angekommen, wo die Sonde die
    Elementmitte gemessen hat."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            kulisse = await _kulisse_anlegen(client)
            assert await _klicks(client) == 0

            result = await ui_click.ui_click_element({"selector": SELEKTOR})

            assert result["ok"] is True, result
            assert result["data"]["target"]["data_name"] == "tv-mcp-live-klickziel", result
            assert abs(result["data"]["x"] - kulisse["x"]) < 1.0, result
            assert abs(result["data"]["y"] - kulisse["y"]) < 1.0, result
            assert await _klicks(client) == 1
        finally:
            await _abraeumen(client)
            await client.close()

    asyncio.run(scenario())


def test_live_click_element_sagt_bei_verdecktem_ziel_ab() -> None:
    """Verdeckungsfall im echten DOM: ein Overlay liegt ueber der Zielmitte.
    Das Tool darf nicht klicken -- der Zaehler bleibt bei 0, und genau das
    macht die Absage ueberpruefbar statt bloss behauptet."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            await _kulisse_anlegen(client)
            verdecker = await client.evaluate(load_js("ui_click_verdecker_anlegen", js_dir=JS_DIR))
            assert verdecker.get("ok"), verdecker

            result = await ui_click.ui_click_element({"selector": SELEKTOR})

            assert result["ok"] is False, result
            assert result["status"] == "element_covered", result
            assert result["data"]["covered_by"]["data_name"] == "tv-mcp-live-verdecker", result
            assert await _klicks(client) == 0
        finally:
            await _abraeumen(client)
            await client.close()

    asyncio.run(scenario())


def test_live_click_element_dom_erreicht_das_verdeckte_ziel() -> None:
    """Gegenprobe zum Verdeckungsfall: derselbe Selektor, den der Mausweg
    abweist, kommt ueber method='dom' an -- der Zaehler steigt trotz Overlay."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            await _kulisse_anlegen(client)
            await client.evaluate(load_js("ui_click_verdecker_anlegen", js_dir=JS_DIR))

            result = await ui_click.ui_click_element({"selector": SELEKTOR, "method": "dom"})

            assert result["ok"] is True, result
            assert await _klicks(client) == 1
        finally:
            await _abraeumen(client)
            await client.close()

    asyncio.run(scenario())


def test_live_click_at_position_trifft_die_gemessene_stelle() -> None:
    """Koordinatenweg: geklickt wird die Mitte des Testziels. Das Tool meldet
    vorab, was dort liegt -- der Vergleich mit dem Zaehler zeigt, dass die
    Meldung und der tatsaechliche Treffer dasselbe Element meinen."""

    async def scenario() -> None:
        client = await _page_client()
        try:
            kulisse = await _kulisse_anlegen(client)

            result = await ui_click.ui_click_at_position({"x": kulisse["x"], "y": kulisse["y"]})

            assert result["ok"] is True, result
            assert result["data"]["target"]["data_name"] == "tv-mcp-live-klickziel", result
            assert await _klicks(client) == 1
        finally:
            await _abraeumen(client)
            await client.close()

    asyncio.run(scenario())


def test_live_click_at_position_ausserhalb_des_fensters_klickt_nicht() -> None:
    async def scenario() -> None:
        client = await _page_client()
        try:
            await _kulisse_anlegen(client)
            groesse = await client.evaluate("({width: window.innerWidth, height: window.innerHeight})")

            result = await ui_click.ui_click_at_position({"x": groesse["width"] + 50, "y": 100})

            assert result["ok"] is False, result
            assert result["status"] == "position_out_of_viewport", result
            assert await _klicks(client) == 0
        finally:
            await _abraeumen(client)
            await client.close()

    asyncio.run(scenario())
