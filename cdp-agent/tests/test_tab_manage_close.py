# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tab_close` -- eigene Datei, weil `test_tab_manage.py` sonst ueber 350 Zeilen
waechst (wie schon `test_indicator_settings_live_smoke.py`
getrennt wurde). Gleiche Hilfsfunktionen/Fixtures wie dort, hier dupliziert
statt importiert -- Test-Hilfen sind bewusst lokal, kein gemeinsames drittes
Modul nur fuer zwei Testdateien (Simplicity First).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from tools import tab_manage, tab_state, tab_targets

FAKE_CONFIG = SimpleNamespace(debug_port=9222)

CHART_A = {
    "id": "AAAA1111",
    "type": "page",
    "title": "BTCUSDT",
    "url": "https://de.tradingview.com/chart/abc/",
    "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/AAAA1111",
}
CHART_B = {
    "id": "BBBB2222",
    "type": "page",
    "title": "ETHUSD",
    "url": "https://de.tradingview.com/chart/def/",
    "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/BBBB2222",
}
CHART_C = {
    "id": "CCCC3333",
    "type": "page",
    "title": "AAPL",
    "url": "https://de.tradingview.com/chart/ghi/",
    "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/CCCC3333",
}
# Ueber `index` unerreichbar -- die Index-Liste kennt nur Chart-Tabs.
TV_START_TAB = {
    "id": "SSSS0000",
    "type": "page",
    "title": "TradingView",
    "url": "https://de.tradingview.com/",
    "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/SSSS0000",
}


@pytest.fixture(autouse=True)
def _reset_tab_state():
    tab_state.clear_active_target_id()
    yield
    tab_state.clear_active_target_id()


def _patch_ensure_ready(monkeypatch, *, ok: bool = True, status: str = "ok") -> None:
    async def fake_ensure_ready(*, config=None):
        return {"ok": ok, "status": status, "data": {}, "side_effects": [], "warnings": []}

    monkeypatch.setattr(tab_targets, "system_ensure_chart_session_ready", fake_ensure_ready)


def _patch_targets(monkeypatch, targets: list[dict]) -> None:
    async def fake_fetch_targets(_port, **_kwargs):
        return list(targets)

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)


def _patch_config(monkeypatch) -> None:
    monkeypatch.setattr(tab_manage, "_resolve_config", lambda overrides: (FAKE_CONFIG, None))


def test_tab_close_schliesst_den_letzten_tab_nicht(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A])

    result = asyncio.run(tab_manage.tab_close({}))

    assert result["ok"] is False
    assert result["status"] == "last_tab_protected"
    assert result["warnings"]


def test_tab_close_index_ausserhalb_der_liste(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, CHART_B])

    result = asyncio.run(tab_manage.tab_close({"tab_index": 9999}))

    assert result["ok"] is False
    assert result["status"] == "tab_index_out_of_range"


def test_tab_close_schliesst_nicht_aktiven_tab_ohne_ziel_reset(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)

    calls = {"count": 0}

    async def fake_fetch_targets(_port, **_kwargs):
        calls["count"] += 1
        return [CHART_A, CHART_B, CHART_C] if calls["count"] == 1 else [CHART_A, CHART_C]

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)

    async def fake_fetch_version(_port, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://x"}

    monkeypatch.setattr(tab_manage.discovery, "fetch_version", fake_fetch_version)

    class BrowserClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method, params=None, **_kwargs):
            self.calls.append((method, params or {}))
            return {"success": True}

    browser_client = BrowserClient()

    async def fake_get_client(_ws_url, **_kwargs):
        return browser_client

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)

    # Aktives Ziel ist CHART_A (Bestandsverhalten) -- Index 1 (CHART_B) wird geschlossen.
    result = asyncio.run(tab_manage.tab_close({"tab_index": 1}))

    assert result["ok"] is True, result
    assert result["data"]["closed_target_id"] == "BBBB2222"
    assert result["side_effects"] == ["tab_geschlossen"]
    close_call = next(c for c in browser_client.calls if c[0] == "Target.closeTarget")
    assert close_call[1]["targetId"] == "BBBB2222"
    assert tab_state.get_active_target_id() is None  # war nie gesetzt -- Bestandsverhalten bleibt


