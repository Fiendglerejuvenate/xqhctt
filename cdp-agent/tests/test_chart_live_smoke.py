# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Chart gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`chart.setSymbol()`/`setResolution()`/`setChartType()`/`zoomToBarsRange()` in
der echten TradingView-Seite greifen, dass ein nicht aufloesbares Symbol
tatsaechlich erkannt und der Chart zurueckgestellt wird, und dass die
`requestMoreData()`-Schleife wirklich Historie nachlaedt.

Jeder Test benutzt `protected_chart_state` -- Symbol, Timeframe,
Chart-Typ, sichtbarer Bereich und Study-Sichtbarkeit stehen danach wieder wie
vorher, auch wenn ein Test mit einer Ausnahme abbricht.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_chart_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import chart_control, chart_range, chart_state, chart_symbols, layout_manage

pytestmark = pytest.mark.live


async def _fresh_state() -> dict:
    """Unabhaengiger Schnappschuss ueber das eigentliche Tool -- nicht ueber die
    Fixture, damit der Nachweis nicht an derselben Maschinerie haengt, die er
    belegen soll (Memory-Notiz "Nachweis misst, was der Nutzer sieht")."""
    result = await chart_state.chart_get_state({})
    assert result["ok"] is True, result
    return result["data"]


def _other_symbol(current: str) -> str:
    return "BINANCE:ETHUSDT" if current != "BINANCE:ETHUSDT" else "BINANCE:BTCUSDT"


def _other_timeframe(current: str) -> str:
    return "60" if current != "60" else "1D"


def _other_chart_type_name(current: int) -> str:
    return "Candles" if current != 1 else "HollowCandles"


# -- Kriterium: chart_get_state ist das Lese-Fundament, gruendlich geprueft --


