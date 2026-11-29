# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Zustandsschutz: sichert und restauriert den gemeinsamen Chart-Zustand.

Es gibt einen Chart-Zustand, nicht zwei -- ab Stufe B veraendern Live-Tests
ihn absichtlich (Symbol, Timeframe, Chart-Typ, Study-Sichtbarkeit, sichtbarer
Bereich). Ohne diese Fixture waere das Verlassen eines veraenderten Zustands die
Regel statt die Ausnahme ("ein Live-Test, der den Zustand des
Nutzers veraendert zurueasst, ist kein bestandener Test").

Die JS-Bausteine liegen unter `tests/js/` (nicht `cdp/js/`): Sie sind auf die
Feldliste dieser Fixture zugeschnitten (Symbol/Aufloesung/Chart-Typ/Bereich/
Study-Sichtbarkeit), nicht auf ein kuenftiges Chart-Tool -- Stufe B bringt fuer
`chart_get_state`/`chart_set_symbol`/... eigene, tool-spezifische Bausteine mit
(z. B. mit eingebautem Warten). `load_js`/`render_js` aus `cdp.js_loader` werden
unveraendert wiederverwendet (der `js_dir`-Parameter ist genau fuer einen
zweiten Ablageort vorgesehen, s. dortiger Docstring) -- kein eigener Loader.

Genutzt wird `tv_system_ensure_chart_session_ready`, um den benutzbaren Browserzustand
selbst herzustellen, statt einen bereits laufenden Browser vorauszusetzen
(ausdruecklich so vorgesehen). In einer bereits warmen Sitzung
(Normalfall bei einem Live-Testlauf) ist das ein No-op ohne Nebenwirkungen.

**Tab- und Pane-Zustand:** die Tool-Gruppe Layouts/Panes/Tabs kann waehrend
eines Tests neue Tabs oeffnen (`tab_open_new_and_activate`, `layout_new_and_activate`) und das Pane-Raster
aendern (`multichart_set_grid`) -- ohne Schutz waere ein zusaetzlicher Tab oder
ein verzerrtes Raster nach einem solchen Test die Regel, nicht die Ausnahme
(dieselbe Begruendung wie beim Chart-Zustand oben). Mechanik und Begruendung:
`tests/tab_state_guard.py` (Tabs, reines Python -- CDP-Targets sind kein
Konzept, das aus einer Seiten-JS heraus lesbar waere) und
`tests/pane_state_guard.py` (Pane-Raster, liest denselben produktiven
Baustein wie `tools/pane_manage.py`, kein Test-eigener Nachbau; nur aus
einer 1-Pane-Baseline exakt restaurierbar) -- beide aus demselben
350-Zeilen-Grund ausgelagert wie `dialog_guard.py`/`draw_state_guard.py`.

**Pine-Editor-Zustand:** die Pine-Tool-Gruppe oeffnet den Editor, ersetzt
seinen Inhalt (`pine_set_editor_source`/`pine_create_editor_template`/`pine_open_script_in_editor`)
und kompiliert
(`pine_compile_and_add_to_chart`, legt eine Studie an -- deren Aufraeumen uebernimmt bereits
`chart_state_restore.js`s generischer "neue Studie entfernen"-Schritt, hier
nicht verdoppelt). War der Editor vor dem Test zu, wird er danach wieder
geschlossen; war er offen, wird sein Inhalt auf den gesicherten Quelltext
zurueckgesetzt. Mechanik (nutzt `tools/pine_common.py`, dieselben Bausteine
wie die Tools selbst, kein Test-eigener Nachbau): `tests/pine_editor_guard.py`.

**Wächter gegen TradingViews "Ungespeicherte Änderungen"-Dialog (Nacharbeit
23.07.2026):** ein stehengebliebener Dialog blockiert die Oberfläche fuer
den Nutzer UND traegt einen Knopf ("Speichern"), der ein gebundenes
Cloud-Skript ueberschreiben kann (s. `tools/pine_compile.py`-Docstring) --
das ist kein Ausgangszustand. Die Restore-Stufe prueft deshalb IMMER (nicht
nur, wenn der Pine-Editor-Teil greift) auf `[data-name="confirm-dialog"]`:
steht einer offen, wird er ueber "Abbrechen" geschlossen UND die Fixture
wirft danach eine `AssertionError` -- ein Testlauf, der einen Dialog
hinterlaesst, gilt als nicht sauber gelaufen, nicht als still bestanden.

**Panel-Zustand:** die Strategy-Tester-Tool-Gruppe oeffnet die rechte
Widgetbar (Watchlist/Alarme) und das Strategie-Tester-Footer-Panel
(`tools/ui_panel.py`) -- ohne Schutz waere ein offen gelassenes Panel nach
einem solchen Testlauf die Regel, nicht die Ausnahme (dieselbe Begruendung
wie bei Tab-/Pane-/Pine-Editor-Zustand oben). Mechanik (liest und stellt
ueber dieselben Bausteine wie das Produkt-Tool zurueck, kein Test-eigener
Nachbau) und Begruendung: `tests/panel_guard.py`. Study-Sichtbarkeit (z. B.
eine waehrend des Tests automatisch eingeblendete Strategie) deckt der
bereits bestehende `chart_state_restore.js`-Schritt ab (s. `applied.studies`
oben), hier nicht verdoppelt.

**Rot-Nachweis (23.07.2026, 3. Nacharbeitsrunde):** `_restore_scenario()`
direkt gegen einen ECHT provozierten, offen stehenden Dialog aufgerufen --
`unsaved_dialog_left_open: true`, Dialog danach nachweislich geschlossen.
Zusaetzlich ein Testlauf, der den Dialog absichtlich offen liess, endete mit
`AssertionError` aus GENAU dieser Fixture (nicht simuliert). Gemessener
Bindungs-Zusatzbefund dabei: `editor.setValue()`
(also `pine_create_editor_template`/`pine_set_editor_source`) bindet die Session NIE an
ein Cloud-Skript, aber ein ECHTER CDP-Mausklick auf eine Zeile im "Skript
oeffnen"-Dialog bindet sie sehr wohl -- ein synthetisches `.click()` auf
dieselbe Zeile NICHT.

**Generischer Dialog-Waechter erweitert (23.07.2026):** der obige Waechter
deckte nur `confirm-dialog` ab -- TradingViews juengere Dialog-Familie
(`select-broker-dialog`, `open-user-script-dialog`, ...) blieb ungeprueft.
Mechanik, Rot-Nachweis, "Waechter statt Anklaeger": `tests/dialog_guard.py`.

**Um Zeichnungs-Zustand erweitert (26.07.2026):** die Tool-Gruppe Zeichnen
(`tv_draw_create_drawing`/`tv_draw_remove_drawings`/`tv_draw_remove_all_drawings`, `tools/draw_write.py`/
`tools/draw_remove.py`) kann waehrend eines Tests Zeichnungen auf dem Chart
anlegen -- ohne Erweiterung waere eine liegen gebliebene Zeichnung nach einem
abgebrochenen Test die Regel, nicht die Ausnahme (dieselbe Begruendung wie bei
Tab-/Pane-/Pine-Editor-/Panel-Zustand oben). Mechanik, Rot-Nachweis und die
Entscheidung "Waechter statt Anklaeger" fuer diesen Fall: `tests/
draw_state_guard.py` (Vorbild `dialog_guard.py`, ebenfalls ausgelagert wegen
der 350-Zeilen-Regel). Liest/entfernt ueber dieselben produktiven Bausteine
wie `tools/draw_read.py`/`tools/draw_write.py` (`cdp/js/chart_draw_list.js`/
`chart_draw_remove_one.js`) -- kein Test-eigener Nachbau (Vorbild
`pane_count_probe.js` oben). Nur entfernen, nie anlegen: eine vom Test
geloeschte Zeichnung kann dieser Waechter nicht zurueckholen, s. dortiger
Docstring.

**Sichtbarer Bereich jetzt exakt statt naeherungsweise (gemessen
23.07.2026):** der bisherige Bar-Index-Nachbau in `chart_state_restore.js`
(Zeitstempel je geladenem Bar durchsuchen, `zoomToBarsRange(fromIdx, toIdx)`)
konnte den Leerraum rechts vom letzten geladenen Balken grundsaetzlich nicht
treffen (gemessene Drift eines vollen Live-Laufs: `from` um ~3
Tage, `to` unveraendert). Gemessen am laufenden Browser: `chart.timeScale`
existiert nicht, aber `chart._chartWidget.model().timeScale()` traegt
`barSpacing()`/`setBarSpacing()`/`rightOffset()`/`setRightOffset()` -- diese
beiden Groessen legen den sichtbaren Ausschnitt vollstaendig fest (Zoomstufe +
Scroll-Position relativ zum letzten Balken), unabhaengig von Bar-Zeitstempeln.
Eine echte Live-Rundreise (Zoom ueber den Produktweg `chart_zoom_to_range.js`
auf ein weit entferntes Fenster, danach Restore ueber `bar_spacing`/
`right_offset` aus dem Snapshot) traf `from` UND `to` exakt. `chart_state_
snapshot.js`/`chart_state_restore.js` sichern und restaurieren seither diese
beiden Werte statt des Bar-Index-Nachbaus; `visible_range` bleibt im Snapshot
nur noch als Diagnosefeld.
"""

from __future__ import annotations

import asyncio
import json
import warnings
from pathlib import Path
from typing import Iterator

import pytest

from cdp import connection, discovery
from cdp.client import PAGE_PING
from cdp.js_loader import load_js, render_js
from config import load_config
from dialog_guard import close_stray_dialogs
from draw_state_guard import remove_new_shapes, snapshot_shape_ids
from pane_state_guard import restore_pane_layout, snapshot_pane_count
from panel_guard import restore_strategy_tester, restore_widgetbar, snapshot_panel_state
from pine_binding_guard import safe_resolve_pine_anonymous_binding, warn_if_unresolved
from pine_editor_guard import restore_pine_editor_state, snapshot_pine_editor_state
from tab_state_guard import close_extra_tabs
from tools import ensure_ready, health, pine_common

JS_DIR = Path(__file__).resolve().parent / "js"


async def _snapshot_scenario() -> dict:
    """Ein vollstaendiger Zyklus: Client holen, Zustand lesen, Verbindungen schliessen.

    Selbststaendig statt clientuebergreifend gehalten, weil ein Websocket-Client
    an die `asyncio`-Schleife gebunden ist, in der er entstand -- jeder
    `asyncio.run()`-Aufruf dieser Fixture ist deshalb in sich abgeschlossen,
    genau wie in den bestehenden Live-Smoke-Tests (`test_wait_live_smoke.py`).

    Traegt zusaetzlich `_original_target_id`/`_tab_ids_before`/`_pane_count_before`
    fuer den erweiterten Restore -- Fuehrungsstriche markieren sie
    als Fixture-interne Buchhaltung, nicht als Teil des eigentlichen
    Chart-Zustands (den liefert `chart_state_snapshot.js` unveraendert).
    """
    config = load_config()
    setup = await ensure_ready.system_ensure_chart_session_ready(config=config)
    if not setup["ok"]:
        pytest.skip(f"Live-Voraussetzung nicht erfuellt (tv_system_ensure_chart_session_ready): {setup}")

    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    if not charts:
        pytest.skip("Kein Chart-Tab offen -- Voraussetzung fuer Live-Tests")

    original_target_id = charts[0]["id"]
    tab_ids_before = [chart["id"] for chart in charts]

    client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    try:
        expression = load_js("chart_state_snapshot", js_dir=JS_DIR)
        state = await client.evaluate(expression)
        state["_original_target_id"] = original_target_id
        state["_tab_ids_before"] = tab_ids_before
        state["_pane_count_before"] = await snapshot_pane_count(client)

        pine_state = await snapshot_pine_editor_state(client)
        state["_pine_editor_open_before"] = pine_state["open_before"]
        state["_pine_editor_source_before"] = pine_state["source_before"]

        panel_state = await snapshot_panel_state(client)
        state["_widgetbar_open_before"] = panel_state["widgetbar_open"]
        state["_widgetbar_active_page_before"] = panel_state["widgetbar_active_page"]
        state["_strategy_tester_visible_before"] = panel_state["strategy_tester_visible"]

        # Als sortierte Liste, nicht als Set: `state` wird in `_restore_scenario`
        # unveraendert per `json.dumps()` in `chart_state_restore.js` eingebettet,
        # und ein `set` ist nicht JSON-serialisierbar.
        shape_ids_before = await snapshot_shape_ids(client)
        state["_shape_ids_before"] = sorted(shape_ids_before) if shape_ids_before is not None else None

        return state
    finally:
        await connection.close_all()


async def _restore_scenario(state: dict) -> dict:
    """Stellt Chart-, Tab- und Pane-Zustand wieder her (um Tab-/
    Raster-Zustand erweitert).

    Reihenfolge bewusst: zuerst waehrend des Tests neu entstandene Tabs
    schliessen und das aktive CDP-Ziel auf den urspruenglichen Tab
    zuruecksetzen (sonst wuerde der anschliessende Chart-Zustands-Restore
    versehentlich im falschen Tab laufen), DANN das Pane-Raster, ZULETZT
    Symbol/Aufloesung/Typ/Studies/Bereich wie im Bestand.
    """
    config = load_config()
    result: dict = {"tabs_closed": [], "pane_restored": None, "chart_restore": None, "pine_editor": None}

    tab_ids_before = set(state.get("_tab_ids_before") or [])
    result["tabs_closed"] = await close_extra_tabs(config, tab_ids_before)

    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    original_target_id = state.get("_original_target_id")
    original = next((chart for chart in charts if chart.get("id") == original_target_id), None)
    target_chart = original or (charts[0] if charts else None)
    if target_chart is None:
        return result  # kein Chart-Tab mehr uebrig -- sollte nie eintreten (last_tab_protected)

    client = await connection.get_client(target_chart["webSocketDebuggerUrl"], ping=PAGE_PING)
    try:
        result["pane_restored"] = await restore_pane_layout(client, state.get("_pane_count_before"))

        expression = render_js(
            "chart_state_restore", js_dir=JS_DIR, state=json.dumps(state, ensure_ascii=True)
        )
        result["chart_restore"] = await client.evaluate(expression)

        # Zeichnungen: nur entfernen, was seit dem Schnappschuss neu dazu-
        # gekommen ist (s. `draw_state_guard.py`) -- NACH Symbol/Aufloesung/Typ,
        # damit die aktuelle Zeichnungsliste auf demselben Chart-Zustand
        # beruht wie der Ausgangs-Schnappschuss.
        try:
            shape_ids_before = state.get("_shape_ids_before")
            ids_before_set = set(shape_ids_before) if shape_ids_before is not None else None
            shapes_result = await remove_new_shapes(client, ids_before_set)
            result["shapes_removed"] = shapes_result["removed"]
            result["shapes_left_over"] = shapes_result["left_over"]
        except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
            result["shapes_removed"] = None
            result["shapes_removed_error"] = str(exc)
        result["pine_binding"] = await safe_resolve_pine_anonymous_binding(client)
        # Pine-Editor ZULETZT: unabhaengige Overlay-UI, beeinflusst
        # Symbol/Aufloesung/Studies nicht -- eine neu angelegte Studie aus einem
        # Compile-Aufruf raeumt der "extra_studies_removed"-Schritt oben bereits
        # generisch weg, hier nicht verdoppelt.
        result["pine_editor"] = await restore_pine_editor_state(
            client, state.get("_pine_editor_open_before"), state.get("_pine_editor_source_before")
        )

        # Widgetbar (Watchlist/Alarme) zurueckstellen: dieselben
        # Bausteine wie `tools/ui_panel.py` selbst, kein Test-eigener Nachbau.
        result.update(
            await restore_widgetbar(
                client, state.get("_widgetbar_open_before"), state.get("_widgetbar_active_page_before")
            )
        )

        # Strategie-Tester-Footer-Panel zurueckstellen: reine
        # Auf/Zu-Anzeige, betrifft keine Study-Sichtbarkeit (die deckt
        # `chart_state_restore.js` oben bereits ab).
        result.update(await restore_strategy_tester(client, state.get("_strategy_tester_visible_before")))

        # Waechter gegen TradingViews "Ungespeicherte Aenderungen"-Dialog
        # (Nacharbeit 23.07.2026, s. Moduldocstring): IMMER pruefen, nicht nur
        # im Pine-Editor-Zweig -- ein stehengebliebener Dialog ist niemals ein
        # sauberer Ausgangszustand. Sicher schliessen (Abbrechen), dann dem
        # Aufrufer melden, damit die Fixture den Testlauf als nicht sauber
        # markiert statt still gruen durchzulassen.
        try:
            dialog_state = await pine_common.is_unsaved_changes_dialog_open(client)
            if dialog_state.get("present"):
                await pine_common.cancel_unsaved_changes_dialog(client)
                result["unsaved_dialog_left_open"] = True
            else:
                result["unsaved_dialog_left_open"] = False
        except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
            result["unsaved_dialog_left_open"] = None
            result["unsaved_dialog_check_error"] = str(exc)

        # Generischer Waechter gegen TradingViews juengere Dialog-Familie
        # (Nacharbeit 23.07.2026, Mechanik/Rot-Nachweis in `tests/dialog_guard.py`).
        try:
            sweep = await close_stray_dialogs(client)
            result["generic_dialogs_closed"] = sweep["closed"]
            result["generic_dialog_left_open"] = sweep["left_open"]
        except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
            result["generic_dialog_left_open"] = None
            result["generic_dialog_check_error"] = str(exc)

        return result
    finally:
        await connection.close_all()


@pytest.fixture
def protected_chart_state() -> Iterator[dict]:
    """Sichert Symbol, Timeframe, Chart-Typ, sichtbaren Bereich und Study-Sichtbarkeit
    vor dem Test und stellt sie danach wieder her -- auch wenn der Test mittendrin
    mit einer Ausnahme abbricht (`yield` in einem
    `try`/`finally` deckt beides ab, kein Nebenlauf noetig).

    Liefert den gesicherten Zustand als Dict, falls ein Test ihn selbst braucht
    (z. B. um gezielt eine andere Study als die aktuell sichtbare zu waehlen).
    """
    before = asyncio.run(_snapshot_scenario())
    if not before.get("ok"):
        pytest.skip(f"Chart-Zustand nicht lesbar -- Live-Voraussetzung fehlt: {before}")
    try:
        yield before
    finally:
        restore_result = asyncio.run(_restore_scenario(before))
        # Waechter (Nacharbeit 23.07.2026, s. Moduldocstring): der Dialog
        # wurde oben bereits sicher geschlossen (Abbrechen) -- diese
        # Ausnahme macht den Testlauf trotzdem sichtbar unsauber, statt ihn
        # still gruen durchzulassen.
        if restore_result.get("unsaved_dialog_left_open"):
            raise AssertionError(
                "TradingViews 'Ungespeicherte Aenderungen'-Dialog stand nach dem Testlauf "
                "noch offen -- ueber 'Abbrechen' geschlossen, aber ein Testlauf, der einen "
                "Dialog hinterlaesst, gilt nicht als sauber gelaufen."
            )
        # Generischer Waechter (s. Moduldocstring): raeumt IMMER auf, wirft aber NICHT mehr -- sonst
        # bliebe die Live-Suite dauerhaft rot, sobald irgendein Test einen
        # [data-dialog-name]-Dialog hinterlaesst. Rot->Gruen-Beleg fuers
        # Aufraeumen selbst: `test_live_fixture_erkennt_und_schliesst_generischen_dialog`.
        if restore_result.get("generic_dialogs_closed"):
            warnings.warn(
                "Generischer TradingView-Dialog ([data-dialog-name]) nach dem Testlauf "
                f"vom Waechter geschlossen -- geschlossen: {restore_result.get('generic_dialogs_closed')!r}, "
                f"danach noch offen: {restore_result.get('generic_dialog_left_open')!r}. Der Test hat "
                "seinen eigenen Dialog nicht selbst aufgeraeumt.",
                stacklevel=2,
            )
        # Zeichnungs-Waechter (s. `draw_state_guard.py`): raeumt IMMER auf,
        # wirft aber NICHT -- dieselbe Begruendung wie beim generischen
        # Dialog-Waechter oben (sonst bliebe die Live-Suite dauerhaft rot,
        # sobald irgendein Test eine Zeichnung hinterlaesst). Rot->Gruen-Beleg
        # fuers Entfernen selbst: `test_live_fixture_entfernt_zeichnung_
        # auch_bei_erzwungenem_fehlschlag` in `test_chart_state_guard_live.py`.
        if restore_result.get("shapes_removed"):
            warnings.warn(
                "Zeichnung(en) nach dem Testlauf vom Waechter entfernt -- "
                f"entfernt: {restore_result.get('shapes_removed')!r}, danach "
                f"noch uebrig: {restore_result.get('shapes_left_over')!r}. Der "
                "Test hat seine eigene Zeichnung nicht selbst aufgeraeumt.",
                stacklevel=2,
            )
        warn_if_unresolved(restore_result.get("pine_binding") or {})
