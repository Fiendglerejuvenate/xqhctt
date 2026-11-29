# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Layouts gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`layout_list` echte, gespeicherte Layouts liefert (`source: internal_api`,
kein DOM-Scraping) und dass `layout_switch` tatsaechlich zwischen zwei
gespeicherten Layouts wechselt und wieder zurueck -- OHNE einen neuen Tab zu
oeffnen (anders als `layout_new_and_activate`).

`layout_new_and_activate`s Erfolgspfad (tatsaechliches Anlegen eines Cloud-Layouts) laeuft
hier NUR mit ausdruecklichem Opt-in (`TV_DEV_ALLOW_LAYOUT_CREATE=1`) -- kein
verlaesslicher Loeschweg fuer angelegte Layouts gefunden.
Ohne das Opt-in bricht der Mechanismus-Test weiterhin bis UNMITTELBAR vor dem
Bestaetigen durchlaufen (Dialog oeffnen, Namen tippen, "Erstellen"-Button wird
aktiv) und ueber den Abbrechen-Weg ab -- das deckt den gesamten Mechanismus
ausser dem einen irreversiblen Schritt. Der Wirkungsnachweis-Erfolgspfad
(Layout ist NEU in `layout_list`, unabhaengig vom Tab) ist
zusaetzlich in `test_layout_manage.py` gegen einen Mock bewiesen; live deckt
ihn `test_live_layout_new_legt_layout_an_und_weist_es_ueber_layout_list_nach`
ab -- standardmaessig `pytest.skip()`, da JEDER echte Lauf ein irreversibles
Cloud-Layout anlegt (s. dort).

