# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Tabs gegen einen echten Windows-Browser --
die Mine dieser gesamten Tool-Gruppe.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`tab_open_new_and_activate` + `tab_set_active_for_tools` das aktive CDP-Ziel wirklich wechseln, und dass ein
Tool (`chart_set_symbol`) danach im NEUEN Tab arbeitet, waehrend der
ALTE Tab -- unabhaengig ueber eine eigene, direkt verbundene Websocket-Sitzung
gelesen -- unveraendert bleibt (Memory-Notiz "Nachweis misst, was der Nutzer
sieht": nicht die Behauptung des schreibenden Tools, sondern ein unabhaengiger
zweiter Client).

Jeder Test benutzt `protected_chart_state` (um Tab-/Raster-Zustand
erweitert) -- ein waehrend des Tests geoeffneter zusaetzlicher Tab
wird von der Fixture geschlossen, das aktive CDP-Ziel auf den urspruenglichen
Tab zurueckgesetzt, selbst wenn ein Test mit einer Ausnahme abbricht. Der
Zielwechsel-Test raeumt zusaetzlich SELBST auf (eigenes try/finally) -- das
ist hier besonders wichtig, weil ein liegen gelassener Tab den produktiven
Endzustand des Projekts verletzen wuerde (gefordert: genau eine Seite).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_tab_live_smoke.py
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit, urlunsplit

import pytest

from cdp import connection, discovery
from cdp.client import PAGE_PING
from config import load_config
from tools import chart_control, chart_state, tab_manage, tab_state

pytestmark = pytest.mark.live


async def _read_state_directly(ws_url: str) -> dict:
    """Liest den Chart-Zustand ueber eine EIGENE, direkt verbundene Websocket-
    Sitzung -- unabhaengig von `tab_state`/`resolve_chart_client`, damit der
    Nachweis "der alte Tab blieb unveraendert" nicht an derselben Ziel-Wahl
    haengt, die er ueberhaupt erst belegen soll."""
    client = await connection.get_client(ws_url, ping=PAGE_PING)
    from cdp.js_loader import load_js

    return await client.evaluate(load_js("chart_get_state"))


# -- tab_list -----------------------------------------------------------------------