def _patch_browser_client(monkeypatch, targets_before: list[dict], targets_after: list[dict]):
    """Gemeinsamer Aufbau der `target_id`-Tests: erster `/json/list`-Abruf
    liefert den Bestand vor dem Schliessen, jeder weitere den danach."""
    calls = {"count": 0}

    async def fake_fetch_targets(_port, **_kwargs):
        calls["count"] += 1
        return list(targets_before) if calls["count"] == 1 else list(targets_after)

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)

    async def fake_fetch_version(_port, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://x"}

    monkeypatch.setattr(tab_manage.discovery, "fetch_version", fake_fetch_version)

    class BrowserClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method, params=None, **_kwargs):
            self.calls.append((method, params or {}))
            return {"success": True}

    browser_client = BrowserClient()

    async def fake_get_client(_ws_url, **_kwargs):
        return browser_client

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)
    return browser_client


def test_tab_close_schliesst_nicht_chart_tab_per_target_id(monkeypatch) -> None:
    """Der Startseiten-Tab war ueber die nach
    aussen gefuehrten Wege gar nicht erreichbar -- `--index` arbeitet auf der
    Chart-Liste, in der er nicht vorkommt."""
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    browser_client = _patch_browser_client(monkeypatch, [CHART_A, TV_START_TAB], [CHART_A])

    result = asyncio.run(tab_manage.tab_close({"target_id": "SSSS0000"}))

    assert result["ok"] is True, result
    assert result["data"]["closed_target_id"] == "SSSS0000"
    assert result["data"]["closed_tab_index"] is None  # uebrige Tabs haben keinen Index
    assert result["data"]["other_count"] == 0
    close_call = next(c for c in browser_client.calls if c[0] == "Target.closeTarget")
    assert close_call[1]["targetId"] == "SSSS0000"


def test_tab_close_per_target_id_schuetzt_den_letzten_chart_tab(monkeypatch) -> None:
    """Der Schutz gilt dem Chart-Bestand -- der neue Adressweg darf ihn nicht
    aushebeln."""
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, TV_START_TAB])

    result = asyncio.run(tab_manage.tab_close({"target_id": "AAAA1111"}))

    assert result["ok"] is False
    assert result["status"] == "last_tab_protected"


def test_tab_close_per_target_id_schliesst_chart_tab_mit_index(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_browser_client(monkeypatch, [CHART_A, CHART_B], [CHART_A])

    result = asyncio.run(tab_manage.tab_close({"target_id": "BBBB2222"}))

    assert result["ok"] is True, result
    assert result["data"]["closed_tab_index"] == 1  # Chart-Tabs behalten ihren Index


def test_tab_close_unbekannte_target_id(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, CHART_B, TV_START_TAB])

    result = asyncio.run(tab_manage.tab_close({"target_id": "gibt-es-nicht"}))

    assert result["ok"] is False
    assert result["status"] == "tab_target_not_found"
    assert result["data"]["other_count"] == 1


def test_tab_close_lehnt_index_und_target_id_gemeinsam_ab(monkeypatch) -> None:
    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("kein Browserzugriff bei widerspruechlicher Adressierung")

    monkeypatch.setattr(tab_manage, "_resolve_config", fail_if_called)

    result = asyncio.run(tab_manage.tab_close({"tab_index": 0, "target_id": "AAAA1111"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_tab_close_lehnt_leere_target_id_ab(monkeypatch) -> None:
    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("kein Browserzugriff bei leerer target_id")

    monkeypatch.setattr(tab_manage, "_resolve_config", fail_if_called)

    result = asyncio.run(tab_manage.tab_close({"target_id": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_tab_close_schliesst_aktiven_tab_und_setzt_ziel_zurueck(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    tab_state.set_active_target_id("BBBB2222")

    calls = {"count": 0}

    async def fake_fetch_targets(_port, **_kwargs):
        calls["count"] += 1
        return [CHART_A, CHART_B] if calls["count"] == 1 else [CHART_A]

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)

    async def fake_fetch_version(_port, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://x"}

    monkeypatch.setattr(tab_manage.discovery, "fetch_version", fake_fetch_version)

    class BrowserClient:
        async def call(self, _method, _params=None, **_kwargs):
            return {"success": True}

    async def fake_get_client(_ws_url, **_kwargs):
        return BrowserClient()

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)

    result = asyncio.run(tab_manage.tab_close({}))  # kein Index -- schliesst das aktive Ziel (BBBB2222)

    assert result["ok"] is True, result
    assert result["data"]["closed_target_id"] == "BBBB2222"
    assert set(result["side_effects"]) == {"tab_geschlossen", "aktives_ziel_zurueckgesetzt"}
    assert tab_state.get_active_target_id() is None
