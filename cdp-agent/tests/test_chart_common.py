"""`resolve_chart_client()` -- der gemeinsame Aufbau aller neun Chart-Tools,
einmal direkt getestet statt vierfach indirekt."""

from __future__ import annotations

import asyncio

from config import BrowserConfig

from tools import chart_common, ensure_ready

CONFIG = BrowserConfig(
    browser="brave",
    process_name="brave.exe",
    debug_port=9222,
    browser_path=r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    profile=r"D:\4_Devzone\tv-automation-profile",
    chart_url="https://www.tradingview.com/chart/",
)


def test_resolve_chart_client_reicht_ensure_ready_fehlschlag_durch(monkeypatch) -> None:
    async def fake_ensure_ready(*, config, require_stable_bars=True):
        return {
            "ok": False,
            "status": "login_required",
            "warnings": ["Profil ist nicht angemeldet."],
            "side_effects": [],
            "data": {"logged_in": False},
        }

    monkeypatch.setattr(chart_common, "system_ensure_chart_session_ready", fake_ensure_ready)

    client, config, failure = asyncio.run(chart_common.resolve_chart_client({}, config=CONFIG))

    assert client is None
    assert config is CONFIG
    assert failure["ok"] is False
    assert failure["status"] == "login_required"
    assert failure["data"] == {"logged_in": False}


def test_resolve_chart_client_meldet_fehlende_chartseite(monkeypatch) -> None:
    async def fake_ensure_ready(*, config, require_stable_bars=True):
        return {"ok": True, "status": "ok", "warnings": [], "side_effects": [], "data": {}}

    async def fake_fetch_targets(port):
        return [{"type": "page", "url": "https://www.tradingview.com/"}]  # keine /chart-Seite

    monkeypatch.setattr(chart_common, "system_ensure_chart_session_ready", fake_ensure_ready)
    monkeypatch.setattr(chart_common.discovery, "fetch_targets", fake_fetch_targets)

    client, config, failure = asyncio.run(chart_common.resolve_chart_client({}, config=CONFIG))

    assert client is None
    assert failure["ok"] is False
    assert failure["status"] == "no_tradingview_page"


def test_resolve_chart_client_liefert_client_bei_offener_chartseite(monkeypatch) -> None:
    async def fake_ensure_ready(*, config, require_stable_bars=True):
        return {"ok": True, "status": "ok", "warnings": [], "side_effects": [], "data": {}}

    async def fake_fetch_targets(port):
        return [
            {"type": "page", "url": "https://www.tradingview.com/chart/abc/", "webSocketDebuggerUrl": "ws://x"}
        ]

    sentinel = object()

    async def fake_get_client(ws_url, **kwargs):
        assert ws_url == "ws://x"
        return sentinel

    monkeypatch.setattr(chart_common, "system_ensure_chart_session_ready", fake_ensure_ready)
    monkeypatch.setattr(chart_common.discovery, "fetch_targets", fake_fetch_targets)
    monkeypatch.setattr(chart_common.connection, "get_client", fake_get_client)

    client, config, failure = asyncio.run(chart_common.resolve_chart_client({}, config=CONFIG))

    assert failure is None
    assert client is sentinel
    assert config is CONFIG


def test_resolve_chart_client_meldet_konfigurationsfehler_ohne_ensure_ready() -> None:
    """Eine unbrauchbare Konfiguration ist ein Befund, kein Absturz -- geprueft
    ueber echte `load_config()`, kein Monkeypatch noetig."""

    async def scenario():
        return await chart_common.resolve_chart_client({"port": "keine-zahl"})

    client, config, failure = asyncio.run(scenario())

    assert client is None
    assert config is None
    assert failure["ok"] is False
    assert failure["status"] == "config_error"


def test_resolve_chart_client_ist_an_ensure_ready_gebunden() -> None:
    """Regressionsnetz: der importierte Name muss auf `tools.ensure_ready.system_ensure_chart_session_ready`
    zeigen -- kein eigener Nachbau der Bereitstellungslogik."""
    assert chart_common.system_ensure_chart_session_ready is ensure_ready.system_ensure_chart_session_ready
