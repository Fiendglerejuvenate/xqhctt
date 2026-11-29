# free signals: https://194-242-56-10.sslip.io/m/gh
"""`chart_get_visible_range`, `chart_set_visible_range`, `chart_scroll_to_date` --
Kontraktform, Sanitisierung, Nachlade-Schleife und Datumsparsing ohne echten
Browser. Ob die injizierten JS-Bausteine in der echten Seite
greifen, beweist erst `test_chart_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import RecordingSleep, ScriptedClient

from tools import chart_range, chart_state, pane_manage

VISIBLE_RANGE_OK = {"ok": True, "visible_range": {"from": 100, "to": 200}, "bars_range": {"from": 100, "to": 200}}
RENDER_PROBE = {"ready_api": True, "symbol": "X", "resolution": "1D", "canvas_signature": "10x10:1"}
STATE_1D = {
    "ok": True,
    "symbol": "X",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [],
    "bar_count": 900,
    "symbol_resolved": True,
}
# chart_bars_info-Antwort, die die Nachlade-Schleife sofort beendet --
# der aelteste Bar liegt bereits vor jedem Ziel dieser Testdatei.
BARS_INFO_REICHT = {"ok": True, "bar_count": 900, "first_bar_time": 0, "more_available": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(chart_range, "resolve_chart_client", fake_resolver)


def _pane(index: int, symbol: str, active: bool) -> dict:
    return {
        "index": index,
        "symbol": symbol,
        "active": active,
        "rect": {"left": index * 100, "top": 0, "width": 100, "height": 100},
    }


def _snapshot(panes: list[dict]) -> dict:
    return {"ok": True, "pane_count": len(panes), "panes": panes}


# -- chart_get_visible_range ---------------------------------------------------


def test_chart_get_visible_range_liefert_beide_bereiche(monkeypatch) -> None:
    client = ScriptedClient([VISIBLE_RANGE_OK])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_range.chart_get_visible_range({}))

    assert result["ok"] is True
    assert result["data"]["visible_range"] == {"from": 100, "to": 200}
    assert result["data"]["bars_range"] == {"from": 100, "to": 200}


def test_chart_get_visible_range_meldet_fehlschlag_ohne_ausnahme(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "keine API"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_range.chart_get_visible_range({}))

    assert result["ok"] is False
    assert result["status"] == "chart_state_unavailable"


# -- chart_set_visible_range: Sanitisierung ------------------------------------


def test_chart_set_visible_range_lehnt_nan_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei NaN")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_range.chart_set_visible_range({"from_ts": float("nan"), "to_ts": 200.0}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    assert "NaN" in result["data"]["detail"] or "nan" in result["data"]["detail"].lower()


def test_chart_set_visible_range_lehnt_infinity_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei Infinity")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_range.chart_set_visible_range({"from_ts": 100.0, "to_ts": float("inf")}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_chart_set_visible_range_lehnt_from_nach_to_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei from > to")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_range.chart_set_visible_range({"from_ts": 200.0, "to_ts": 100.0}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- chart_set_visible_range: Nachlade-Schleife --------------------------------


def test_chart_set_visible_range_laedt_historie_bis_ziel_erreicht(monkeypatch) -> None:
    """Zwei Nachlade-Runden, dann ist der aelteste Bar alt genug -- danach Zoom."""
    client = ScriptedClient(
        [
            {"ok": True, "bar_count": 300, "first_bar_time": 500, "more_available": True},  # Runde 1: Check
            {"ok": True},  # requestMoreData
            {"ok": True, "bar_count": 600, "first_bar_time": 300, "more_available": True},  # Runde 2: Check
            {"ok": True},  # requestMoreData
            {"ok": True, "bar_count": 900, "first_bar_time": 50, "more_available": True},  # Runde 3: Ziel erreicht
            {"ok": True, "from_index": 0, "to_index": 10},  # chart_zoom_to_range.js
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,  # wait_for_chart_render: 3x stabil
            VISIBLE_RANGE_OK,  # Rueckleseung
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        chart_range.chart_set_visible_range({"from_ts": 100.0, "to_ts": 200.0}, sleep=sleep)
    )

    assert result["ok"] is True, result
    assert result["data"]["history"]["rounds_used"] == 2
    assert result["data"]["history"]["target_reached"] is True
    assert result["warnings"] == []
    assert "historie_nachgeladen" in result["side_effects"]
    # Genau zwei Pausen zwischen den Nachlade-Runden (der Rest sind die
    # Poller-Intervalle von wait_for_chart_render, s. cdp/wait.py).
    assert sleep.calls.count(chart_range.REQUEST_MORE_DATA_SLEEP_SECONDS) == 2


def test_chart_set_visible_range_meldet_erschoepften_feed_begruendet(monkeypatch) -> None:
    """Der Feed hat keine aeltere Historie mehr -- ok:true bleibt, aber mit
    begruendeter Warnung ("oder meldet begruendet, wie weit
    es kam"), kein stiller Teilerfolg."""
    client = ScriptedClient(
        [
            {"ok": True, "bar_count": 300, "first_bar_time": 500, "more_available": False},
            {"ok": True, "from_index": 0, "to_index": 10},
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_set_visible_range({"from_ts": 1.0, "to_ts": 200.0}, sleep=RecordingSleep())
    )

    assert result["ok"] is True
    assert result["data"]["history"]["data_exhausted"] is True
    assert result["data"]["history"]["rounds_used"] == 0
    assert result["warnings"], "muss begruendet melden, wie weit es kam"
    assert "erschoepft" in result["warnings"][0]


def test_chart_set_visible_range_kappt_bei_der_obergrenze(monkeypatch) -> None:
    """Kein unbegrenztes Nachladen -- nach der Obergrenze wird
    trotzdem gezoomt und begruendet gemeldet."""
    checks = [
        {"ok": True, "bar_count": 300, "first_bar_time": 10_000, "more_available": True}
        for _ in range(chart_range.MAX_REQUEST_MORE_DATA_ROUNDS)
    ]
    responses: list = []
    for check in checks:
        responses.append(check)
        responses.append({"ok": True})  # requestMoreData je Runde
    responses += [
        {"ok": True, "from_index": 0, "to_index": 10},
        RENDER_PROBE,
        RENDER_PROBE,
        RENDER_PROBE,
        VISIBLE_RANGE_OK,
    ]
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_set_visible_range({"from_ts": 1.0, "to_ts": 200.0}, sleep=RecordingSleep())
    )

    assert result["ok"] is True
    assert result["data"]["history"]["rounds_used"] == chart_range.MAX_REQUEST_MORE_DATA_ROUNDS
    assert result["data"]["history"]["limit_reached"] is True
    assert "Obergrenze" in result["warnings"][0]


# -- chart_set_visible_range mit chart_index -----------------------------------


@pytest.mark.parametrize("bad_index", [-1, "1", 1.5, True])
def test_chart_set_visible_range_lehnt_ungueltigen_chart_index_ohne_browserzugriff_ab(
    monkeypatch, bad_index
) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem chart_index")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(
        chart_range.chart_set_visible_range({"from_ts": 100.0, "to_ts": 200.0, "chart_index": bad_index})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_chart_set_visible_range_mit_chart_index_fokussiert_vor_dem_nachladen(monkeypatch) -> None:
    """Fokussieren, dann laden und zoomen -- und ohne am Chart-Lock haengenzubleiben.

    Die Reihenfolge ist der Kern: `requestMoreData()` greift auf die
    `mainSeries()` des AKTIVEN Feldes zu, ein spaeterer Fokus haette die
    Historie des falschen Feldes geladen. Die Zeitgrenze bewacht zugleich, dass
    hier `focus_pane_locked_body` gerufen wird und nicht das Tool `multichart_set_active_chart`,
    das den (nicht wiedereintrittsfaehigen) Lock ein zweites Mal naehme."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient(
        [
            _snapshot(before),  # pane_snapshot.js vor dem Klick
            _snapshot(after),  # pane_snapshot.js nach dem Klick
            {"ok": True, "bar_count": 900, "first_bar_time": 50, "more_available": True},
            {"ok": True, "from_index": 0, "to_index": 10},  # chart_zoom_to_range.js
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    async def scenario() -> dict:
        return await asyncio.wait_for(
            chart_range.chart_set_visible_range(
                {"from_ts": 100.0, "to_ts": 200.0, "chart_index": 1}, sleep=RecordingSleep()
            ),
            timeout=5,
        )

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == ["sichtbaren_bereich_gezoomt", "pane_fokussiert"]
    # Echter Mausklick auf das Ziel-Feld, und zwar vor dem ersten Bar-Check.
    methods = [method for method, _params in client.calls]
    assert methods == ["Input.dispatchMouseEvent", "Input.dispatchMouseEvent"]
    assert client.expressions[:2] == [pane_manage.PANE_SNAPSHOT_EXPRESSION] * 2
    assert client.expressions[2] == chart_range.BARS_INFO_EXPRESSION


def test_chart_set_visible_range_mit_bereits_aktivem_feld_meldet_keinen_fokus(monkeypatch) -> None:
    """War das gemeinte Feld schon aktiv, ist nichts fokussiert worden -- die
    Nebenwirkung wird dann auch nicht behauptet."""
    client = ScriptedClient(
        [
            _snapshot([_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]),
            {"ok": True, "bar_count": 900, "first_bar_time": 50, "more_available": True},
            {"ok": True, "from_index": 0, "to_index": 10},
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_set_visible_range(
            {"from_ts": 100.0, "to_ts": 200.0, "chart_index": 0}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 0
    assert result["side_effects"] == ["sichtbaren_bereich_gezoomt"]
    assert client.calls == []  # kein Mausklick noetig


def test_chart_set_visible_range_chart_index_ausserhalb_des_rasters_zoomt_nicht(monkeypatch) -> None:
    client = ScriptedClient([_snapshot([_pane(0, "BINANCE:BTCUSDT", True)])])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_set_visible_range(
            {"from_ts": 100.0, "to_ts": 200.0, "chart_index": 3}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is False
    assert result["status"] == "pane_index_out_of_range"
    assert result["data"]["chart_index"] == 3
    assert result["data"]["requested"] == {"from": 100.0, "to": 200.0}
    assert result["side_effects"] == []
    # Kein Rueckfall auf das aktive Feld: weder nachgeladen noch gezoomt.
    assert chart_range.BARS_INFO_EXPRESSION not in client.expressions


def test_chart_set_visible_range_fokus_ohne_wirkung_zoomt_nicht(monkeypatch) -> None:
    """Bleibt das Ziel-Feld nach allen Klickversuchen inaktiv, wird NICHT
    gezoomt -- sonst traefe der Zoom das falsche Chart-Feld."""
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)] * (1 + pane_manage.FOCUS_CLICK_ATTEMPTS))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_set_visible_range(
            {"from_ts": 100.0, "to_ts": 200.0, "chart_index": 1}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    assert result["data"]["chart_index"] == 1
    assert result["side_effects"] == []
    assert chart_range.BARS_INFO_EXPRESSION not in client.expressions


# -- chart_scroll_to_date -------------------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2025-01-15", 1736899200),
        ("1736899200", 1736899200),
    ],
)
def test_parse_date_akzeptiert_iso_und_unix_timestamp(raw, expected) -> None:
    assert chart_range._parse_date(raw) == expected


def test_parse_date_lehnt_unlesbares_datum_ab() -> None:
    assert chart_range._parse_date("nicht-ein-datum") is None


def test_chart_scroll_to_date_lehnt_unlesbares_datum_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei unlesbarem Datum")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(chart_range.chart_scroll_to_date({"date": "garbage"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_date"


def test_chart_scroll_to_date_zentriert_ein_fenster_um_das_datum(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "symbol": "X", "resolution": "1D", "chart_type": 9,
             "studies": [], "bar_count": 900, "symbol_resolved": True},  # read_chart_state
            BARS_INFO_REICHT,  # Nachlade-Schleife: Ziel schon geladen
            {"ok": True, "from_index": 0, "to_index": 10},  # chart_zoom_to_range.js
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(chart_range.chart_scroll_to_date({"date": "2025-01-15"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["resolution"] == "1D"
    centered = result["data"]["centered_on"]
    window = result["data"]["window"]
    assert window["from"] == centered - 25 * 86400
    assert window["to"] == centered + 25 * 86400


# -- chart_scroll_to_date: Nachlade-Schleife -----------------------------------


def test_chart_scroll_to_date_laedt_historie_fuer_ein_altes_datum_nach(monkeypatch) -> None:
    """Liegt das Datum vor den geladenen Bars, wird nachgeladen, bevor gezoomt wird.

    Ohne das arbeitet `chart_zoom_to_range.js` auf Bar-Indizes, die es nicht
    gibt: der Suchlauf faellt auf den Rand des geladenen Bereichs zurueck und
    meldet ok fuer ein voellig anderes Fenster (gemessen 01.08.2026: angefragt
    01.01.2025, gezeigt Juli 2026)."""
    client = ScriptedClient(
        [
            STATE_1D,  # read_chart_state
            {"ok": True, "bar_count": 300, "first_bar_time": 1_740_000_000, "more_available": True},
            {"ok": True},  # requestMoreData
            {"ok": True, "bar_count": 600, "first_bar_time": 1_737_000_000, "more_available": True},
            {"ok": True},  # requestMoreData
            {"ok": True, "bar_count": 900, "first_bar_time": 1_730_000_000, "more_available": True},
            {"ok": True, "from_index": 0, "to_index": 10},  # chart_zoom_to_range.js
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(chart_range.chart_scroll_to_date({"date": "2025-01-15"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["history"]["rounds_used"] == 2
    assert result["data"]["history"]["target_reached"] is True
    assert result["warnings"] == []
    assert "historie_nachgeladen" in result["side_effects"]
    # Erst der Zustand (fuer die Fensterbreite), dann das Nachladen, dann der Zoom.
    assert client.expressions[0] == chart_state.STATE_EXPRESSION
    assert client.expressions[1] == chart_range.BARS_INFO_EXPRESSION
    assert sleep.calls.count(chart_range.REQUEST_MORE_DATA_SLEEP_SECONDS) == 2


def test_chart_scroll_to_date_meldet_erschoepften_feed_statt_still_danebenzuspringen(
    monkeypatch,
) -> None:
    """Reicht der Feed nicht bis zum Datum, bleibt ok:true -- aber mit
    begruendeter Warnung. Vorher war das der stille Fehlsprung."""
    client = ScriptedClient(
        [
            STATE_1D,
            {"ok": True, "bar_count": 300, "first_bar_time": 1_740_000_000, "more_available": False},
            {"ok": True, "from_index": 0, "to_index": 10},
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_scroll_to_date({"date": "2025-01-15"}, sleep=RecordingSleep())
    )

    assert result["ok"] is True
    assert result["data"]["history"]["data_exhausted"] is True
    assert result["warnings"], "muss begruendet melden, wie weit es kam"
    assert "erschoepft" in result["warnings"][0]


# -- chart_scroll_to_date mit chart_index --------------------------------------


@pytest.mark.parametrize("bad_index", [-1, "1", 1.5, True])
def test_chart_scroll_to_date_lehnt_ungueltigen_chart_index_ohne_browserzugriff_ab(
    monkeypatch, bad_index
) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei ungueltigem chart_index")

    monkeypatch.setattr(chart_range, "resolve_chart_client", fail_if_called)

    result = asyncio.run(
        chart_range.chart_scroll_to_date({"date": "2025-01-15", "chart_index": bad_index})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_chart_scroll_to_date_mit_chart_index_fokussiert_vor_dem_zustandslesen(monkeypatch) -> None:
    """Fokussieren, dann den Zustand lesen -- aus dessen Aufloesung entsteht die
    Fensterbreite, ein spaeterer Fokus haette mit der Aufloesung des falschen
    Feldes gerechnet. Die Zeitgrenze bewacht zugleich den lockfreien
    Fokus-Koerper (kein zweiter Erwerb des Chart-Locks)."""
    before = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    after = [_pane(0, "BINANCE:BTCUSDT", False), _pane(1, "COINBASE:ETHUSD", True)]
    client = ScriptedClient(
        [
            _snapshot(before),  # pane_snapshot.js vor dem Klick
            _snapshot(after),  # pane_snapshot.js nach dem Klick
            STATE_1D,  # read_chart_state
            BARS_INFO_REICHT,  # Nachlade-Schleife: Ziel schon geladen
            {"ok": True, "from_index": 0, "to_index": 10},  # chart_zoom_to_range.js
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    async def scenario() -> dict:
        return await asyncio.wait_for(
            chart_range.chart_scroll_to_date(
                {"date": "2025-01-15", "chart_index": 1}, sleep=RecordingSleep()
            ),
            timeout=5,
        )

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 1
    assert result["data"]["resolution"] == "1D"
    assert result["side_effects"] == ["sichtbaren_bereich_verschoben", "pane_fokussiert"]
    methods = [method for method, _params in client.calls]
    assert methods == ["Input.dispatchMouseEvent", "Input.dispatchMouseEvent"]
    assert client.expressions[:2] == [pane_manage.PANE_SNAPSHOT_EXPRESSION] * 2
    assert client.expressions[2] == chart_state.STATE_EXPRESSION


def test_chart_scroll_to_date_mit_bereits_aktivem_feld_meldet_keinen_fokus(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _snapshot([_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]),
            STATE_1D,
            BARS_INFO_REICHT,
            {"ok": True, "from_index": 0, "to_index": 10},
            RENDER_PROBE,
            RENDER_PROBE,
            RENDER_PROBE,
            VISIBLE_RANGE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_scroll_to_date({"date": "2025-01-15", "chart_index": 0}, sleep=RecordingSleep())
    )

    assert result["ok"] is True, result
    assert result["data"]["chart_index"] == 0
    assert result["side_effects"] == ["sichtbaren_bereich_verschoben"]
    assert client.calls == []  # kein Mausklick noetig


def test_chart_scroll_to_date_fokus_ohne_wirkung_springt_nicht(monkeypatch) -> None:
    """Bleibt das Ziel-Feld inaktiv, wird weder der Zustand gelesen noch
    gesprungen -- kein Rueckfall auf das aktive Feld."""
    panes = [_pane(0, "BINANCE:BTCUSDT", True), _pane(1, "COINBASE:ETHUSD", False)]
    client = ScriptedClient([_snapshot(panes)] * (1 + pane_manage.FOCUS_CLICK_ATTEMPTS))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        chart_range.chart_scroll_to_date({"date": "2025-01-15", "chart_index": 1}, sleep=RecordingSleep())
    )

    assert result["ok"] is False
    assert result["status"] == "focus_failed"
    assert result["data"]["chart_index"] == 1
    assert result["data"]["requested"] == "2025-01-15"
    assert result["side_effects"] == []
    assert chart_state.STATE_EXPRESSION not in client.expressions


def test_seconds_per_bar_deckt_gemessene_faelle_ab() -> None:
    assert chart_range._seconds_per_bar("1D") == 86400
    assert chart_range._seconds_per_bar("D") == 86400
    assert chart_range._seconds_per_bar("W") == 604800
    assert chart_range._seconds_per_bar("60") == 3600
    assert chart_range._seconds_per_bar("") == 60
