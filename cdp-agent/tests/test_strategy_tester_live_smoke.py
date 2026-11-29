"""Live-Smoke-Test der Strategy-Tester-Tool-Gruppe gegen einen echten
Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann:
`reportData()` liefert in der echten Seite echte Zahlen (kein DOM-Scraping),
`window.TradingView.bottomWidgetBar.show()/hide()` wirkt wirklich auf das
Footer-Panel, die rechte Widgetbar (Watchlist/Alarme) reagiert auf den
gemessenen `data-name`-Klick, und der reale Trade-Knopf im Header
(`#header-toolbar-trade-desktop`) fuehrt tatsaechlich nur zu einer
Broker-Auswahl statt direkt zum Handelsfeld.

**Eigene Strategie statt Bestandsskript (24.07.2026):** Die vier Tests, die
eine echte Strategie brauchen, stellen sie jetzt SELBST auf dem Testlayout
her -- ueber
`strategy_indicator_id` (Modul-Fixture unten): `pine_create_editor_template` -> `pine_set_editor_source`
(`STRATEGY_SCRIPT`, ein minimales `strategy(...)`-Skript mit garantierten
Trades) -> `pine_compile_and_add_to_chart`, und entfernen die Study am Ende des Moduls wieder
ueber `indicator_chart_remove_by_id`. Vorher hing das Modul hart
an `KNOWN_STRATEGY_ID = "BFdZ44"` -- der Entity-ID einer echten
Nutzer-Strategie (`vwma_v4_dws`) vom alten Arbeits-Tab, die auf dem Testlayout
nicht existiert. Kein `pine_save` gegen ein Bestandsskript -- das Testskript
wird nicht in der Cloud gespeichert (nur der Editor-Inhalt).

**Gemessener Stolperstein:** `pine_create_editor_template`/`pine_set_editor_source`
loesen die Editor-Bindung NICHT -- ein Selbstkompilat ist nur beim ERSTEN
Compile-Versuch einer warmen Sitzung zuverlaessig ungebunden. Die vier Tests
teilen sich deshalb GENAU EINEN Compile-Versuch (Modul-Fixture, nicht je
Test) statt je einen eigenen zu riskieren. Blockiert TradingViews eigener
"Ungespeicherte Aenderungen"-Dialog das Hinzufuegen trotzdem
(`unsaved_changes_block_add_to_chart`), bricht die Fixture mit
`pytest.fail()` ab -- nicht mit `pytest.skip()` (der
Pruefgegenstand darf nie stillschweigend unbewiesen bleiben).

Jeder Test benutzt `protected_chart_state` (um Panel-Zustand
erweitert) -- Symbol/Timeframe/Studies/Panels stehen danach
wieder wie vorher, auch wenn ein Test mit einer Ausnahme abbricht.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_strategy_tester_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from cdp.keyboard import press_escape
from config import load_config
from tools import chart_manage_indicator, pine_compile, pine_scripts, pine_source
from tools import data_strategy_tester as dst
from tools import tab_manage, ui_panel
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live

# Poll-Budget fuer den Broker-Dialog nach Klick auf den Trade-Knopf: der
# ALLERERSTE Klick der Tab-Sitzung kann einen einmaligen
# JS-Chunk-Lazy-Load ausloesen, gemessen bis zu ~3s. Jeder folgende Klick
# oeffnete den Dialog reproduzierbar in unter 1s -- das Budget deckt den
# kalten Fall grosszuegig ab, ohne im warmen Fall spuerbar zu verlangsamen.
_DIALOG_POLL_TIMEOUT = 6.0
_DIALOG_POLL_INTERVAL = 0.3

# Minimales, selbst kompiliertes strategy(...)-Skript -- loest
# alle 20 Bars abwechselnd eine Long-Position aus/zu, garantiert also
# mehrere ausgefuehrte Trades ueber die 300 Bars des Testlayouts (BINANCE:
# BTCUSDT/1D), ohne von einem konkreten Symbol/Timeframe abzuhaengen.
STRATEGY_SCRIPT = (
    '//@version=6\n'
    'strategy("TV_MCP_LIVE_TEST_STRATEGY", overlay=true)\n'
    "if bar_index % 20 == 0\n"
    "    if strategy.position_size <= 0\n"
    '        strategy.entry("L", strategy.long)\n'
    "    else\n"
    '        strategy.close("L")\n'
)


def _run(coro_factory):
    async def scenario():
        try:
            return await coro_factory()
        finally:
            await connection.close_all()

    return asyncio.run(scenario())


@pytest.fixture(scope="module")
def strategy_indicator_id():
    """Legt einmal pro Modul-Lauf eine eigene `strategy(...)`-Study auf dem
    Testlayout an -- ersetzt die fest verdrahtete
    Fremd-Strategie `BFdZ44`. Alle vier betroffenen Tests teilen sich
    GENAU EINEN Compile-Versuch (s. Moduldocstring: nur der erste Versuch
    einer warmen Sitzung ist zuverlaessig ungebunden)."""

    async def compile_scenario():
        try:
            await pine_scripts.pine_create_editor_template({"script_type": "strategy"})
            set_result = await pine_source.pine_set_editor_source({"source": STRATEGY_SCRIPT})
            compile_result = await pine_compile.pine_compile_and_add_to_chart({})
            return set_result, compile_result
        finally:
            await connection.close_all()

    set_result, compile_result = asyncio.run(compile_scenario())
    assert set_result["ok"] is True, set_result

    if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
        pytest.fail(
            "Pine-Editor-Session war beim Testlauf bereits an ein gespeichertes Skript "
            "gebunden und geaendert -- TradingViews eigener 'Ungespeicherte Aenderungen'-"
            f"Dialog hat 'Dem Chart hinzufuegen' deshalb blockiert ({compile_result}). Kein "
            "Codefehler dieses Projekts, aber der Pruefgegenstand (eine selbst kompilierte "
            "Strategie mit ausgefuehrten Trades) liess sich so nicht herstellen -- ehrlich "
            "als Fehlschlag gemeldet statt stillschweigend uebersprungen."
        )

    assert compile_result["ok"] is True, compile_result
    assert compile_result["data"].get("chart_effect") == "study_added", compile_result
    added_ids = compile_result["data"].get("added_indicator_ids") or []
    assert len(added_ids) == 1, compile_result
    indicator_id = added_ids[0]

    yield indicator_id

    async def cleanup_scenario():
        try:
            return await chart_manage_indicator.indicator_chart_remove_by_id(
                {"indicator_id": indicator_id}
            )
        finally:
            await connection.close_all()

    cleanup_result = asyncio.run(cleanup_scenario())
    assert cleanup_result.get("ok") is True, cleanup_result


# -- data_get_strategy_results -------------------------------------------


def test_live_strategy_results_liefert_echte_zahlen(protected_chart_state, strategy_indicator_id) -> None:
    result = _run(lambda: dst.data_get_strategy_results({"indicator_id": strategy_indicator_id}))

    assert result["ok"] is True, result
    data = result["data"]
    assert data["indicator_id"] == strategy_indicator_id
    assert isinstance(data["performance"], dict)
    all_bucket = data["performance"].get("all", {})
    assert isinstance(all_bucket.get("totalTrades"), (int, float)), all_bucket
    assert isinstance(all_bucket.get("netProfit"), (int, float)), all_bucket


def test_live_strategy_results_ohne_strategie_meldet_grund(protected_chart_state) -> None:
    # Eine tatsaechlich nicht existierende indicator_id -- kein Chart-Eingriff.
    result = _run(lambda: dst.data_get_strategy_results({"indicator_id": "keineSolcheId999"}))

    assert result["ok"] is False, result
    assert result["status"] == "study_not_found", result


# -- data_get_strategy_trades: Deckel bei 20 -----------------------------


def test_live_trades_liefert_kontraktform_und_deckel(protected_chart_state, strategy_indicator_id) -> None:
    result = _run(lambda: dst.data_get_strategy_trades({"indicator_id": strategy_indicator_id}))

    assert result["ok"] is True, result
    data = result["data"]
    assert data["indicator_id"] == strategy_indicator_id
    assert isinstance(data["total_trades"], int)
    assert len(data["trades"]) <= dst.MAX_TRADES
    assert data["truncated"] == (data["total_trades"] > dst.MAX_TRADES)
    if data["trades"]:
        first = data["trades"][0]
        assert "e" in first and "cp" in first


# -- data_get_strategy_equity_curve: trade-diskrete Kurve ----------------


def test_live_equity_liefert_trade_diskrete_kurve(protected_chart_state, strategy_indicator_id) -> None:
    result = _run(lambda: dst.data_get_strategy_equity_curve({"indicator_id": strategy_indicator_id}))

    assert result["ok"] is True, result
    data = result["data"]
    assert "trade-diskret" in data["note"]
    assert isinstance(data["equity_curve"], list)
    assert data["point_count"] == len(data["equity_curve"])
    if data["equity_curve"]:
        point = data["equity_curve"][0]
        assert set(point) == {"time", "cumulative_profit", "cumulative_profit_percent"}


# -- ui_open_panel/ui_close_panel: Oeffnen UND Schliessen ------------------


@pytest.mark.parametrize("panel", ["pine-editor", "watchlist", "alerts"])
def test_live_ui_open_panel_oeffnet_und_schliesst(protected_chart_state, panel) -> None:
    opened = _run(lambda: ui_panel.ui_open_panel({"panel": panel}))
    assert opened["ok"] is True, opened
    assert opened["data"]["after_open"] is True, opened

    closed = _run(lambda: ui_panel.ui_close_panel({"panel": panel}))
    assert closed["ok"] is True, closed
    assert closed["data"]["after_open"] is False, closed


def test_live_ui_open_panel_strategy_tester_oeffnet_und_schliesst(
    protected_chart_state, strategy_indicator_id
) -> None:
    """Eigener Test statt Parametrisierungs-Fall: das
    Strategie-Tester-Panel oeffnet ohne vorhandenen Strategie-Report NICHT
    (`after_open` bleibt `false`, s. `tools/ui_panel.py:_toggle_strategy_
    tester`) -- braucht deshalb `strategy_indicator_id`, anders als die drei
    Panels oben."""
    opened = _run(lambda: ui_panel.ui_open_panel({"panel": "strategy-tester"}))
    assert opened["ok"] is True, opened
    assert opened["data"]["after_open"] is True, opened

    closed = _run(lambda: ui_panel.ui_close_panel({"panel": "strategy-tester"}))
    assert closed["ok"] is True, closed
    assert closed["data"]["after_open"] is False, closed


def test_live_ui_open_panel_trading_meldet_ehrlich_ok_false(protected_chart_state) -> None:
    # Gemessener Befund (23.07.2026, Nacharbeit): ein Weg
    # EXISTIERT (Trade-Knopf -> Broker-Auswahl), endet aber vor einer
    # "Verbinden"-Bestaetigung (Kontoaenderung) -- s. `tools/ui_panel.py`.
    # Nachgemessen 24.07.2026: der Weg besteht unveraendert,
    # ein zeitweiliger Rot-Befund war ein einmaliger Lazy-Load-Effekt beim
    # allerersten Klick der Tab-Sitzung, kein struktureller Wegfall (s.
    # `test_live_trade_knopf_oeffnet_broker_auswahl_nicht_das_handelspanel`
    # unten fuer den vollen Messweg mit robustem Poll-Wait).
    result = _run(lambda: ui_panel.ui_open_panel({"panel": "trading"}))
    assert result["ok"] is False, result
    assert result["status"] == "broker_connection_required", result


async def _click(client, x: float, y: float) -> None:
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await client.call(
        "Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1}
    )
    await client.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})


def test_live_trade_knopf_oeffnet_broker_auswahl_nicht_das_handelspanel(protected_chart_state) -> None:
    """Der vollstaendige Messweg hinter `broker_connection_required`: ein
    echter CDP-Mausklick auf `#header-toolbar-trade-
    desktop` oeffnet `[data-name="select-broker-dialog"]`, NICHT das
    Handelsfeld (`layout__area--tradingpanel` bleibt `width:0`).

    **Nachtrag 24.07.2026, zwei unabhaengige Befunde:**

    1. Ein zeitweiliger Rot-Befund ("Dialog erscheint nicht mehr",
       deckungsgleich mit dem Befund bei einem Nachbartest) war kein
       struktureller Wegfall, sondern ein einmaliger Lazy-Load-Effekt: der
       ALLERERSTE Klick auf diesen Knopf seit Tab-Start laedt offenbar einen
       JS-Chunk nach, ein fixes `sleep(1.0)` reichte dafuer nicht immer.
       Jeder folgende Klick auf einem warmen Tab oeffnete den Dialog
       reproduzierbar in unter 1s (5/5 Wiederholungen gemessen) -- gefixt
       durch Polling (`_DIALOG_POLL_TIMEOUT`) statt fixer Sleep.
    2. **KORRIGIERT 26.07.2026.** Hier stand, ein
       Pine-Compile blockiere den Broker-Dialog danach DAUERHAFT fuer den
       Rest der Tab-Sitzung. Das war eine Fehldeutung: gemessen wurde jeweils
       mit noch OFFENEM Pine-Editor, und dessen `position:fixed`-Dialog liegt
       geometrisch ueber dem Trade-Knopf (`document.elementFromPoint()` auf
       dem Knopf-Mittelpunkt liefert den Dialog-Kopf statt des Knopfs). Der
       Zustand ist auf demselben Tab umschaltbar -- Editor zu -> Dialog nach
       0,02-0,28 s, Editor auf -> keiner (12 s gepollt), fuenf Sonden im
       Wechsel. Neuer Tab und Reload halfen frueher nur, weil sie den offenen
       Dialog mitentfernen; dass reine Panel-Toggles "nicht vergifteten",
       passt dazu (die schlossen ihr Panel wieder).
       Der eigene frische Tab bleibt trotzdem -- aber aus einem anderen,
       weiterhin gueltigen Grund: er garantiert einen Ausgangszustand OHNE
       offenen Pine-Editor (und ohne sonstige Dialoge), unabhaengig davon,
       was vorher in der Suite lief. Er wird danach wieder geschlossen, der
       urspruengliche Tab bleibt fuer alle anderen Tests unberuehrt.
    3. **Nacharbeit (Gegenpruefung vom 24.07.2026):** der eigene
       Tab wird ausdruecklich mit `config.chart_url` (Testlayout) angelegt,
       NICHT ueber `tab_open_new_and_activate({})` ohne `url` -- das wuerde sonst den gerade
       AKTIVEN Tab klonen (`tools/tab_manage.py`), und der kann ein Fremdtab
       auf einem produktiven Nutzerlayout sein (gemessen moeglich).
       Nach dem Anlegen wird die tatsaechlich gelandete URL gegen
       `config.chart_url` geprueft; weicht sie ab, bricht der Test hart mit
       `pytest.fail()` ab (kein Skip -- die fremde Umgebung ist ein Befund),
       klickt nichts und raeumt seinen Tab trotzdem im `finally` auf.

    Raeumt den selbst provozierten Dialog UND den eigens angelegten Tab im
    EIGENEN `finally` auf -- ein Test, der sich zum Aufraeumen auf das
    Fixture-Sicherheitsnetz verlaesst, ist schlecht gebaut. Der generische Waechter
    (`tests/dialog_guard.py`) bleibt als Netz FUER ANDERE Tests bestehen,
    wird hier aber nicht gebraucht."""

    async def scenario() -> dict:
        tabs_before = await tab_manage.tab_list({})
        assert tabs_before.get("ok"), tabs_before
        original_target_id = next(t["id"] for t in tabs_before["data"]["tabs"] if t["active"])

        # Explizit die konfigurierte chart_url (Testlayout) anfordern --
        # NICHT tab_open_new_and_activate({}) ohne url, das klont sonst den gerade AKTIVEN Tab
        # (tools/tab_manage.py: target_url = url or pick_active_chart(...)).
        # Waere der aktive Tab zufaellig ein Fremdtab auf einem produktiven
        # Nutzerlayout (gemessen moeglich), wuerde dieser Test
        # sonst SELBST einen zweiten Tab darauf oeffnen und darin klicken --
        # genau der Fremdbezug, der bereits beseitigt wurde (Nacharbeit,
        # Gegenpruefung vom 24.07.2026).
        config = load_config()
        new_tab = await tab_manage.tab_open_new_and_activate({"url": config.chart_url})
        assert new_tab.get("ok"), new_tab
        new_target_id = new_tab["data"]["target_id"]

        try:
            landed_url = (new_tab["data"].get("url") or "").rstrip("/")
            expected_url = config.chart_url.rstrip("/")
            if landed_url != expected_url:
                # Kein Skip -- die fremde Umgebung ist ein Befund, keine
                # fehlende Voraussetzung. Kein Klick, der eigene Tab wird
                # trotzdem im `finally` unten aufgeraeumt.
                pytest.fail(
                    "Eigener Test-Tab landete nicht auf der konfigurierten "
                    f"chart_url ({config.chart_url!r}) -- gemessen: "
                    f"{new_tab['data'].get('url')!r}."
                )

            client, _config, failure = await resolve_chart_client({})
            assert failure is None, failure

            coords = await client.evaluate(
                "(function(){var w=document.getElementById('header-toolbar-trade-desktop');"
                "var b=w.querySelector('button')||w; var r=b.getBoundingClientRect();"
                "return {x:r.left+r.width/2, y:r.top+r.height/2};})();"
            )
            await _click(client, coords["x"], coords["y"])

            # Robustes Polling statt fixer Sleep (s. Docstring) -- der
            # allererste Klick der Tab-Sitzung kann
            # einen einmaligen JS-Chunk-Lazy-Load ausloesen.
            broker_dialog_present = False
            deadline = asyncio.get_running_loop().time() + _DIALOG_POLL_TIMEOUT
            while asyncio.get_running_loop().time() < deadline:
                broker_dialog_present = await client.evaluate(
                    '!!document.querySelector(\'[data-name="select-broker-dialog"]\')'
                )
                if broker_dialog_present:
                    break
                await asyncio.sleep(_DIALOG_POLL_INTERVAL)

            panel_width = await client.evaluate(
                "(function(){var p=document.querySelector('.layout__area--tradingpanel');"
                "return p?p.getBoundingClientRect().width:null;})();"
            )

            # Eigenes Aufraeumen -- kein Verlass auf den Waechter (s. Docstring).
            await press_escape(client)
            await asyncio.sleep(0.3)
            still_present = await client.evaluate(
                '!!document.querySelector(\'[data-name="select-broker-dialog"]\')'
            )
            return {
                "broker_dialog_present": broker_dialog_present,
                "panel_width": panel_width,
                "dialog_present_after_own_cleanup": still_present,
            }
        finally:
            # Eigenen Tab schliessen und zum urspruenglichen zurueckwechseln
            # (s. Docstring) -- unabhaengig davon, ob der Testkoerper eine
            # Ausnahme geworfen hat.
            tabs_now = await tab_manage.tab_list({})
            if tabs_now.get("ok"):
                new_index = next(
                    (t["tab_index"] for t in tabs_now["data"]["tabs"] if t["id"] == new_target_id), None
                )
                if new_index is not None:
                    await tab_manage.tab_close({"tab_index": new_index})
            tabs_after_close = await tab_manage.tab_list({})
            if tabs_after_close.get("ok"):
                original_index = next(
                    (t["tab_index"] for t in tabs_after_close["data"]["tabs"] if t["id"] == original_target_id),
                    None,
                )
                if original_index is not None:
                    await tab_manage.tab_set_active_for_tools({"tab_index": original_index})
            await connection.close_all()

    state = asyncio.run(scenario())

    assert state["broker_dialog_present"] is True, state
    assert state["panel_width"] == 0, state
    assert state["dialog_present_after_own_cleanup"] is False, state
