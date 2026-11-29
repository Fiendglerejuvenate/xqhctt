# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`chart_set_symbol`, `chart_set_timeframe`, `chart_set_candle_type` -- Kontraktform,
Sanitisierung und Entscheidungslogik ohne echten Browser. Ob die
injizierten JS-Bausteine in der echten Seite greifen, beweist erst
`test_chart_live_smoke.py`.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from conftest import RecordingSleep, ScriptedClient

from tools import chart_control, pane_manage

READY_PROBE = {"ready_api": True, "loading": False, "symbol": "X", "bar_count": 500}

STATE_AAPL = {
    "ok": True,
    "symbol": "BATS:AAPL",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [],
    "bar_count": 792,
    "symbol_resolved": True,
}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(chart_control, "resolve_chart_client", fake_resolver)


def _pane(index: int, symbol: str, active: bool) -> dict:
    return {
        "index": index,
        "symbol": symbol,
        "active": active,
        "rect": {"left": index * 100, "top": 0, "width": 100, "height": 100},
    }


def _snapshot(panes: list[dict]) -> dict:
    return {"ok": True, "pane_count": len(panes), "panes": panes}


# -- chart_set_symbol ---------------------------------------------------------


def test_chart_set_symbol_erfolgreich_liest_zustand_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "before": "BINANCE:BTCUSDT"},  # chart_set_symbol.js
            READY_PROBE,
            READY_PROBE,  # wait_for_chart_ready: 2x stabil
            {
                "ok": True,
                "symbol": "BATS:AAPL",
                "resolution": "1D",
                "chart_type": 9,
                "studies": [],
                "bar_count": 792,
                "symbol_resolved": True,
            },  # chart_get_state.js Rueckleseung
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": "AAPL"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["symbol"] == "BATS:AAPL"
    assert result["data"]["requested"] == "AAPL"
    assert result["data"]["before"] == "BINANCE:BTCUSDT"
    assert result["side_effects"] == ["symbol_gewechselt"]
    # Kein Rollback-Aufruf -- genau 4 evaluate()-Aufrufe.
    assert len(client.expressions) == 4


