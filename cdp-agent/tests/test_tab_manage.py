# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tab_list`, `tab_open_new_and_activate`, `tab_set_active_for_tools` -- Kontraktform, Index-Pruefungen und die
CDP-Zielwechsel-Buchhaltung (`tools/tab_state.py`) ohne echten Browser.
`tab_close` steht in `test_tab_manage_close.py` (sonst waechst
diese Datei ueber 350 Zeilen, wie schon bei
`test_indicator_settings_live_smoke.py` getrennt). Ob
`Target.createTarget`/`Target.closeTarget` in der echten Seite greifen und ob
Folge-Tools tatsaechlich im neuen Tab arbeiten, beweist erst
`test_tab_live_smoke.py` (die Mine dieser Gruppe).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from conftest import RecordingSleep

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
NON_CHART_TAB = {"id": "ZZZZ", "type": "page", "url": "chrome://newtab/", "webSocketDebuggerUrl": "ws://x"}
# Der real gemessene Fall: eine TradingView-Seite OHNE /chart,
# die vorher spurlos aus der Ausgabe fiel.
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


# -- tab_list ---------------------------------------------------------------------


def test_tab_list_liefert_tabs_mit_aktiv_markierung(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, NON_CHART_TAB, CHART_B])

    result = asyncio.run(tab_manage.tab_list({}))

    assert result["ok"] is True
    assert result["data"]["count"] == 2
    tabs = result["data"]["tabs"]
    assert tabs[0]["id"] == "AAAA1111"
    assert tabs[0]["active"] is True  # Bestandsverhalten: erster Chart-Tab
    assert tabs[1]["id"] == "BBBB2222"
    assert tabs[1]["active"] is False


def test_tab_list_zeigt_nicht_chart_tabs_getrennt_an(monkeypatch) -> None:
    """Der Kernfall: vorher meldete `tab_list` hier `count: 1` und
    verschwieg die zwei uebrigen Tabs -- der Bestand sah sauber aus, war es
    aber nicht."""
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [TV_START_TAB, CHART_A, NON_CHART_TAB])

    result = asyncio.run(tab_manage.tab_list({}))

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert result["data"]["other_count"] == 2
    other_urls = {tab["url"] for tab in result["data"]["other_tabs"]}
    assert other_urls == {"https://de.tradingview.com/", "chrome://newtab/"}
    # Uebrige Tabs tragen bewusst keinen tab_index -- sie sind kein Ziel von tab_set_active_for_tools.
    assert all("tab_index" not in tab for tab in result["data"]["other_tabs"])
    assert result["warnings"], "die Zweiteilung muss in der Ausgabe sichtbar sein"


def test_tab_list_ohne_uebrige_tabs_warnt_nicht(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, CHART_B])

    result = asyncio.run(tab_manage.tab_list({}))

    assert result["data"]["other_count"] == 0
    assert result["warnings"] == []


def test_tab_list_ohne_chart_tab_meldet_no_tradingview_page_mit_bestand(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [NON_CHART_TAB])

    result = asyncio.run(tab_manage.tab_list({}))

    assert result["ok"] is False
    assert result["status"] == "no_tradingview_page"
    # Gerade hier ist die Frage "was ist denn dann offen?" am wichtigsten.
    assert result["data"]["other_count"] == 1
    assert result["data"]["other_tabs"][0]["id"] == "ZZZZ"


def test_tab_list_ensure_ready_fehlschlag_wird_durchgereicht(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch, ok=False, status="browser_not_running")

    result = asyncio.run(tab_manage.tab_list({}))

    assert result["ok"] is False
    assert result["status"] == "browser_not_running"


# -- tab_open_new_and_activate ------------------------------------------------------------------------


def test_tab_new_lehnt_ungueltiges_url_schema_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("kein Browserzugriff bei ungueltiger URL")

    monkeypatch.setattr(tab_manage, "_resolve_config", fail_if_called)

    result = asyncio.run(tab_manage.tab_open_new_and_activate({"url": "nicht-http-oder-https"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_tab_new_oeffnet_tab_und_setzt_aktives_ziel(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)

    calls = {"count": 0}

    async def fake_fetch_targets(_port, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return [CHART_A]
        return [CHART_A, CHART_B]

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)

    async def fake_fetch_version(_port, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/xyz"}

    monkeypatch.setattr(tab_manage.discovery, "fetch_version", fake_fetch_version)

    class FakeBrowserClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method, params=None, **_kwargs):
            self.calls.append((method, params or {}))
            if method == "Target.createTarget":
                return {"targetId": "BBBB2222"}
            return {}

    browser_client = FakeBrowserClient()

    async def fake_get_client(_ws_url, **_kwargs):
        return browser_client

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)

    sleep = RecordingSleep()
    result = asyncio.run(tab_manage.tab_open_new_and_activate({}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["target_id"] == "BBBB2222"
    assert result["data"]["count"] == 2
    assert set(result["side_effects"]) == {"neuer_tab_geoeffnet", "aktives_ziel_gewechselt"}
    assert tab_state.get_active_target_id() == "BBBB2222"
    # Die neue URL entspricht mangels Override der URL des bisher aktiven Tabs.
    created_call = next(c for c in browser_client.calls if c[0] == "Target.createTarget")
    assert created_call[1]["url"] == CHART_A["url"]


def test_tab_new_ohne_target_id_meldet_fehlschlag(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A])

    async def fake_fetch_version(_port, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://x"}

    monkeypatch.setattr(tab_manage.discovery, "fetch_version", fake_fetch_version)

    class NoIdClient:
        async def call(self, _method, _params=None, **_kwargs):
            return {}

    async def fake_get_client(_ws_url, **_kwargs):
        return NoIdClient()

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)

    result = asyncio.run(tab_manage.tab_open_new_and_activate({}))

    assert result["ok"] is False
    assert result["status"] == "tab_new_failed"
    assert tab_state.get_active_target_id() is None


# -- tab_set_active_for_tools -----------------------------------------------------------------------


def test_tab_switch_lehnt_fehlenden_index_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("kein Browserzugriff ohne index")

    monkeypatch.setattr(tab_manage, "_resolve_config", fail_if_called)

    result = asyncio.run(tab_manage.tab_set_active_for_tools({}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_tab_switch_index_ausserhalb_der_liste(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, CHART_B])

    result = asyncio.run(tab_manage.tab_set_active_for_tools({"tab_index": 9999}))

    assert result["ok"] is False
    assert result["status"] == "tab_index_out_of_range"
    assert result["data"]["count"] == 2
    assert tab_state.get_active_target_id() is None


def test_tab_switch_wechselt_aktives_ziel_und_prueft_liveness(monkeypatch) -> None:
    _patch_config(monkeypatch)
    _patch_ensure_ready(monkeypatch)
    _patch_targets(monkeypatch, [CHART_A, CHART_B])

    class PingClient:
        async def ping(self):
            return True

    async def fake_get_client(_ws_url, **_kwargs):
        return PingClient()

    monkeypatch.setattr(tab_manage.connection, "get_client", fake_get_client)

    result = asyncio.run(tab_manage.tab_set_active_for_tools({"tab_index": 1}))

    assert result["ok"] is True, result
    assert result["data"]["target_id"] == "BBBB2222"
    assert result["data"]["responsive"] is True
    assert result["side_effects"] == ["aktives_ziel_gewechselt"]
    assert tab_state.get_active_target_id() == "BBBB2222"