def test_live_chart_get_state_liest_symbol_timeframe_typ_und_studies(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await chart_state.chart_get_state({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    data = result["data"]
    assert data["symbol"] == protected_chart_state["symbol"]
    assert data["resolution"] == protected_chart_state["resolution"]
    assert data["chart_type"] == protected_chart_state["chart_type"]
    assert isinstance(data["indicators"], list) and data["indicators"]
    assert isinstance(data["bar_count"], int) and data["bar_count"] > 0
    assert data["symbol_resolved"] is True
    assert set(result) == {"ok", "status", "warnings", "side_effects", "data"}


def test_live_chart_get_state_nennt_das_geladene_layout_und_es_deckt_sich_mit_layout_list(
    protected_chart_state,
) -> None:
    """Beweist, was kein Mock beweisen kann: dass der Pfad
    `_saveChartService._chartWidgetCollection.metaInfo` in der echten Seite
    greift und AUFLOESBARE Werte liefert.

    Die Gegenprobe laeuft ueber eine zweite, unabhaengige Quelle -- die
    gelesene `url` muss in `layout_list` (die `getSavedCharts()`-API) wirklich
    vorkommen. Ein Feld, das nur sich selbst bestaetigt, wuerde auch dann gruen
    bleiben, wenn `metaInfo` stille Platzhalter liefert.

    Reiner Lesezugriff: wechselt kein Layout und speichert nichts.
    """

    async def scenario() -> tuple[dict, dict]:
        try:
            return await chart_state.chart_get_state({}), await layout_manage.layout_list({})
        finally:
            await connection.close_all()

    state, listing = asyncio.run(scenario())

    assert state["ok"] is True, state
    layout = state["data"]["layout"]
    assert layout is not None, "Testlayout ist ein gespeichertes Layout -- 'layout' darf hier nicht None sein"
    assert set(layout) == {"id", "name", "url"}
    assert isinstance(layout["url"], str) and layout["url"], layout
    assert isinstance(layout["name"], str) and layout["name"], layout

    assert listing["ok"] is True, listing
    bekannte = {eintrag["url"]: eintrag for eintrag in listing["data"]["layouts"]}
    assert layout["url"] in bekannte, (
        f"gelesener Slug {layout['url']!r} steht in keinem gespeicherten Layout -- "
        f"metaInfo liefert keinen auflösbaren Wert"
    )
    # Feldgleichheit ist der Zweck der Namenswahl: beides muss ohne
    # Uebersetzung zusammenpassen, sonst taugt der Abgleich nicht.
    assert bekannte[layout["url"]]["name"] == layout["name"]
    assert str(bekannte[layout["url"]]["id"]) == str(layout["id"])


# -- Kriterium: Symbol-, Timeframe- und Chart-Typ-Wechsel wirken und werden --
# -- ueber chart_get_state zurueckgelesen (nicht ueber die Behauptung des ---
# -- schreibenden Tools) ------------------------------------------------------


def test_live_symbol_timeframe_und_typ_wechsel_wirken_und_werden_zurueckgelesen(
    protected_chart_state,
) -> None:
    baseline = protected_chart_state
    new_symbol = _other_symbol(baseline["symbol"])
    new_timeframe = _other_timeframe(baseline["resolution"])
    new_type_name = _other_chart_type_name(baseline["chart_type"])

    async def scenario() -> tuple[dict, dict, dict, dict]:
        try:
            symbol_result = await chart_control.chart_set_symbol({"symbol": new_symbol})
            timeframe_result = await chart_control.chart_set_timeframe({"timeframe": new_timeframe})
            type_result = await chart_control.chart_set_candle_type({"chart_type": new_type_name})
            # Unabhaengiger Rueck-Lesevorgang -- nicht die `data`-Felder der
            # schreibenden Aufrufe selbst, sondern ein frischer chart_get_state().
            fresh = await _fresh_state()
            return symbol_result, timeframe_result, type_result, fresh
        finally:
            await connection.close_all()

    symbol_result, timeframe_result, type_result, fresh = asyncio.run(scenario())

    assert symbol_result["ok"] is True, symbol_result
    assert timeframe_result["ok"] is True, timeframe_result
    assert type_result["ok"] is True, type_result

    assert fresh["symbol"] != baseline["symbol"], "Symbol hat sich laut unabhaengigem Read nicht geaendert"
    assert fresh["resolution"] != baseline["resolution"], "Timeframe unveraendert laut unabhaengigem Read"
    assert fresh["chart_type"] != baseline["chart_type"], "Chart-Typ unveraendert laut unabhaengigem Read"
    assert fresh["symbol_resolved"] is True
    assert fresh["bar_count"] > 0


# -- Kriterium: nicht existierendes Symbol -> ok:false, Chart danach intakt --


def test_live_nicht_existierendes_symbol_meldet_ok_false_und_chart_bleibt_intakt(
    protected_chart_state,
) -> None:
    baseline = protected_chart_state

    async def scenario() -> tuple[dict, dict]:
        try:
            result = await chart_control.chart_set_symbol(
                {"symbol": "THIS_SYMBOL_DOES_NOT_EXIST_XYZ123"}
            )
            fresh = await _fresh_state()
            return result, fresh
        finally:
            await connection.close_all()

    result, fresh = asyncio.run(scenario())

    assert result["ok"] is False, result
    assert result["status"] == "symbol_not_found", result
    assert result["warnings"], "Rollback muss als Warnung sichtbar sein"
    # Chart danach NACHWEISLICH intakt: unabhaengiger Read zeigt das Ausgangssymbol.
    assert fresh["symbol"] == baseline["symbol"], (fresh, baseline)
    assert fresh["symbol_resolved"] is True
    assert fresh["bar_count"] > 0


# -- Kriterium: Sanitisierung -- Anfuehrungszeichen, Backslash, NaN, Infinity -


def test_live_sanitisierung_anfuehrungszeichen_und_backslash_im_symbol(
    protected_chart_state,
) -> None:
    """Ein Symbol mit Anfuehrungszeichen/Backslash/JS-Injektionsversuch darf den
    injizierten Ausdruck nicht aufbrechen -- es landet als harmloses,
    nicht aufloesbares Symbol, nicht als JS-Fehler oder Seiten-Absturz."""
    baseline = protected_chart_state
    malicious = 'BOGUS"; window.__pwned__ = true; var x="\\'

    async def scenario() -> tuple[dict, dict]:
        try:
            result = await chart_control.chart_set_symbol({"symbol": malicious})
            fresh = await _fresh_state()
            return result, fresh
        finally:
            await connection.close_all()

    result, fresh = asyncio.run(scenario())

    assert result["ok"] is False, result
    assert result["status"] == "symbol_not_found", result
    assert fresh["symbol"] == baseline["symbol"], "Chart nach der Injektionsprobe nicht intakt"


def test_live_sanitisierung_nan_und_infinity_werden_vor_jedem_browserzugriff_abgelehnt(
    protected_chart_state,
) -> None:
    """NaN/Infinity erreichen nie den injizierten Ausdruck (`require_finite()`
    wirft vorher) -- geprueft ueber die echten Tool-Funktionen dieser
    Live-Sitzung, kein Mock."""

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            nan_result = await chart_range.chart_set_visible_range(
                {"from_ts": float("nan"), "to_ts": 1735689600.0}
            )
            inf_result = await chart_range.chart_set_visible_range(
                {"from_ts": 1735689600.0, "to_ts": float("inf")}
            )
            fresh = await _fresh_state()
            return nan_result, inf_result, fresh
        finally:
            await connection.close_all()

    nan_result, inf_result, fresh = asyncio.run(scenario())

    assert nan_result == {
        "ok": False,
        "status": "invalid_parameter",
        "warnings": [],
        "side_effects": [],
        "data": {"detail": "require_finite lehnt nan ab (NaN/Infinity)"},
    }
    assert inf_result == {
        "ok": False,
        "status": "invalid_parameter",
        "warnings": [],
        "side_effects": [],
        "data": {"detail": "require_finite lehnt inf ab (NaN/Infinity)"},
    }
    assert fresh["symbol_resolved"] is True  # Chart unberuehrt -- gar kein Browserzugriff noetig


# -- Kriterium: chart_set_visible_range laedt Historie ueber die initial ------
# -- geladenen Bars hinaus nach -----------------------------------------------


def test_live_set_visible_range_laedt_historie_ueber_initial_geladene_bars_hinaus(
    protected_chart_state,
) -> None:
    async def scenario() -> tuple[dict, dict, dict]:
        try:
            # Bekannter, tiefer Datensatz mit taeglicher Aufloesung -- deterministisch.
            await chart_control.chart_set_symbol({"symbol": "BINANCE:BTCUSDT"})
            await chart_control.chart_set_timeframe({"timeframe": "D"})

            before = await chart_range.chart_get_visible_range({})
            assert before["ok"] is True, before
            original_from = before["data"]["bars_range"]["from"]

            # Drei Jahre vor dem aktuell geladenen Fenster anfordern -- das
            # Chart haelt initial nur ~300 Bars, das erzwingt Nachladen.
            target_from = original_from - 3 * 365 * 86400
            result = await chart_range.chart_set_visible_range(
                {"from_ts": float(target_from), "to_ts": float(original_from)}
            )
            after = await chart_range.chart_get_visible_range({})
            return result, after, {"original_from": original_from, "target_from": target_from}
        finally:
            await connection.close_all()

    result, after, bounds = asyncio.run(scenario())

    assert result["ok"] is True, result
    history = result["data"]["history"]
    assert history["rounds_used"] > 0, "keine einzige Nachlade-Runde -- Nachweis wertlos"
    assert after["ok"] is True, after
    # Der sichtbare Bereich liegt danach nachweislich weiter zurueck als vorher geladen.
    assert after["data"]["visible_range"]["from"] <= bounds["original_from"], (after, bounds)
    if not history["target_reached"]:
        assert history["data_exhausted"] or history["limit_reached"], history
        assert result["warnings"], "muss begruendet melden, wie weit es kam"


def test_live_scroll_to_date_zentriert_ein_fenster(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await chart_range.chart_scroll_to_date({"date": "2024-06-01"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["centered_on"] == 1717200000
    assert result["data"]["actual"] is not None


# -- symbol_info / symbol_search: reine Lesezugriffe --------------------------


def test_live_symbol_info_und_symbol_search(protected_chart_state) -> None:
    async def scenario() -> tuple[dict, dict]:
        try:
            info = await chart_symbols.symbol_info({})
            search = await chart_symbols.symbol_search({"query": "AAPL"})
            return info, search
        finally:
            await connection.close_all()

    info, search = asyncio.run(scenario())

    assert info["ok"] is True, info
    assert info["data"]["symbol"] == protected_chart_state["symbol"].split(":")[-1]
    assert info["data"]["resolution"] == protected_chart_state["resolution"]

    assert search["ok"] is True, search
    assert search["data"]["count"] > 0
    assert any(r["symbol"] == "AAPL" for r in search["data"]["results"])


def test_live_symbol_search_ohne_treffer_ist_kein_fehler(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await chart_symbols.symbol_search({"query": "ZZZZNOPE9999XYZ"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["count"] == 0
    assert result["data"]["results"] == []
