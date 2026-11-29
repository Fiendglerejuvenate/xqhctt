# free signals: https://194-242-56-10.sslip.io/m/gh
"""Health-Check: vier Zustaende, einzeln und voneinander unterscheidbar.

Ohne Chrome, gegen gespeicherte `/json/version`- und `/json/list`-Antworten.
Was hier gruen ist, ist die Python-Auswertung — ob der JS-Ausdruck in der Seite
greift, beweist erst der Live-Smoke-Test.
"""

from __future__ import annotations

import asyncio
from typing import Optional

import pytest
from conftest import FakeClient, load_fixture

from cdp import connection, discovery
from cdp.errors import CdpConnectionError, CdpProtocolError
from config import BrowserConfig
from tools import health

CONFIG = BrowserConfig(browser="chrome", process_name="chrome.exe", debug_port=9222)


def _status_of(result: dict, name: str) -> str:
    return next(check["status"] for check in result["checks"] if check["name"] == name)


def _detail_of(result: dict, name: str) -> str:
    return next(check["detail"] for check in result["checks"] if check["name"] == name)


@pytest.fixture
def stub(monkeypatch):
    """Setzt alle vier Aussenkontakte des Health-Checks auf konfigurierbare Attrappen."""

    state = {
        "processes": {"chrome.exe", "explorer.exe"},
        "version": load_fixture("json_version"),
        "targets": load_fixture("json_list_tradingview"),
        "clients": {},
    }

    def fake_processes() -> Optional[set]:
        return state["processes"]

    async def fake_version(_port: int, **_kwargs) -> dict:
        value = state["version"]
        if isinstance(value, Exception):
            raise value
        return value

    async def fake_targets(_port: int, **_kwargs) -> list:
        value = state["targets"]
        if isinstance(value, Exception):
            raise value
        return value

    async def fake_get_client(ws_url: str, **_kwargs):
        client = state["clients"].get(ws_url)
        if client is None:
            client = FakeClient(
                call_result=load_fixture("browser_getversion"),
                evaluate_result=health.API_READY,
            )
            state["clients"][ws_url] = client
        return client

    monkeypatch.setattr(health, "_running_process_names", fake_processes)
    monkeypatch.setattr(discovery, "fetch_version", fake_version)
    monkeypatch.setattr(discovery, "fetch_targets", fake_targets)
    monkeypatch.setattr(connection, "get_client", fake_get_client)
    return state


def _run(config: BrowserConfig = CONFIG) -> dict:
    return asyncio.run(health.system_get_health(config=config))


def test_alles_in_ordnung(stub) -> None:
    result = _run()
    assert result["ok"] is True
    assert result["status"] == "ok"
    assert [check["status"] for check in result["checks"]] == ["ok"] * 4
    assert "de.tradingview.com" in _detail_of(result, "tradingview_page")


def test_der_injizierte_ausdruck_geht_durch_safe_string(stub) -> None:
    _run()
    page_client = stub["clients"]["ws://127.0.0.1:9222/devtools/page/AAAA1111"]
    expression = page_client.expressions[0]
    # Der Property-Name steht als JSON-Literal im Ausdruck, nicht roh eingesetzt.
    assert 'window["TradingViewApi"]' in expression
    assert "activeChart" in expression


def test_browser_laeuft_nicht(stub) -> None:
    stub["processes"] = {"explorer.exe"}
    result = _run()
    assert result["status"] == "browser_not_running"
    assert _status_of(result, "browser_running") == "fail"
    assert "chrome.exe" in _detail_of(result, "browser_running")
    # Die restlichen Stufen werden gar nicht erst versucht.
    assert [_status_of(result, name) for name in
            ("port_open", "cdp_responding", "tradingview_page")] == ["skipped"] * 3


def test_port_zu(stub) -> None:
    stub["version"] = CdpConnectionError("WinError 10061")
    result = _run()
    assert result["status"] == "port_closed"
    assert _status_of(result, "browser_running") == "ok"
    assert _status_of(result, "port_open") == "fail"
    assert "--remote-debugging-port" in _detail_of(result, "port_open")
    assert _status_of(result, "cdp_responding") == "skipped"


def test_cdp_antwortet_nicht(stub, monkeypatch) -> None:
    async def broken_client(_ws_url: str, **_kwargs):
        return FakeClient(error=CdpProtocolError("Verbindung steht, Antwort bleibt aus"))

    monkeypatch.setattr(connection, "get_client", broken_client)
    result = _run()
    assert result["status"] == "cdp_not_responding"
    assert _status_of(result, "port_open") == "ok"
    assert _status_of(result, "cdp_responding") == "fail"
    assert _status_of(result, "tradingview_page") == "skipped"


def test_kein_tradingview_tab(stub) -> None:
    stub["targets"] = load_fixture("json_list_no_tradingview")
    result = _run()
    assert result["status"] == "no_tradingview_page"
    assert _status_of(result, "cdp_responding") == "ok"
    assert _status_of(result, "tradingview_page") == "fail"
    assert "tradingview.com" in _detail_of(result, "tradingview_page")


def _with_page_state(monkeypatch, state):
    async def get_client(ws_url: str, **_kwargs):
        if "page" in ws_url:
            return FakeClient(evaluate_result=state)
        return FakeClient(call_result=load_fixture("browser_getversion"))

    monkeypatch.setattr(connection, "get_client", get_client)


def test_tab_ohne_tradingview_api(stub, monkeypatch) -> None:
    """Seite laedt noch — Tab ist da, das API-Objekt aber noch nicht."""
    _with_page_state(monkeypatch, health.API_MISSING)
    result = _run()
    assert result["status"] == "no_tradingview_page"
    assert "ohne TradingViewApi" in _detail_of(result, "tradingview_page")


def test_startseite_zaehlt_nicht_als_chartseite(stub, monkeypatch) -> None:
    """Live gemessen: die Startseite hat ein TradingViewApi, aber kein activeChart.

    Ein blosses `typeof !== 'undefined'` meldete hier gruen, obwohl nichts
    steuerbar ist — deshalb wird der Chart-Einstieg selbst geprueft.
    """
    _with_page_state(monkeypatch, health.API_WITHOUT_CHART)
    result = _run()
    assert result["ok"] is False
    assert result["status"] == "no_tradingview_page"
    detail = _detail_of(result, "tradingview_page")
    assert "ohne activeChart" in detail
    assert "/chart/" in detail


def test_prozessliste_nicht_abfragbar_blockiert_nicht(stub) -> None:
    """Ohne tasklist.exe (z. B. beim Testlauf ausserhalb von Windows) laeuft der Rest weiter."""
    stub["processes"] = None
    result = _run()
    assert _status_of(result, "browser_running") == "unknown"
    assert result["status"] == "ok"
    assert result["ok"] is True


def test_meldung_nennt_browser_und_port(stub) -> None:
    config = BrowserConfig(browser="brave", process_name="brave.exe", debug_port=9333)
    stub["processes"] = {"brave.exe"}
    result = asyncio.run(health.system_get_health(config=config))
    assert result["browser"] == "brave"
    assert result["process_name"] == "brave.exe"
    assert result["port"] == 9333
