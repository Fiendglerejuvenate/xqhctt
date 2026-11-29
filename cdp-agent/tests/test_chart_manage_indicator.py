# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`indicator_chart_remove_by_id` -- Vorher/Nachher-Diff, Parameterpruefung und
Chart-Feld-Wahl ohne echten Browser. Ob `removeEntity()` in der echten Seite
greift, beweist erst `test_indicator_live_smoke.py`.

Die Tests zum Anlegen per vollem Anzeigenamen sind entfallen -- das
Tool `tv_indicator_chart_add_by_exact_name` wurde am 01.08.2026 gestrichen,
weil `tv_indicator_search_add_chart` denselben Vorgang abdeckt. Ebenso
entfallen ist der Test auf eine unbekannte `action`: den Verteiler-Parameter
gibt es nicht mehr, seit aus dem einen Tool zwei geworden sind.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import RecordingSleep, ScriptedClient

from tools import chart_manage_indicator as manage
from tools import pane_manage

BEFORE_STATE = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [{"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True}],
    "bar_count": 784,
    "symbol_resolved": True,
}

TWO_STUDIES_STATE = dict(
    BEFORE_STATE,
    studies=BEFORE_STATE["studies"] + [{"id": "fBIobb", "name": "Relative Strength Index", "visible": True}],
)


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(manage, "resolve_chart_client", fake_resolver)


def _pane(index: int, symbol: str, active: bool) -> dict:
    return {
        "index": index,
        "symbol": symbol,
        "active": active,
        "rect": {"left": index * 100, "top": 0, "width": 100, "height": 100},
    }


def _snapshot(panes: list[dict]) -> dict:
    return {"ok": True, "pane_count": len(panes), "panes": panes}


# -- Entfernen ------------------------------------------------------------------


def test_remove_by_id_entfernt_studie(monkeypatch) -> None:
    client = ScriptedClient([TWO_STUDIES_STATE, {"ok": True}, BEFORE_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(manage.indicator_chart_remove_by_id({"indicator_id": "fBIobb"}))

    assert result["ok"] is True, result
    assert result["data"]["action"] == "remove"
    assert result["data"]["indicator_id"] == "fBIobb"
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 1
    assert result["side_effects"] == ["studie_entfernt"]


def test_remove_by_id_meldet_study_not_found_ohne_js_aufruf(monkeypatch) -> None:
    client = ScriptedClient([BEFORE_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(manage.indicator_chart_remove_by_id({"indicator_id": "NICHT_VORHANDEN"}))

    assert result["ok"] is False
    assert result["status"] == "study_not_found"
    assert len(client.expressions) == 1  # kein removeEntity()-Aufruf ins Leere


def test_remove_by_id_verlangt_indicator_id(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(manage, "resolve_chart_client", fail_if_called)

    result = asyncio.run(manage.indicator_chart_remove_by_id({}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_remove_by_id_meldet_fehlgeschlagene_entfernung(monkeypatch) -> None:
    """Die Studie ist nach `removeEntity()` noch da -- das ist ein Fehlschlag,
    kein Erfolg. Ohne die Nachkontrolle wuerde das Tool Wirkung behaupten,
    die es nicht hatte."""
    client = ScriptedClient([TWO_STUDIES_STATE, {"ok": True}, TWO_STUDIES_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(manage.indicator_chart_remove_by_id({"indicator_id": "fBIobb"}))

    assert result["ok"] is False
    assert result["status"] == "remove_failed"
    assert result["side_effects"] == []


# -- Entfernen mit chart_index --------------------------------------------------


@pytest.mark.parametrize("bad_index", [-1, "1", 1.5, True])
def test_remove_by_id_lehnt_ungueltigen_chart_index_ohne_browserzugriff_ab(
    monkeypatch, bad_index
) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem chart_index")

    monkeypatch.setattr(manage, "resolve_chart_client", fail_if_called)

    result = asyncio.run(
        manage.indicator_chart_remove_by_id({"indicator_id": "fBIobb", "chart_index": bad_index})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_remove_by_id_mit_chart_index_fokussiert_vor_dem_zustandslesen(monkeypatch) -> None:
    """Fokussieren, dann lesen und entfernen. Die Reihenfolge ist der Kern:
    `chart_get_state` und `removeEntity()` arbeiten am AKTIVEN Feld -- ein
    spaeterer Fokus haette die Entity-ID gegen die Studien des falschen Charts
    geprueft. Die Zeitgrenze bewacht zugleich, dass hier der lockfreie
    Fokus-Koerper laeuft und nicht das Tool `multichart_set_active_chart`, das den (nicht
    wiedereintrittsfaehigen) Chart-Lock ein zweites Mal naehme."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient(
        [_snapshot(before), _snapshot(after), TWO_STUDIES_STATE, {"ok": True}, BEFORE_STATE]
    )
    _patch_resolver(monkeypatch, client)

    async def scenario() -> dict:
        return await asyncio.wait_for(
            manage.indicator_chart_remove_by_id(
                {"indicator_id": "fBIobb", "chart_index": 1}, sleep=RecordingSleep()
            ),
            timeout=5,
        )

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == ["studie_entfernt", "pane_fokussiert"]
    assert client.expressions[:2] == [pane_manage.PANE_SNAPSHOT_EXPRESSION] * 2


def test_remove_by_id_mit_bereits_aktivem_feld_meldet_keinen_fokus(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _snapshot([_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]),
            TWO_STUDIES_STATE,
            {"ok": True},
            BEFORE_STATE,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        manage.indicator_chart_remove_by_id(
            {"indicator_id": "fBIobb", "chart_index": 0}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 0
    assert result["side_effects"] == ["studie_entfernt"]
    assert client.calls == []  # kein Mausklick noetig


def test_remove_by_id_fokus_ohne_wirkung_entfernt_nichts(monkeypatch) -> None:
    """Bleibt das Ziel-Feld inaktiv, wird weder gelesen noch entfernt -- kein
    Rueckfall auf das aktive Feld, sonst traefe es die falsche Studie."""
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)] * (1 + pane_manage.FOCUS_CLICK_ATTEMPTS))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        manage.indicator_chart_remove_by_id(
            {"indicator_id": "fBIobb", "chart_index": 1}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    assert result["data"]["chart_index"] == 1
    assert result["data"]["requested"] == "fBIobb"
    assert result["side_effects"] == []
