# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Feldauswahl der letzten sieben Tools: `tv_draw_list_drawings`,
`tv_indicator_chart_get_inputs`, `tv_tab_list`, `tv_system_get_object_inventory`,
`tv_ui_click_element`, `tv_replay_get_status` -- gegen die
echte Registry, ohne Browser. `tv_draw_list_available_tools` bekommt hier
bewusst KEINEN Eintrag: die Feldauswahl fuegt ihm nichts hinzu (s. Bericht)
-- seine bestehende `group`-Zeilenauswahl ist bereits an anderer
Stelle geprueft (`test_draw_tools.py`).

Der Mechanismus selbst (die fuenf Formen, die drei Fehlerfaelle) ist bereits
generisch in `test_field_selection.py` bewiesen; hier steht nur, dass GENAU
DIESE sechs Tools ihn richtig anwenden -- Standard-Set ohne Angabe, `alles`
unveraendert gegen den direkten Aufruf gehalten. Die ScriptedClient-Folgen
sind aus den bestehenden Mock-Tests der jeweiligen Module uebernommen
(`test_draw_list.py`, `test_data_studies.py`, `test_tab_manage.py`,
`test_inventory.py`, `test_ui_click.py`, `test_replay_control.py`,
`test_dev_tools.py`), nicht neu erfunden.
"""

from __future__ import annotations

import argparse
import asyncio
from types import SimpleNamespace

import pytest
from conftest import ScriptedClient

from tools import draw_read, data_studies, inventory, inventory_readers, replay_read, tab_manage, tab_targets, ui_click
from tools.registry_adapters import build_cli_parser, dispatch_cli


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _ueber_cli(parser, tool_name: str, fields, **flags) -> dict:
    argv = [tool_name]
    for flag, value in flags.items():
        cli_flag = flag.replace("_", "-")
        if isinstance(value, bool):
            argv.append(f"--{cli_flag}" if value else f"--no-{cli_flag}")
        else:
            argv += [f"--{cli_flag}", str(value)]
    if fields is not None:
        argv += ["--fields", *fields]
    return asyncio.run(dispatch_cli(tool_name, parser.parse_args(argv)))


def _patch(monkeypatch, module, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(module, "resolve_chart_client", fake_resolver)


# -- tv_draw_list_drawings ----------------------------------------------------

_SHAPES_RESULT = {
    "ok": True,
    "shapes": [
        {"id": "shape_1", "type": "horizontal_line", "points": [{"price": 61234.56, "time": 1735689600}]},
        {"id": "shape_2", "type": "trend_line", "points": [{"price": 60000.0, "time": 1735689600}, {"price": 62000.0, "time": 1735776000}]},
    ],
}


def test_draw_list_drawings_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, draw_read, ScriptedClient([dict(_SHAPES_RESULT)]))

    ergebnis = _ueber_cli(cli_parser, "tv_draw_list_drawings", None)

    assert ergebnis["ok"] is True, ergebnis
    eintrag = ergebnis["data"]["shapes"][0]
    assert set(eintrag) == {"id", "type"}


def test_draw_list_drawings_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, draw_read, ScriptedClient([dict(_SHAPES_RESULT)]))
    direkt = asyncio.run(draw_read.draw_list_drawings({}))

    _patch(monkeypatch, draw_read, ScriptedClient([dict(_SHAPES_RESULT)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_draw_list_drawings", ["alles"])

    assert ueber_huelle == direkt


def test_draw_list_drawings_mit_plus_points(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, draw_read, ScriptedClient([dict(_SHAPES_RESULT)]))

    ergebnis = _ueber_cli(cli_parser, "tv_draw_list_drawings", ["+points"])

    assert ergebnis["data"]["shapes"][0]["points"] == [{"price": 61234.56, "time": 1735689600}]


# -- tv_indicator_chart_get_inputs --------------------------------------------

_INDICATOR_DETAIL = {
    "ok": True,
    "study_id": "P2xWTi",
    "description": "Strategie",
    "visible": False,
    "inputs": {"pineId": "USER;abc"},
}


def test_indicator_chart_get_inputs_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, data_studies, ScriptedClient([dict(_INDICATOR_DETAIL)]))

    ergebnis = _ueber_cli(cli_parser, "tv_indicator_chart_get_inputs", None, indicator_id="P2xWTi")

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"indicator_id", "description", "visible", "inputs"}


def test_indicator_chart_get_inputs_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, data_studies, ScriptedClient([dict(_INDICATOR_DETAIL)]))
    direkt = asyncio.run(data_studies.indicator_chart_get_inputs({"indicator_id": "P2xWTi"}))

    _patch(monkeypatch, data_studies, ScriptedClient([dict(_INDICATOR_DETAIL)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_indicator_chart_get_inputs", ["alles"], indicator_id="P2xWTi")

    assert ueber_huelle == direkt


def test_indicator_chart_get_inputs_mit_plus_diagnose_ergaenzt_blobs_filtered(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, data_studies, ScriptedClient([dict(_INDICATOR_DETAIL)]))

    ergebnis = _ueber_cli(cli_parser, "tv_indicator_chart_get_inputs", ["+diagnose"], indicator_id="P2xWTi")

    assert ergebnis["data"]["blobs_filtered"] is True


# -- tv_tab_list ---------------------------------------------------------------

_FAKE_CONFIG = SimpleNamespace(debug_port=9222)
_CHART_A = {
    "id": "AAAA1111", "type": "page", "title": "BTCUSDT",
    "url": "https://de.tradingview.com/chart/abc/",
    "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/AAAA1111",
}
_NON_CHART_TAB = {"id": "ZZZZ", "type": "page", "url": "chrome://newtab/", "webSocketDebuggerUrl": "ws://x"}


def _patch_tab_list(monkeypatch) -> None:
    monkeypatch.setattr(tab_manage, "_resolve_config", lambda overrides: (_FAKE_CONFIG, None))

    async def fake_ensure_ready(*, config=None):
        return {"ok": True, "status": "ok", "data": {}, "side_effects": [], "warnings": []}

    monkeypatch.setattr(tab_targets, "system_ensure_chart_session_ready", fake_ensure_ready)

    async def fake_fetch_targets(_port, **_kwargs):
        return [_CHART_A, _NON_CHART_TAB]

    monkeypatch.setattr(tab_targets.discovery, "fetch_targets", fake_fetch_targets)


def test_tab_list_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch_tab_list(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_tab_list", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"tabs", "count", "other_count"}


def test_tab_list_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch_tab_list(monkeypatch)
    direkt = asyncio.run(tab_manage.tab_list({}))

    _patch_tab_list(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_tab_list", ["alles"])

    assert ueber_huelle == direkt


def test_tab_list_mit_plus_other_tabs(monkeypatch, cli_parser) -> None:
    _patch_tab_list(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_tab_list", ["+other_tabs"])

    assert ergebnis["data"]["other_tabs"] == [{"id": "ZZZZ", "url": "chrome://newtab/", "title": None}]


# -- tv_system_get_object_inventory --------------------------------------------

_PINE_OK = {"ok": True, "status": "ok", "data": {"scripts": [{"editor_name": "a"}], "count": 1}}
_WATCHLIST_OK = {
    "ok": True, "status": "ok",
    "data": {"lists": [{"id": "l1", "name": "Krypto USDT", "symbols": 210, "sections": 0, "active": True, "is_system": False}], "count": 1},
}
_ALERTS_OK = {"ok": True, "status": "ok", "data": {"alerts": [{"name": "Alarm 1", "symbol": "BINANCE:BTCUSDT"}], "count": 1}}
_DRAWINGS_EMPTY_OK = {"ok": True, "status": "ok", "data": {"shapes": []}}
_CHART_OK = {
    "ok": True, "status": "ok",
    "data": {"symbol": "BINANCE:BTCUSDT", "resolution": "1D", "chart_type": 9, "indicators": [{"id": "s1", "name": "Volume", "visible": True}]},
}
_CLOSED_WIDGETBAR = {"ok": True, "open": False, "active_page": None}


class _FakeWidgetbarClient:
    def __init__(self, states: list[dict]) -> None:
        self._states = list(states)

    async def evaluate(self, _expression, **_kwargs) -> dict:
        return self._states.pop(0)


def _patch_inventory(monkeypatch) -> None:
    client = _FakeWidgetbarClient([dict(_CLOSED_WIDGETBAR), dict(_CLOSED_WIDGETBAR)])

    async def fake_resolver(_overrides, *, config=None):
        return client, config, None

    async def fake_toggle(_client, _panel, _action):
        return {"ok": True}

    async def _pine(_overrides, *, config=None):
        return _PINE_OK

    async def _watchlist(_overrides, *, config=None):
        return _WATCHLIST_OK

    async def _alerts(_overrides, *, config=None):
        return _ALERTS_OK

    async def _drawings(_overrides, *, config=None):
        return _DRAWINGS_EMPTY_OK

    async def _chart(_overrides, *, config=None):
        return _CHART_OK

    async def fake_is_editor_open(_client) -> bool:
        return False

    # Konfiguration als Attrappe -- sonst liest das Tool die echte `.env`.
    monkeypatch.setattr(inventory, "load_config", lambda _overrides: SimpleNamespace())
    monkeypatch.setattr(inventory, "resolve_chart_client", fake_resolver)
    monkeypatch.setattr(inventory_readers, "_toggle_widgetbar_panel", fake_toggle)
    monkeypatch.setattr(inventory_readers, "pine_list_scripts", _pine)
    monkeypatch.setattr(inventory_readers, "watchlist_list_all_lists", _watchlist)
    monkeypatch.setattr(inventory_readers, "alert_list_definitions", _alerts)
    monkeypatch.setattr(inventory_readers, "draw_list_drawings", _drawings)
    monkeypatch.setattr(inventory_readers, "chart_get_state", _chart)
    monkeypatch.setattr(inventory_readers.pine_common, "is_editor_open", fake_is_editor_open)


def test_object_inventory_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch_inventory(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_system_get_object_inventory", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {
        "pine_scripts", "watchlist", "alerts", "drawings", "chart", "compared", "checked", "deviations", "clean",
    }
    assert ergebnis["data"]["pine_scripts"] == {"count": 1, "names": ["a"]}


def test_object_inventory_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch_inventory(monkeypatch)
    direkt = asyncio.run(inventory.system_get_object_inventory({}))

    _patch_inventory(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_system_get_object_inventory", ["alles"])

    # `duration_seconds` ist gemessene Wanduhrzeit und
    # in ZWEI getrennten Laeufen nie gleich garantiert -- unter Last des vollen
    # Mock-Laufs wich genau dieser Schluessel ab (Repro 21.08.2026, 5/5 unter
    # CPU-Last). Er wird deshalb auf Existenz und Typ geprueft, nicht auf
    # Gleichheit; alles Uebrige bleibt der unveraenderte Vollvergleich.
    dauer_direkt = direkt["data"].pop("duration_seconds")
    dauer_huelle = ueber_huelle["data"].pop("duration_seconds")
    assert isinstance(dauer_direkt, float)
    assert isinstance(dauer_huelle, float)
    assert ueber_huelle == direkt


def test_object_inventory_mit_plus_diagnose_ergaenzt_binding_und_dauer(monkeypatch, cli_parser) -> None:
    _patch_inventory(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_system_get_object_inventory", ["+diagnose"])

    assert ergebnis["data"]["pine_editor_binding"] == {"checked": False, "reason": "editor_closed"}
    assert isinstance(ergebnis["data"]["duration_seconds"], float)


# -- tv_ui_click_element --------------------------------------------------------

_CLICK_PROBE = {
    "ok": True,
    "rect": {"left": 100.0, "top": 50.0, "width": 40.0, "height": 20.0},
    "x": 120.0,
    "y": 60.0,
    "in_viewport": True,
    "covered": False,
    "target": {"tag": "div", "data_name": "base", "id": None, "class": "widgetbar-tab"},
    "hit": {"tag": "div", "data_name": "base", "id": None, "class": "widgetbar-tab"},
    "viewport": {"width": 1920, "height": 1080},
}


def test_ui_click_element_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, ui_click, ScriptedClient([dict(_CLICK_PROBE)]))

    ergebnis = _ueber_cli(cli_parser, "tv_ui_click_element", None, selector='[data-name="base"]')

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"selector", "method", "target", "x", "y"}


def test_ui_click_element_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, ui_click, ScriptedClient([dict(_CLICK_PROBE)]))
    direkt = asyncio.run(ui_click.ui_click_element({"selector": '[data-name="base"]'}))

    _patch(monkeypatch, ui_click, ScriptedClient([dict(_CLICK_PROBE)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_ui_click_element", ["alles"], selector='[data-name="base"]')

    assert ueber_huelle == direkt


def test_ui_click_element_mit_plus_diagnose_ergaenzt_rect_und_viewport(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, ui_click, ScriptedClient([dict(_CLICK_PROBE)]))

    ergebnis = _ueber_cli(cli_parser, "tv_ui_click_element", ["+diagnose"], selector='[data-name="base"]')

    assert ergebnis["data"]["rect"] == _CLICK_PROBE["rect"]
    assert ergebnis["data"]["viewport"] == _CLICK_PROBE["viewport"]


# -- tv_replay_get_status -------------------------------------------------------

_LANDED_EPOCH = 1736121599
_EARLIEST_EPOCH = 1502928000
_REPLAY_STATUS = {
    "ok": True,
    "available": True,
    "mode_active": True,
    "at_past_point": True,
    "status_code": 3,
    "autoplay": False,
    "autoplay_delay_ms": 1000,
    "current_date_epoch": _LANDED_EPOCH,
    "selected_date_epoch": _LANDED_EPOCH,
    "earliest_date_epoch": _EARLIEST_EPOCH,
    "resolutions": ["1H", "1D"],
    "current_resolution": "1D",
    "auto_resolution": "1D",
    "symbol": "BINANCE:BTCUSDT",
    "chart_resolution": "1D",
    "bar_count": 1072,
    "last_bar_epoch": 1736035200,
    "trading": {"currency": "USDT", "position_qty": 1, "position_price": 98363.61, "net_profit": 0, "closed_trades": 0, "open_trades": 1},
    "saved_session_dialog": False,
}


def test_replay_get_status_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, replay_read, ScriptedClient([dict(_REPLAY_STATUS)]))

    ergebnis = _ueber_cli(cli_parser, "tv_replay_get_status", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {
        "available", "mode_active", "at_past_point", "autoplay", "current_date", "current_resolution", "symbol",
    }


def test_replay_get_status_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, replay_read, ScriptedClient([dict(_REPLAY_STATUS)]))
    direkt = asyncio.run(replay_read.replay_get_status({}))

    _patch(monkeypatch, replay_read, ScriptedClient([dict(_REPLAY_STATUS)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_replay_get_status", ["alles"])

    assert ueber_huelle == direkt


def test_replay_get_status_mit_plus_diagnose_ergaenzt_trading(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, replay_read, ScriptedClient([dict(_REPLAY_STATUS)]))

    ergebnis = _ueber_cli(cli_parser, "tv_replay_get_status", ["+diagnose"])

    assert ergebnis["data"]["trading"]["position_qty"] == 1
    assert ergebnis["data"]["bar_count"] == 1072
