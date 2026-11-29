# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Feldauswahl von `tv_chart_get_state`, `tv_symbol_search`,
`tv_alert_list_definitions`, `tv_alert_list_triggered_events`,
`tv_watchlist_delete_entire_list` und `tv_watchlist_list_all_lists` -- gegen
die echte Registry, ohne Browser.

Der Mechanismus selbst (die fuenf Formen, die drei Fehlerfaelle) ist bereits
generisch in `test_field_selection.py` bewiesen; hier steht nur, dass GENAU
DIESE sechs Tools ihn richtig anwenden -- Standard-Set ohne Angabe, `alles`
unveraendert gegen den direkten Aufruf gehalten. Die ScriptedClient-Folgen
sind aus den bestehenden Mock-Tests der jeweiligen Module uebernommen
(`test_chart_state.py`, `test_chart_symbols.py`, `test_alert_read.py`,
`test_alert_log.py`, `test_watchlist_delete.py`, `test_watchlist_lists.py`),
nicht neu erfunden.
"""

from __future__ import annotations

import argparse
import asyncio

import pytest
from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import alert_log, alert_read, chart_state, chart_symbols, watchlist_delete, watchlist_lists
from tools.registry_adapters import build_cli_parser, dispatch_cli


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _ueber_cli(parser, tool_name: str, fields, **flags) -> dict:
    argv = [tool_name]
    for flag, value in flags.items():
        cli_flag = flag.replace("_", "-")
        if isinstance(value, bool):
            # BooleanOptionalAction (s. `registry_adapters._cli_kwargs`): kein
            # Wert nach dem Flag, sondern `--flag`/`--no-flag`.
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


# -- tv_chart_get_state --------------------------------------------------------

_READY_STATE = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [{"id": "9MwEkq", "name": "Volatility Bands", "visible": True}],
    "bar_count": 300,
    "symbol_resolved": True,
    "error_card_present": False,
    "layout": {"id": 12345, "name": "Testlayout", "url": "aBcDeFgH"},
    "replay_active": False,
    "replay_mode_active": False,
    "replay_date": None,
    "has_changes": True,
}


def test_chart_get_state_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, chart_state, ScriptedClient([dict(_READY_STATE)]))

    ergebnis = _ueber_cli(cli_parser, "tv_chart_get_state", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {
        "symbol", "resolution", "chart_type", "indicators", "layout", "replay_active",
        "has_changes",
    }
    assert ergebnis["data"]["has_changes"] is True


def test_chart_get_state_has_changes_null_kippt_das_ergebnis_nicht(monkeypatch, cli_parser) -> None:
    """`hasChanges()` laesst sich nicht immer lesen (z. B. `_saveChartService`
    fehlt) -- dann liefert die JS-Seite `None`, und das darf `ok` nicht
    kippen: die uebrigen Felder des Standard-Sets bleiben unveraendert."""
    ungelesen = {**_READY_STATE, "has_changes": None}
    _patch(monkeypatch, chart_state, ScriptedClient([ungelesen]))

    ergebnis = _ueber_cli(cli_parser, "tv_chart_get_state", None)

    assert ergebnis["ok"] is True, ergebnis
    assert ergebnis["data"]["has_changes"] is None
    assert ergebnis["data"]["symbol"] == "BINANCE:BTCUSDT"


def test_chart_get_state_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, chart_state, ScriptedClient([dict(_READY_STATE)]))
    direkt = asyncio.run(chart_state.chart_get_state({}))

    _patch(monkeypatch, chart_state, ScriptedClient([dict(_READY_STATE)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_chart_get_state", ["alles"])

    assert ueber_huelle == direkt


def test_chart_get_state_mit_plus_diagnose_ergaenzt_bar_count_und_symbol_resolved(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, chart_state, ScriptedClient([dict(_READY_STATE)]))

    ergebnis = _ueber_cli(cli_parser, "tv_chart_get_state", ["+diagnose"])

    assert ergebnis["data"]["bar_count"] == 300
    assert ergebnis["data"]["symbol_resolved"] is True
    assert "replay_date" not in ergebnis["data"]  # bleibt Fachdatum, kein Diagnosefeld


# -- tv_symbol_search -----------------------------------------------------------

_SEARCH_RESULT = {
    "ok": True,
    "results": [
        {"symbol": "AAPL", "description": "Apple Inc.", "exchange": "NASDAQ", "type": "stock", "full_name": "NASDAQ:AAPL"}
    ],
    "count": 1,
    "symbols_remaining": 157,
}


def test_symbol_search_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, chart_symbols, ScriptedClient([dict(_SEARCH_RESULT)]))

    ergebnis = _ueber_cli(cli_parser, "tv_symbol_search", None, query="AAPL")

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"query", "type_filter", "results", "count", "symbols_remaining"}
    treffer = ergebnis["data"]["results"][0]
    assert set(treffer) == {"symbol", "description", "exchange"}


def test_symbol_search_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, chart_symbols, ScriptedClient([dict(_SEARCH_RESULT)]))
    direkt = asyncio.run(chart_symbols.symbol_search({"query": "AAPL"}))

    _patch(monkeypatch, chart_symbols, ScriptedClient([dict(_SEARCH_RESULT)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_symbol_search", ["alles"], query="AAPL")

    assert ueber_huelle == direkt


# -- tv_alert_list_definitions ---------------------------------------------------

_ALERT_PANEL_ALREADY_ON_ALERTS = {"ok": True, "open": True, "active_page": "alerts"}
_ALERT_TAB_ALREADY_LIST = {"ok": True, "previous_tab_id": "list", "was_active": True, "now_active": True}
_RAW_ALERT = {
    "alertId": "5555555555",
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "type": "price",
    "active": True,
    "lastStopReason": None,
    "name": "zz_test_alert",
    "message": "Preisalarm",
    "conditionType": "crossing",
    "threshold": 65000.0,
    "email": True,
    "mobilePush": False,
    "popup": True,
    "webhook": False,
}


def _alert_definitions_client() -> ScriptedClient:
    return ScriptedClient(
        [_ALERT_PANEL_ALREADY_ON_ALERTS, _ALERT_TAB_ALREADY_LIST, {"ok": True, "alerts": [dict(_RAW_ALERT)]}]
    )


def test_alert_definitions_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, alert_read, _alert_definitions_client())

    ergebnis = _ueber_cli(cli_parser, "tv_alert_list_definitions", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"alerts", "count"}
    eintrag = ergebnis["data"]["alerts"][0]
    assert set(eintrag) == {"alert_id", "symbol", "active", "name", "condition"}


def test_alert_definitions_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, alert_read, _alert_definitions_client())
    direkt = asyncio.run(alert_read.alert_list_definitions({}))

    _patch(monkeypatch, alert_read, _alert_definitions_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_alert_list_definitions", ["alles"])

    assert ueber_huelle == direkt


# -- tv_alert_list_triggered_events -----------------------------------------------

_LOG_TAB_ALREADY_ACTIVE = {"ok": True, "previous_tab_id": "log", "was_active": True, "now_active": True}
_RAW_EVENT = {
    "eventId": "11111111111",
    "firedAt": 1785387788,
    "firedAtIso": "2026-07-30T05:03:08.000Z",
    "fireTimeDisplay": "07:03:08",
    "symbol": "BINANCE:BTCUSDT",
    "ticker": "BTCUSDT",
    "name": "zz_test_log_090",
    "message": "zz_test_log_090 Protokollmessung",
    "webhookStatus": None,
}


def _alert_log_result() -> dict:
    return {
        "ok": True,
        "entries": [dict(_RAW_EVENT)],
        "filters": {"symbol": None, "resolution": None, "types": None},
        "fully_loaded": True,
    }


def _alert_log_client() -> ScriptedClient:
    # Panel stand schon auf "Protokoll" -- kein Wechsel, keine Rueckstellung
    # noetig (Vorbild `test_alert_log.py::test_alert_log_stellt_nichts_zurueck_wenn_protokoll_schon_aktiv_war`).
    return ScriptedClient([_ALERT_PANEL_ALREADY_ON_ALERTS, _LOG_TAB_ALREADY_ACTIVE, _alert_log_result()])


def test_alert_log_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, alert_log, _alert_log_client())

    ergebnis = _ueber_cli(cli_parser, "tv_alert_list_triggered_events", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"events", "count", "fully_loaded"}
    eintrag = ergebnis["data"]["events"][0]
    assert set(eintrag) == {"event_id", "fired_at", "fired_at_iso", "symbol", "name", "message"}


def test_alert_log_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, alert_log, _alert_log_client())
    direkt = asyncio.run(alert_log.alert_list_triggered_events({}))

    _patch(monkeypatch, alert_log, _alert_log_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_alert_list_triggered_events", ["alles"])

    assert ueber_huelle == direkt


def test_alert_log_mit_plus_diagnose_ergaenzt_filters(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, alert_log, _alert_log_client())

    ergebnis = _ueber_cli(cli_parser, "tv_alert_list_triggered_events", ["+diagnose"])

    assert ergebnis["data"]["filters"] == {"symbol": None, "resolution": None, "types": None}
    assert "ticker" not in ergebnis["data"]["events"][0]  # bleibt Fachdatum, kein Diagnosefeld


# -- tv_watchlist_delete_entire_list ---------------------------------------------------

_DELETE_PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
_DELETE_MENU_OPENED = {"ok": True}
_DELETE_CONFIRM_RECT = {"ok": True, "rect": {"left": 100.0, "top": 200.0, "width": 80.0, "height": 30.0}}
_DELETE_TEST_ROW = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": True}


def _watchlist_delete_client() -> ScriptedClient:
    return ScriptedClient(
        [
            _DELETE_PANEL_ALREADY_OPEN,
            _DELETE_MENU_OPENED,
            watchlist_menu_listing(),
            {"ok": True},  # "Liste oeffnen" geklickt
            {"ok": True, "rows": [_DELETE_TEST_ROW, {"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
            {"ok": True},  # remove-button-Klick (action-4) auf die Zeile
            _DELETE_CONFIRM_RECT,  # Rect fuer yes-btn
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},  # nach Bestaetigung
        ]
    )


def test_watchlist_delete_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, watchlist_delete, _watchlist_delete_client())

    ergebnis = _ueber_cli(
        cli_parser, "tv_watchlist_delete_entire_list", None, name="zz_test_watchlist", confirm=True
    )

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"name", "before_count", "after_count"}


def test_watchlist_delete_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    sleep = RecordingSleep()
    _patch(monkeypatch, watchlist_delete, _watchlist_delete_client())
    direkt = asyncio.run(
        watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep)
    )

    _patch(monkeypatch, watchlist_delete, _watchlist_delete_client())
    ueber_huelle = _ueber_cli(
        cli_parser, "tv_watchlist_delete_entire_list", ["alles"], name="zz_test_watchlist", confirm=True
    )

    assert ueber_huelle == direkt


# -- tv_watchlist_list_all_lists ------------------------------------------------------

_LIST_ALL_PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
_LIST_ALL_MENU_OPENED = {"ok": True}
_LIST_ALL_ROWS = {
    "ok": True,
    "rows": [
        {"id": "11111111", "title": "Krypto USDT", "symbols": 210, "sections": 0, "active": True},
        {"id": "222222222", "title": "Aktien", "symbols": 21, "sections": 2, "active": False},
        {"id": "deleted_symbols_list_id", "title": "Gelöschte Symbole", "symbols": 4, "sections": 0, "active": False},
    ],
}


def _watchlist_list_all_client() -> ScriptedClient:
    return ScriptedClient(
        [
            _LIST_ALL_PANEL_ALREADY_OPEN,
            _LIST_ALL_MENU_OPENED,
            watchlist_menu_listing(),
            {"ok": True},  # "Liste oeffnen" geklickt
            dict(_LIST_ALL_ROWS),
        ]
    )


def test_watchlist_list_all_lists_ohne_angabe_liefert_standard_set_ohne_sections(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, watchlist_lists, _watchlist_list_all_client())

    ergebnis = _ueber_cli(cli_parser, "tv_watchlist_list_all_lists", None)

    assert ergebnis["ok"] is True, ergebnis
    assert ergebnis["data"]["count"] == 3
    eintrag = ergebnis["data"]["lists"][0]
    assert set(eintrag) == {"id", "name", "symbols", "active", "is_system"}


def test_watchlist_list_all_lists_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, watchlist_lists, _watchlist_list_all_client())
    direkt = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    _patch(monkeypatch, watchlist_lists, _watchlist_list_all_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_watchlist_list_all_lists", ["alles"])

    assert ueber_huelle == direkt


def test_watchlist_list_all_lists_mit_plus_sections(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, watchlist_lists, _watchlist_list_all_client())

    ergebnis = _ueber_cli(cli_parser, "tv_watchlist_list_all_lists", ["+sections"])

    assert ergebnis["data"]["lists"][0]["sections"] == 0