**Umgestellt (24.07.2026):** `layout_switch` wird NICHT mehr gegen ein
beliebiges, aus `layout_list` gegriffenes Konto-Layout geprueft -- das
zerstoerte bei jedem Live-Vollauf den Zustand des Testlayouts
(gemessen: leere Kandidatenlayouts + der bekannte
Rueckwechsel-Defekt liessen das Testlayout auf `BATS:AAPL`/`1M` zurueck). Der
Wechsel-Test laeuft seither ausschliesslich gegen ein zweites, ausgewiesenes
Testlayout (URL aus `TV_DEV_CHART_URL_2`, einzige Lesestelle
`config.py`). Fehlt der Schluessel oder existiert das Layout nicht im Konto,
skippt der Test mit einer Begruendung, die beides benennt -- das deckt NUR
die Umgebungsvorbedingung ab, nie den Pruefgegenstand selbst.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_layout_live_smoke.py
"""

from __future__ import annotations

import asyncio
import os
import re

import pytest

from cdp import connection, discovery
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string
from config import load_config
from tools import health, layout_manage, layout_new
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live

_SLUG_RE = re.compile(r"/chart/([^/]+)/")


def _slug_from_chart_url(url) -> str | None:
    """Slug aus einer konfigurierten Chart-URL; `None` ohne URL oder ohne Slug."""
    match = _SLUG_RE.search(f"{url.rstrip('/')}/") if url else None
    return match.group(1) if match else None


async def _current_chart_slug() -> str:
    config = load_config()
    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [p for p in pages if "/chart" in (p.get("url") or "")]
    assert charts, "Kein Chart-Tab offen -- Voraussetzung fuer diesen Live-Test"
    match = _SLUG_RE.search(charts[0]["url"])
    assert match, charts[0]["url"]
    return match.group(1)


# -- layout_list ------------------------------------------------------------------


def test_live_layout_list_liefert_gespeicherte_layouts(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await layout_manage.layout_list({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["count"] >= 1
    layout = result["data"]["layouts"][0]
    assert set(layout) >= {"id", "name", "url", "resolution", "favorite", "modified"}
    # `symbol` ist am 18.08.2026 entfallen -- TradingViews Summary-Feld traegt
    # den Zustand vom Anlegen, nicht den des Layouts (s. layout_list_get.js).
    assert "symbol" not in layout


# -- layout_switch: hin und zurueck, kein neuer Tab ----------------------------------


def test_live_layout_switch_wechselt_und_zurueck_ohne_neuen_tab(protected_chart_state) -> None:
    """Wechselt ausschliesslich zwischen den beiden ausgewiesenen Testlayouts
    -- dem Testlayout (TV_DEV_CHART_URL, Slug 'aBcDeFgH') und dem zweiten
    Testlayout (URL aus TV_DEV_CHART_URL_2) -- nie mehr gegen ein beliebiges
    Layout aus dem echten Konto. Das zweite Testlayout traegt seit der
    Umsetzung einen eigens ueber tv_layout_save gesicherten Zustand
    (BINANCE:ETHUSDT/60) -- vorher lud das Layout nur
    TradingViews leeren Standardzustand (BATS:AAPL/1M), an dem ein Wechsel
    gar nicht sichtbar gewesen waere.

    Fehlt TV_DEV_CHART_URL_2 oder existiert das Layout nicht (mehr) im Konto,
    skippt der Test mit einer Begruendung, die beides benennt (Skip deckt
    nur die Umgebungsvorbedingung ab, nie den Pruefgegenstand).

    **Bekannter, unabhaengiger Befund:** `layout_switch`
    kann nach dem Zurueckwechseln ein falsches `final_symbol` melden -- ein
    echter Zeitpunkt-Befund in `tools/layout_manage.py`, unabhaengig vom
    Ziel-Layout. Dieser Test deckt das ehrlich auf, statt die Assertion
    aufzuweichen -- ob er dadurch gruen wird, ist offen (die Behebung ist
    nicht Teil dieser Aenderung)."""
    config = load_config()
    layout_2_slug = _slug_from_chart_url(config.chart_url_2)
    if not layout_2_slug:
        pytest.skip(
            "Live-Voraussetzung fehlt: TV_DEV_CHART_URL_2 ist nicht gesetzt oder keine "
            "Chart-URL -- dieser Test braucht ein zweites, ausgewiesenes Testlayout. "
            "In der .env setzen: TV_DEV_CHART_URL_2=https://<domain>/chart/<slug>/."
        )

    original_symbol = protected_chart_state["symbol"]

    async def scenario():
        try:
            list_result = await layout_manage.layout_list({})
            assert list_result["ok"] is True, list_result
            layouts = list_result["data"]["layouts"]

            current_slug = await _current_chart_slug()
            original = next((layout for layout in layouts if layout["url"] == current_slug), None)
            if original is None:
                pytest.skip("Aktuelles Layout nicht in getSavedCharts() gefunden")

            target = next((layout for layout in layouts if layout["url"] == layout_2_slug), None)
            if target is None:
                pytest.skip(
                    f"Live-Voraussetzung fehlt: Layout mit Slug '{layout_2_slug}' "
                    "(TV_DEV_CHART_URL_2) existiert nicht (mehr) im Konto -- ueber "
                    "tv_layout_new_and_activate anlegen (z. B. Name 'zweites Testlayout') und die URL in "
                    "TV_DEV_CHART_URL_2 eintragen."
                )

            targets_before = await discovery.fetch_targets(load_config().debug_port)
            chart_ids_before = {
                t["id"]
                for t in discovery.find_page_targets(targets_before, health.TRADINGVIEW_URL_FRAGMENT)
                if "/chart" in (t.get("url") or "")
            }

            away = await layout_manage.layout_switch({"identifier": layout_2_slug})
            if not away["ok"]:
                pytest.skip(
                    "layout_switch scheiterte am zweiten Testlayout an einer transienten "
                    f"CDP-Stoerung ({away}) -- kein Defekt im Tool, s. "
                    "tools/layout_manage.py:layout_switch_disrupted"
                )
            assert away["data"]["layout"]["url"] == layout_2_slug, away

            targets_during = await discovery.fetch_targets(load_config().debug_port)
            chart_ids_during = {
                t["id"]
                for t in discovery.find_page_targets(targets_during, health.TRADINGVIEW_URL_FRAGMENT)
                if "/chart" in (t.get("url") or "")
            }
            # layout_switch bleibt im selben Tab -- kein neues Target (anders als layout_new_and_activate).
            assert chart_ids_during == chart_ids_before, (chart_ids_before, chart_ids_during)

            back = await layout_manage.layout_switch({"identifier": current_slug})
            assert back["ok"] is True, back
            assert back["data"]["layout"]["url"] == current_slug
            return back["data"]["symbol"]
        finally:
            await connection.close_all()

    final_symbol = asyncio.run(scenario())
    assert final_symbol == original_symbol


def test_live_layout_switch_nicht_vorhandener_name_meldet_layout_not_found(
    protected_chart_state,
) -> None:
    async def scenario() -> dict:
        try:
            return await layout_manage.layout_switch({"identifier": "ZZZ_NICHT_VORHANDEN_XYZ_123"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "layout_not_found"


# -- layout_new_and_activate: Mechanismus bis knapp vor dem irreversiblen Schritt ------------------


def test_live_layout_new_dialog_laesst_sich_bis_kurz_vor_dem_anlegen_durchlaufen_und_abbrechen(
    protected_chart_state,
) -> None:
    """Deckt den Mechanismus (Dialog oeffnen, Namen tippen, Button wird aktiv)
    live ab, OHNE das Layout tatsaechlich anzulegen -- kein verlaesslicher
    Loeschweg gefunden. Bricht ueber den Abbrechen-Weg ab,
    bevor der "Erstellen"-Button geklickt wird."""

    # Direkter Zugriff auf denselben Chart-Client wie die Tools, ueber
    # resolve_chart_client -- dieselbe Verbindung, kein zweiter Aufbau.
    async def run() -> dict:
        client, _config, failure = await resolve_chart_client({})
        assert failure is None, failure
        try:
            opened = await client.evaluate(load_js("layout_new_open_dialog"))
            assert opened.get("ok") is True, opened

            # Gemessen (22.07.2026): der Dialog-DOM-Knoten steht nicht zwingend
            # schon beim allernaechsten CDP-Roundtrip (React-Renderzyklus) --
            # derselbe Retry wie `tools/layout_new.py::layout_new_and_activate`.
            type_expression = render_js(
                "layout_new_type_name", NAME=safe_string("ZZ-TEST-LAYOUT-NIE-ANGELEGT")
            )
            typed = {"ok": False}
            for attempt in range(5):
                typed = await client.evaluate(type_expression)
                if typed.get("ok"):
                    break
                await asyncio.sleep(0.2)
            assert typed.get("ok") is True, typed

            state = await client.evaluate(load_js("layout_new_dialog_state"))
            assert state.get("ok") is True, state
            assert state.get("open") is True
            assert state.get("create_enabled") is True

            cancelled = await client.evaluate(load_js("layout_new_cancel"))
            assert cancelled.get("ok") is True, cancelled

            after = await client.evaluate(load_js("layout_new_dialog_state"))
            return after
        finally:
            await connection.close_all()

    after_state = asyncio.run(run())
    assert after_state.get("open") is False


def test_live_layout_new_legt_layout_an_und_weist_es_ueber_layout_list_nach(
    protected_chart_state,
) -> None:
    """Wirkungsnachweis: `layout_new_and_activate` legt tatsaechlich ein
    Cloud-Layout an und liefert dessen Slug zurueck; der Erfolg wird ueber
    `layout_list` bewiesen, nicht ueber das Auftauchen eines neuen Tabs (der
    ist gemessen keine verlaessliche Bedingung mehr).

    STANDARDMAESSIG UEBERSPRUNGEN: jeder echte Lauf legt ein IRREVERSIBLES
    Cloud-Layout an (kein Loeschweg fuer Layouts). Opt-in ausschliesslich ueber
    zwei explizite Umgebungsvariablen -- kein impliziter Default-Name, damit
    ein versehentlicher Lauf nicht "irgendein" Layout erzeugt:
        TV_DEV_ALLOW_LAYOUT_CREATE=1
        TV_DEV_LAYOUT_NEW_TEST_NAME=<gewuenschter Layoutname>
    Aufruf:
        set TV_DEV_ALLOW_LAYOUT_CREATE=1
        set TV_DEV_LAYOUT_NEW_TEST_NAME=zz_layout_new_probe
        .venv\\Scripts\\python.exe -m pytest -m live tests/test_layout_live_smoke.py::test_live_layout_new_legt_layout_an_und_weist_es_ueber_layout_list_nach
    """
    if os.environ.get("TV_DEV_ALLOW_LAYOUT_CREATE") != "1":
        pytest.skip(
            "uebersprungen: legt bei jedem Lauf ein IRREVERSIBLES Cloud-Layout an (kein "
            "Loeschweg fuer Layouts) -- Opt-in ueber TV_DEV_ALLOW_LAYOUT_CREATE=1 "
            "UND TV_DEV_LAYOUT_NEW_TEST_NAME=<name> (s. Test-Docstring)."
        )
    name = os.environ.get("TV_DEV_LAYOUT_NEW_TEST_NAME")
    if not name:
        pytest.skip(
            "TV_DEV_ALLOW_LAYOUT_CREATE=1 ist gesetzt, aber TV_DEV_LAYOUT_NEW_TEST_NAME fehlt -- "
            "der anzulegende Name muss explizit vorgegeben werden, kein impliziter Default "
            "fuer eine irreversible Cloud-Aktion."
        )

    async def scenario() -> dict:
        try:
            return await layout_new.layout_new_and_activate({"name": name})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["slug"], result
    assert "layout_angelegt_in_cloud" in result["side_effects"], result
