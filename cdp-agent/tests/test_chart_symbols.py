# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`symbol_info`, `symbol_search` -- Kontraktform und Sanitisierung ohne echten
Browser. Ob `searchSymbols()`/`symbolExt()` in der echten Seite
greifen, beweist erst `test_chart_live_smoke.py`.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from conftest import RecordingSleep, ScriptedClient

from tools import chart_symbols, pane_manage

SYMBOL_INFO_OK = {
    "ok": True,
    "symbol": "BTCUSDT",
    "full_name": "BINANCE:BTCUSDT",
    "exchange": "Binance",
    "description": "Bitcoin / TetherUS",
    "type": "spot",
    "pro_name": "BINANCE:BTCUSDT",
    "typespecs": ["crypto"],
    "resolution": "1D",
    "chart_type": 9,
}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(chart_symbols, "resolve_chart_client", fake_resolver)


def _pane(index: int, symbol: str, active: bool) -> dict:
    return {
        "index": index,
        "symbol": symbol,
        "active": active,
        "rect": {"left": index * 100, "top": 0, "width": 100, "height": 100},
    }


def _snapshot(panes: list[dict]) -> dict:
    return {"ok": True, "pane_count": len(panes), "panes": panes}


# -- symbol_info ----------------------------------------------------------------


def test_symbol_info_liefert_metadaten(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "symbol": "BTCUSDT",
                "full_name": "BINANCE:BTCUSDT",
                "exchange": "Binance",
                "description": "Bitcoin / TetherUS",
                "type": "spot",
                "pro_name": "BINANCE:BTCUSDT",
                "typespecs": ["crypto"],
                "resolution": "1D",
                "chart_type": 9,
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_info({}))

    assert result["ok"] is True
    assert result["data"]["symbol"] == "BTCUSDT"
    assert result["data"]["full_name"] == "BINANCE:BTCUSDT"
    assert result["data"]["exchange"] == "Binance"


def test_symbol_info_meldet_nicht_aufgeloestes_symbol_als_eigenen_grund(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "symbol_not_resolved"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_info({}))

    assert result["ok"] is False
    assert result["status"] == "symbol_not_resolved"


# -- symbol_info mit chart_index -----------------------------------------------


@pytest.mark.parametrize("bad_index", [-1, "1", 1.5, True])
def test_symbol_info_lehnt_ungueltigen_chart_index_ohne_browserzugriff_ab(
    monkeypatch, bad_index
) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem chart_index")

    monkeypatch.setattr(chart_symbols, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_symbols.symbol_info({"chart_index": bad_index}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_symbol_info_ohne_chart_index_fasst_die_panes_nicht_an(monkeypatch) -> None:
    """Der bisherige Ablauf bleibt unangetastet: ein einziger Aufruf, kein
    Pane-Snapshot, kein Fokuswechsel, kein chart_index im Ergebnis."""
    client = ScriptedClient([SYMBOL_INFO_OK])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_info({}))

    assert result["ok"] is True
    assert "chart_index" not in result["data"]
    assert result["side_effects"] == []
    assert client.calls == []
    assert pane_manage.PANE_SNAPSHOT_EXPRESSION not in client.expressions


def test_symbol_info_mit_chart_index_fokussiert_vor_dem_lesen(monkeypatch) -> None:
    """Fokussieren, dann lesen -- ein spaeterer Fokus haette die Metadaten des
    falschen Feldes geliefert. Die Zeitgrenze bewacht zugleich den lockfreien
    Fokus-Koerper (kein zweiter Erwerb des nicht wiedereintrittsfaehigen
    Chart-Locks)."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient([_snapshot(before), _snapshot(after), SYMBOL_INFO_OK])
    _patch_resolver(monkeypatch, client)

    async def scenario() -> dict:
        return await asyncio.wait_for(
            chart_symbols.symbol_info({"chart_index": 1}, sleep=RecordingSleep()), timeout=5
        )

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == ["pane_fokussiert"]
    assert client.expressions[:2] == [pane_manage.PANE_SNAPSHOT_EXPRESSION] * 2
    assert client.expressions[2] == chart_symbols.SYMBOL_INFO_EXPRESSION


def test_symbol_info_mit_bereits_aktivem_feld_meldet_keinen_fokus(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _snapshot([_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]),
            SYMBOL_INFO_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_info({"chart_index": 0}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 0
    assert result["side_effects"] == []
    assert client.calls == []  # kein Mausklick noetig


def test_symbol_info_fokus_ohne_wirkung_liest_nicht(monkeypatch) -> None:
    """Bleibt das Ziel-Feld inaktiv, wird gar nicht gelesen -- kein Rueckfall
    auf das aktive Feld, sonst gehoerten die Metadaten zum falschen Chart."""
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)] * (1 + pane_manage.FOCUS_CLICK_ATTEMPTS))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_info({"chart_index": 1}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == []
    assert chart_symbols.SYMBOL_INFO_EXPRESSION not in client.expressions


# -- symbol_search ----------------------------------------------------------------


def test_symbol_search_liefert_treffer(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "results": [
                    {"symbol": "AAPL", "description": "Apple Inc.", "exchange": "NASDAQ",
                     "type": "stock", "full_name": "NASDAQ:AAPL"}
                ],
                "count": 1,
                "symbols_remaining": 157,
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_search({"query": "AAPL"}))

    assert result["ok"] is True
    assert result["data"]["count"] == 1
    assert result["data"]["results"][0]["symbol"] == "AAPL"
    assert result["data"]["query"] == "AAPL"
    assert result["data"]["type_filter"] is None


def test_symbol_search_ohne_treffer_ist_kein_fehler(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "results": [], "count": 0, "symbols_remaining": 0}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_search({"query": "ZZZZNOPE9999XYZ"}))

    assert result["ok"] is True
    assert result["data"]["count"] == 0
    assert result["data"]["results"] == []


def test_symbol_search_lehnt_leere_query_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerer query")

    monkeypatch.setattr(chart_symbols, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_symbols.symbol_search({"query": "  "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_symbol_search_saeubert_anfuehrungszeichen_und_backslash_in_query(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "results": [], "count": 0, "symbols_remaining": 0}])
    _patch_resolver(monkeypatch, client)
    raw = 'AAPL"; alert(1); var x="\\'

    asyncio.run(chart_symbols.symbol_search({"query": raw}))

    literal = json.dumps(raw, ensure_ascii=True)
    assert literal in client.expressions[0]
    assert json.loads(literal) == raw


def test_symbol_search_gibt_type_filter_sauber_weiter(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "results": [], "count": 0, "symbols_remaining": 0}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_symbols.symbol_search({"query": "oil", "type_filter": "futures"}))

    assert result["data"]["type_filter"] == "futures"
    assert json.dumps("futures") in client.expressions[0]