def test_chart_set_symbol_nicht_aufloesbar_stellt_vorheriges_symbol_wieder_her(monkeypatch) -> None:
    invalid_probe = {"ready_api": True, "loading": False, "symbol": "GARBAGE", "bar_count": 0}
    client = ScriptedClient(
        [
            {"ok": True, "before": "BINANCE:BTCUSDT"},  # chart_set_symbol.js
            invalid_probe,
            invalid_probe,  # wait_for_chart_ready: 2x stabil bei bar_count 0
            {"ok": True, "symbol": "GARBAGE", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 0, "symbol_resolved": False},  # Zustand nach dem Wechsel
            {"ok": True, "before": "GARBAGE"},  # Rollback: chart_set_symbol.js mit dem alten Symbol
            READY_PROBE,
            READY_PROBE,  # wait_for_chart_ready nach dem Rollback
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": "GARBAGE"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "symbol_not_found"
    assert result["data"]["restored_to"] == "BINANCE:BTCUSDT"
    assert result["warnings"], "Rollback muss als Warnung sichtbar sein"
    # Der Rollback-Aufruf muss tatsaechlich das VORHERIGE Symbol adressieren.
    rollback_expression = client.expressions[4]
    assert json.dumps("BINANCE:BTCUSDT") in rollback_expression


def test_chart_set_symbol_lehnt_leeren_string_ohne_browserzugriff_ab(monkeypatch) -> None:
    called = False

    async def fail_if_called(overrides, *, config=None):
        nonlocal called
        called = True
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(chart_control, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    assert called is False


@pytest.mark.parametrize(
    "raw_symbol",
    [
        'BOGUS"; alert(1); var x="',
        "C:\\Profile\\Automation\\..\\x",
    ],
)
def test_chart_set_symbol_saeubert_anfuehrungszeichen_und_backslash(monkeypatch, raw_symbol) -> None:
    """Ein Anfuehrungszeichen/Backslash im Symbolnamen darf den injizierten
    Ausdruck nicht aufbrechen -- `safe_string()` muss als JSON-Literal wirken."""
    client = ScriptedClient(
        [
            {"ok": True, "before": "BINANCE:BTCUSDT"},
            {"ready_api": True, "loading": False, "symbol": "x", "bar_count": 0},
            {"ready_api": True, "loading": False, "symbol": "x", "bar_count": 0},
            {"ok": True, "symbol": "x", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 0, "symbol_resolved": False},
            {"ok": True, "before": "x"},
            {"ready_api": True, "loading": False, "symbol": "x", "bar_count": 0},
            {"ready_api": True, "loading": False, "symbol": "x", "bar_count": 0},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": raw_symbol}, sleep=RecordingSleep()))

    assert result["ok"] is False  # Symbol existiert nicht -- aber KEINE Ausnahme
    set_expression = client.expressions[0]
    literal = json.dumps(raw_symbol, ensure_ascii=True)
    assert literal in set_expression
    # Das rohe Zeichen darf nicht unescaped im Ausdruck auftauchen (nur als JSON-Literal).
    assert json.loads(literal) == raw_symbol


# -- chart_set_symbol mit chart_index ------------------------------------------


def test_chart_set_symbol_ohne_chart_index_fokussiert_kein_chart_feld(monkeypatch) -> None:
    """Der Normalfall (ein einzelnes Chart-Feld) bleibt unveraendert: kein
    Pane-Snapshot, kein Mausklick, dieselben vier evaluate()-Aufrufe wie
    bisher."""
    client = ScriptedClient(
        [{"ok": True, "before": "BINANCE:BTCUSDT"}, READY_PROBE, READY_PROBE, STATE_AAPL]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": "AAPL"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert "chart_index" not in result["data"]
    assert result["side_effects"] == ["symbol_gewechselt"]
    assert client.calls == []  # kein Input.dispatchMouseEvent
    assert len(client.expressions) == 4


def test_chart_set_symbol_mit_chart_index_fokussiert_zuerst_das_gemeinte_feld(monkeypatch) -> None:
    """Fokussieren, dann setzen -- und ohne am Chart-Lock haengenzubleiben.

    Die Zeitgrenze ist der eigentliche Waechter: `chart_set_symbol` haelt hier
    das echte (nicht wiedereintrittsfaehige) Chart-Lock. Wuerde es statt
    `focus_pane_locked_body` das Tool `multichart_set_active_chart` rufen, das den Lock selbst
    nimmt, liefe der Aufruf in einen TimeoutError statt die Suite stehen zu
    lassen."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient(
        [
            _snapshot(before),  # pane_snapshot.js vor dem Klick
            _snapshot(after),  # pane_snapshot.js nach dem Klick
            {"ok": True, "before": "COINBASE:ETHUSD"},  # chart_set_symbol.js
            READY_PROBE,
            READY_PROBE,
            STATE_AAPL,
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    async def scenario() -> dict:
        return await asyncio.wait_for(
            chart_control.chart_set_symbol({"symbol": "AAPL", "chart_index": 1}, sleep=sleep),
            timeout=5,
        )

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["symbol"] == "BATS:AAPL"
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == ["symbol_gewechselt", "pane_fokussiert"]
    # Echter Mausklick auf das Ziel-Feld vor dem Symbolwechsel.
    methods = [method for method, _params in client.calls]
    assert methods == ["Input.dispatchMouseEvent", "Input.dispatchMouseEvent"]
    # Der Symbolwechsel kam NACH dem Fokus, nicht davor.
    assert json.dumps("AAPL") in client.expressions[2]


def test_chart_set_symbol_chart_index_ausserhalb_des_rasters_setzt_kein_symbol(monkeypatch) -> None:
    client = ScriptedClient([_snapshot([_pane(0, "BINANCE:BTCUSDT", True)])])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_control.chart_set_symbol({"symbol": "AAPL", "chart_index": 3}, sleep=RecordingSleep())
    )

    assert result["ok"] is False
    assert result["status"] == "pane_index_out_of_range"
    assert result["data"]["chart_index"] == 3
    assert result["data"]["requested"] == "AAPL"
    assert result["side_effects"] == []
    # Kein Rueckfall auf das aktive Feld: das Symbol wurde nirgends gesetzt.
    assert all(json.dumps("AAPL") not in expression for expression in client.expressions)


def test_chart_set_symbol_fokus_ohne_wirkung_setzt_kein_symbol(monkeypatch) -> None:
    """Bleibt das Ziel-Feld nach allen Klickversuchen inaktiv, wird das Symbol
    NICHT gesetzt -- sonst traefe es das falsche Chart-Feld."""
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    responses = [_snapshot(panes)] * (1 + pane_manage.FOCUS_CLICK_ATTEMPTS)
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_control.chart_set_symbol({"symbol": "AAPL", "chart_index": 1}, sleep=RecordingSleep())
    )

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == []
    assert all(json.dumps("AAPL") not in expression for expression in client.expressions)


@pytest.mark.parametrize("bad_index", [-1, "1", 1.5, True])
def test_chart_set_symbol_lehnt_ungueltigen_chart_index_ohne_browserzugriff_ab(
    monkeypatch, bad_index
) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem chart_index")

    monkeypatch.setattr(chart_control, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_control.chart_set_symbol({"symbol": "AAPL", "chart_index": bad_index}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- chart_set_timeframe -------------------------------------------------------


def test_chart_set_timeframe_erkennt_normalisierte_kurzform_als_erfolg(monkeypatch) -> None:
    """Gemessen (22.07.2026): TradingView normalisiert 'W' -> '1W'. Ein exakter
    String-Vergleich gegen den Rohwert waere hier faelschlich rot."""
    client = ScriptedClient(
        [
            {"ok": True, "before": "1D"},
            READY_PROBE,
            READY_PROBE,
            {"ok": True, "symbol": "X", "resolution": "1W", "chart_type": 9,
             "studies": [], "bar_count": 400, "symbol_resolved": True},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_control.chart_set_timeframe({"timeframe": "W"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["resolution"] == "1W"
    assert result["data"]["requested"] == "W"


def test_chart_set_timeframe_erkennt_abgelehnte_aufloesung(monkeypatch) -> None:
    """Gemessen (22.07.2026): eine unbekannte Aufloesung wirft nicht und aendert
    nichts -- Erkennung ueber die unveraenderte Aufloesung, nicht ueber eine
    Ausnahme."""
    client = ScriptedClient(
        [
            {"ok": True, "before": "1D"},
            READY_PROBE,
            READY_PROBE,
            {"ok": True, "symbol": "X", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 400, "symbol_resolved": True},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_control.chart_set_timeframe({"timeframe": "BOGUS_RES"}, sleep=RecordingSleep())
    )

    assert result["ok"] is False
    assert result["status"] == "resolution_rejected"
    assert result["data"]["resolution"] == "1D"


def test_chart_set_timeframe_saeubert_anfuehrungszeichen(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "before": "1D"},
            READY_PROBE,
            READY_PROBE,
            {"ok": True, "symbol": "X", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 400, "symbol_resolved": True},
        ]
    )
    _patch_resolver(monkeypatch, client)
    raw = 'D"; alert(1); "'

    asyncio.run(chart_control.chart_set_timeframe({"timeframe": raw}, sleep=RecordingSleep()))

    literal = json.dumps(raw, ensure_ascii=True)
    assert literal in client.expressions[0]


# -- chart_set_candle_type ------------------------------------------------------


def test_chart_set_candle_type_akzeptiert_namen_und_liest_zustand_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "before": 9},
            READY_PROBE,
            READY_PROBE,
            {"ok": True, "symbol": "X", "resolution": "1D", "chart_type": 1,
             "studies": [], "bar_count": 400, "symbol_resolved": True},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_control.chart_set_candle_type({"chart_type": "Candles"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["chart_type"] == 1
    assert result["data"]["before"] == 9
    # Die Zahl geht als reines Zahlenliteral in den Ausdruck, keine Anfuehrungszeichen.
    assert "__TYPE_NUM__" not in client.expressions[0]
    assert "1" in client.expressions[0]


def test_chart_set_candle_type_lehnt_unbekannten_namen_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem Chart-Typ")

    monkeypatch.setattr(chart_control, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_control.chart_set_candle_type({"chart_type": "Nonsense"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_chart_type"
    assert "candles" in result["data"]["valid"]


def test_chart_set_candle_type_lehnt_zahl_ausserhalb_0_bis_9_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem Chart-Typ")

    monkeypatch.setattr(chart_control, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_control.chart_set_candle_type({"chart_type": "99"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_chart_type"


def test_chart_set_candle_type_erkennt_abgelehnten_typ(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "before": 9},
            READY_PROBE,
            READY_PROBE,
            {"ok": True, "symbol": "X", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 400, "symbol_resolved": True},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_control.chart_set_candle_type({"chart_type": "1"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "chart_type_rejected"


def test_canonicalize_resolution_bildet_gemessene_normalisierung_nach() -> None:
    assert chart_control._canonicalize_resolution("W") == "1W"
    assert chart_control._canonicalize_resolution("D") == "1D"
    assert chart_control._canonicalize_resolution("60") == "60"
    assert chart_control._canonicalize_resolution("1D") == "1D"


def test_resolve_chart_type_akzeptiert_namen_leerzeichen_und_zahl() -> None:
    assert chart_control._resolve_chart_type("Hollow Candles") == 9
    assert chart_control._resolve_chart_type("candles") == 1
    assert chart_control._resolve_chart_type("3") == 3
    assert chart_control._resolve_chart_type("99") is None
    assert chart_control._resolve_chart_type("nonsense") is None
