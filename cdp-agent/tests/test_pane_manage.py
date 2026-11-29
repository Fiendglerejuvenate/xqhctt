# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`multichart_list_charts`, `multichart_set_grid`, `multichart_set_active_chart` -- Kontraktform,
Ground-Truth-Handhabung (DOM statt `getAll().length`) und Index-Pruefungen ohne
echten Browser. Ob die injizierten JS-Bausteine in der echten Seite
greifen, beweist erst `test_pane_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import pane_manage

PANE_PROBE_STABLE = {"ready_api": True, "pane_count": 2}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pane_manage, "resolve_chart_client", fake_resolver)


def _snapshot(panes: list[dict]) -> dict:
    return {"ok": True, "pane_count": len(panes), "panes": panes}


def _pane(index: int, symbol: str, active: bool) -> dict:
    return {"index": index, "symbol": symbol, "active": active, "rect": {"left": index * 100, "top": 0, "width": 100, "height": 100}}


# -- multichart_list_charts --------------------------------------------------------------------


def test_pane_list_liefert_panes_ohne_interne_rect_daten(monkeypatch) -> None:
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_list_charts({}))

    assert result["ok"] is True
    assert result["data"]["pane_count"] == 2
    assert result["data"]["panes"] == [
        {"chart_index": 0, "symbol": "BINANCE:BTCUSDT", "active": True},
        {"chart_index": 1, "symbol": "COINBASE:ETHUSD", "active": False},
    ]
    assert "rect" not in result["data"]["panes"][0]


def test_pane_list_meldet_fehlschlag_ohne_ausnahme(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "TradingViewApi nicht verfuegbar"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_list_charts({}))

    assert result["ok"] is False
    assert result["status"] == "pane_snapshot_unavailable"


# -- multichart_set_grid ----------------------------------------------------------------


def test_pane_set_layout_lehnt_leeren_wert_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerem layout")

    monkeypatch.setattr(pane_manage, "resolve_chart_client", fail_if_called)

    result = asyncio.run(pane_manage.multichart_set_grid({"layout": ""}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_pane_set_layout_uebersetzt_single_alias_auf_gemessenen_code(monkeypatch) -> None:
    panes = [_pane(0, "BINANCE:BTCUSDT", True)]
    client = ScriptedClient(
        [
            {"ok": True},  # pane_set_layout.js
            PANE_PROBE_STABLE,
            PANE_PROBE_STABLE,
            PANE_PROBE_STABLE,  # wait_for_pane_count_stable: 3x stabil
            _snapshot(panes),
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(pane_manage.multichart_set_grid({"layout": "single"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["layout"] == "single"
    assert result["data"]["code"] == "s"
    assert result["side_effects"] == ["pane_raster_geaendert"]
    # Der gesendete Code steckt im ersten (sanitisierten) Ausdruck.
    assert '"s"' in client.expressions[0]


def test_pane_set_layout_von_tradingview_abgelehnter_code_meldet_layout_rejected(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "TypeError: Cannot read properties of undefined"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_set_grid({"layout": "2x2"}))

    assert result["ok"] is False
    assert result["status"] == "layout_rejected"
    assert result["data"]["requested"] == "2x2"


# -- multichart_set_active_chart ----------------------------------------------------------------------


def test_pane_focus_lehnt_fehlenden_index_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff ohne index")

    monkeypatch.setattr(pane_manage, "resolve_chart_client", fail_if_called)

    result = asyncio.run(pane_manage.multichart_set_active_chart({}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_pane_focus_index_ausserhalb_des_rasters(monkeypatch) -> None:
    panes = [_pane(0, "BINANCE:BTCUSDT", True)]
    client = ScriptedClient([_snapshot(panes)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_set_active_chart({"chart_index": 5}))

    assert result["ok"] is False
    assert result["status"] == "pane_index_out_of_range"
    assert result["data"]["pane_count"] == 1


def test_pane_focus_bereits_aktiv_ist_ein_no_op(monkeypatch) -> None:
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_set_active_chart({"chart_index": 0}))

    assert result["ok"] is True
    assert result["data"]["already_active"] is True
    assert client.calls == []  # kein Klick noetig


def test_pane_focus_klickt_und_verifiziert_ueber_pane_snapshot(monkeypatch) -> None:
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient([_snapshot(before), _snapshot(after)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pane_manage.multichart_set_active_chart({"chart_index": 1}))

    assert result["ok"] is True, result
    assert result["data"]["already_active"] is False
    assert result["data"]["symbol"] == "COINBASE:ETHUSD"
    assert result["side_effects"] == ["pane_fokussiert"]
    # Echter Mausklick ueber die CDP-Input-Domain, nicht nur ein DOM-Event.
    methods = [method for method, _params in client.calls]
    assert methods == ["Input.dispatchMouseEvent", "Input.dispatchMouseEvent"]


def test_pane_focus_klick_ohne_wirkung_wiederholt_bis_focus_failed(monkeypatch) -> None:
    """`multichart_set_active_chart` wiederholt den Klick bis zu `FOCUS_CLICK_ATTEMPTS`x (gemessen:
    ein einzelner Klick kann eine mitten im Neuaufbau befindliche Pane verpuffen
    lassen) -- erst nach allen Versuchen ohne Wirkung `focus_failed`."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    responses = [_snapshot(before)] + [_snapshot(before)] * pane_manage.FOCUS_CLICK_ATTEMPTS
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(pane_manage.multichart_set_active_chart({"chart_index": 1}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    methods = [method for method, _params in client.calls]
    assert methods == ["Input.dispatchMouseEvent", "Input.dispatchMouseEvent"] * pane_manage.FOCUS_CLICK_ATTEMPTS
    assert len(sleep.calls) == pane_manage.FOCUS_CLICK_ATTEMPTS - 1