def test_live_tab_list_zeigt_die_offenen_chart_tabs(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await tab_manage.tab_list({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["count"] >= 1
    assert any(tab["active"] for tab in result["data"]["tabs"])


# -- Die Mine: tab_open_new_and_activate + tab_set_active_for_tools wechselt das CDP-Ziel ----------------------------


def test_live_tab_new_und_switch_wechselt_cdp_ziel_ohne_den_alten_tab_zu_beruehren(
    protected_chart_state,
) -> None:
    """Nach tab_open_new_and_activate+tab_set_active_for_tools arbeitet ein Tool
    (chart_set_symbol) im NEUEN Tab -- der ALTE Tab bleibt, per
    unabhaengigem zweiten Client gelesen, beim urspruenglichen Symbol."""
    original_symbol = protected_chart_state["symbol"]
    new_tab_symbol = "COINBASE:ETHUSD" if original_symbol != "COINBASE:ETHUSD" else "BINANCE:BTCUSDT"

    async def scenario() -> dict:
        results: dict = {}
        try:
            before = await tab_manage.tab_list({})
            assert before["ok"] is True, before
            original_tabs = before["data"]["tabs"]
            assert len(original_tabs) >= 1
            original_ws = None
            targets = await discovery.fetch_targets(load_config().debug_port)
            original_target = next(t for t in targets if t.get("id") == original_tabs[0]["id"])
            original_ws = original_target["webSocketDebuggerUrl"]
            results["before_count"] = len(original_tabs)

            new_result = await tab_manage.tab_open_new_and_activate({})
            assert new_result["ok"] is True, new_result
            results["new_target_id"] = new_result["data"]["target_id"]
            assert tab_state.get_active_target_id() == results["new_target_id"]

            after_new = await tab_manage.tab_list({})
            assert after_new["ok"] is True, after_new
            results["count_after_new"] = after_new["data"]["count"]
            active_tabs = [t for t in after_new["data"]["tabs"] if t["active"]]
            assert len(active_tabs) == 1
            assert active_tabs[0]["id"] == results["new_target_id"]

            switch_index = next(
                i for i, t in enumerate(after_new["data"]["tabs"]) if t["id"] == results["new_target_id"]
            )
            switch_result = await tab_manage.tab_set_active_for_tools({"tab_index": switch_index})
            assert switch_result["ok"] is True, switch_result
            assert switch_result["data"]["responsive"] is True

            # chart_set_symbol: arbeitet es wirklich im NEUEN Tab?
            set_result = await chart_control.chart_set_symbol({"symbol": new_tab_symbol})
            assert set_result["ok"] is True, set_result
            results["new_tab_symbol_after_set"] = set_result["data"]["symbol"]

            fresh_new_tab = await chart_state.chart_get_state({})
            assert fresh_new_tab["ok"] is True, fresh_new_tab
            results["new_tab_symbol_readback"] = fresh_new_tab["data"]["symbol"]

            # Unabhaengiger zweiter Client auf den ALTEN Tab -- unveraendert?
            old_state = await _read_state_directly(original_ws)
            assert old_state.get("ok") is True, old_state
            results["old_tab_symbol_after"] = old_state.get("symbol")

            return results
        finally:
            # Aufraeumen: den neuen Tab schliessen und das aktive Ziel zurueck-
            # setzen -- AUCH wenn eine der obigen Assertions fehlgeschlagen ist.
            try:
                await tab_manage.tab_close({})
            except Exception:  # noqa: BLE001 -- best-effort, Fixture ist das Sicherheitsnetz
                pass
            tab_state.clear_active_target_id()
            await connection.close_all()

    results = asyncio.run(scenario())

    assert results["count_after_new"] == results["before_count"] + 1
    assert results["new_tab_symbol_after_set"] == new_tab_symbol
    assert results["new_tab_symbol_readback"] == new_tab_symbol
    # Der Beweis: der ALTE Tab zeigt weiterhin das URSPRUENGLICHE Symbol.
    assert results["old_tab_symbol_after"] == original_symbol, (
        "Der alte Tab wurde durch chart_set_symbol im neuen Tab beeinflusst -- "
        "die Ziel-Isolation zwischen CDP-Targets ist nicht gegeben",
        results,
    )


# -- Nicht-Chart-Tabs sichtbar UND schliessbar ---------------------------------------


def _start_page_url(chart_url: str) -> str:
    """Die TradingView-Startseite derselben Domain wie das Testlayout -- nie
    eine slug-lose Chart-URL (die loest beim eingeloggten Nutzer auf dessen
    produktives Layout auf). Dass die Startseite selbst NICHT
    weiterleitet, ist gemessen (25.07.2026)."""
    parts = urlsplit(chart_url)
    return urlunsplit((parts.scheme, parts.netloc, "/", "", ""))


async def _open_raw_target(config, url: str) -> str:
    """Legt einen Tab an der Tool-Gruppe VORBEI an (`Target.createTarget` direkt).

    Bewusst nicht ueber `tab_open_new_and_activate`: das Tool wechselt das aktive CDP-Ziel mit,
    und ein Nicht-Chart-Tab als aktives Ziel waere ein Zustand, den dieser Test
    nicht herstellen will -- er prueft nur Sichtbarkeit und Schliessbarkeit.
    """
    version = await discovery.fetch_version(config.debug_port)
    browser_client = await connection.get_client(version["webSocketDebuggerUrl"])
    created = await browser_client.call("Target.createTarget", {"url": url})
    target_id = created["targetId"]
    for _ in range(25):
        targets = await discovery.fetch_targets(config.debug_port)
        if any(t.get("id") == target_id for t in targets):
            return target_id
        await asyncio.sleep(0.2)
    raise AssertionError(f"selbst angelegter Tab {target_id} taucht nicht in /json/list auf")


async def _close_raw_target(config, target_id: str) -> None:
    """Aufraeum-Notnagel -- der Zustandswaechter (`chart_state_guard`) raeumt nur
    zusaetzliche CHART-Tabs weg, ein Nicht-Chart-Tab bliebe sonst liegen."""
    try:
        targets = await discovery.fetch_targets(config.debug_port)
        if not any(t.get("id") == target_id for t in targets):
            return
        version = await discovery.fetch_version(config.debug_port)
        browser_client = await connection.get_client(version["webSocketDebuggerUrl"])
        await browser_client.call("Target.closeTarget", {"targetId": target_id})
    except Exception:  # noqa: BLE001 -- best-effort, der Test hat sein Ergebnis schon
        pass


def test_live_tab_list_zeigt_nicht_chart_tab_und_tab_close_erreicht_ihn(protected_chart_state) -> None:
    """Ein offener Nicht-Chart-Tab erscheint in der
    Ausgabe (vorher fiel er spurlos heraus, `count` sah sauber aus) und laesst
    sich ueber die nach aussen gefuehrte Oberflaeche auch schliessen (vorher
    musste er ueber den rohen CDP-Endpunkt geschlossen werden)."""
    config = load_config()

    async def scenario() -> dict:
        results: dict = {}
        target_id = None
        try:
            before = await tab_manage.tab_list({})
            assert before["ok"] is True, before
            results["chart_count_before"] = before["data"]["count"]
            results["other_count_before"] = before["data"]["other_count"]

            target_id = await _open_raw_target(config, _start_page_url(config.chart_url))
            results["target_id"] = target_id

            during = await tab_manage.tab_list({})
            assert during["ok"] is True, during
            results["chart_count_during"] = during["data"]["count"]
            results["other_ids_during"] = [tab["id"] for tab in during["data"]["other_tabs"]]
            results["warnings_during"] = during["warnings"]

            closed = await tab_manage.tab_close({"target_id": target_id})
            results["close_result"] = closed

            after = await tab_manage.tab_list({})
            assert after["ok"] is True, after
            results["chart_count_after"] = after["data"]["count"]
            results["other_ids_after"] = [tab["id"] for tab in after["data"]["other_tabs"]]
            return results
        finally:
            if target_id is not None:
                await _close_raw_target(config, target_id)
            await connection.close_all()

    results = asyncio.run(scenario())

    assert results["target_id"] in results["other_ids_during"], (
        "der selbst angelegte Nicht-Chart-Tab taucht in tab_list nicht auf -- "
        "die Ausgabe bildet den Browserzustand nicht ab",
        results,
    )
    assert results["warnings_during"], "die Zweiteilung muss in der Ausgabe sichtbar sein"
    # Der Chart-Bestand bleibt von alldem unberuehrt -- beide Mengen sind getrennt.
    assert results["chart_count_during"] == results["chart_count_before"]
    assert results["close_result"]["ok"] is True, results["close_result"]
    assert results["close_result"]["data"]["closed_target_id"] == results["target_id"]
    assert results["target_id"] not in results["other_ids_after"], (
        "tab_close hat den Nicht-Chart-Tab nicht geschlossen",
        results,
    )
    assert results["chart_count_after"] == results["chart_count_before"]


# -- Fehlerpfade ----------------------------------------------------------------------


def test_live_tab_switch_index_ausserhalb_der_liste(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await tab_manage.tab_set_active_for_tools({"tab_index": 9999})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "tab_index_out_of_range"
    assert tab_state.get_active_target_id() is None


def test_live_tab_close_auf_letztem_tab_wird_verweigert(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            before = await tab_manage.tab_list({})
            assert before["ok"] is True, before
            if before["data"]["count"] != 1:
                pytest.skip("Test setzt genau einen offenen Chart-Tab voraus")
            return await tab_manage.tab_close({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "last_tab_protected"
    assert result["warnings"]
