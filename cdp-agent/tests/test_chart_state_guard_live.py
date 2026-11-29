"""Live-Nachweis fuer den Zustandsschutz selbst (Zustandswiederherstellung
und erzwungener Fehlschlag).

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`protected_chart_state` einen absichtlich veraenderten Chart-Zustand wirklich
wiederherstellt, und dass sie das auch tut, wenn der Test mittendrin mit einer
Ausnahme abbricht.

Der Nachweis der Zustandswiederherstellung (zwei zusammengehoerige Tests, Reihenfolge im Modul zaehlt): der
erste Test nutzt die ECHTE `protected_chart_state`-Fixture, veraendert Symbol,
Timeframe, Chart-Typ und eine Study-Sichtbarkeit absichtlich und belegt den
Zwischenzustand. Er wirft nichts -- die Fixture stellt danach im normalen
Teardown wieder her. Der zweite Test liest den Chart frisch und unabhaengig
und misst den tatsaechlichen Zustand gegen die vom ersten Test hinterlegte
Baseline -- nicht gegen eine selbst gesetzte Hilfsvariable (Memory-Notiz
"Nachweis misst, was der Nutzer sieht").

Der Nachweis bei erzwungenem Fehlschlag braucht eine echte, aber isolierte Pytest-Session (`pytester`,
in-process): ein generierter Test benutzt dieselbe echte Fixture und wirft
eine Ausnahme NACH der absichtlichen Veraenderung. Der aeussere Test sieht
dessen Fehlschlag (`assert_outcomes(failed=1)`) und misst danach unabhaengig,
dass der Chart trotzdem wieder beim Ausgangszustand steht -- kein
nachgebauter try/finally, sondern das echte Zusammenspiel aus Pytest-
Fixture-Teardown und einer wirklich geworfenen Ausnahme.

**Generischer Dialog-Waechter (23.07.2026, Nacharbeit):** ein
dritter, eigenstaendiger Nachweis nach demselben Muster wie der Nachweis bei
erzwungenem Fehlschlag oben (echte, isolierte Session, echter erzwungener
Fehlschlag) -- ein Test oeffnet einen echten Dialog aus TradingViews
generischer Dialog-Familie und ruft `dialog_guard.close_stray_dialogs()`
direkt auf. GRUEN heisst hier: der Dialog ist danach nachweislich zu
(`left_open: False`) -- ROT war die allererste Fassung des Mechanismus
selbst (dokumentiert in `tests/
dialog_guard.py`: `[data-name="close"]`-only + Escape-Fallback liess
`open-user-script-dialog` nachweislich offen). Die Fixture selbst wirft seit
der Nacharbeit dazu bewusst KEINE Ausnahme mehr fuer generische Dialoge
(Sicherheitsnetz, kein Anklaeger) --
dieser Test haengt deshalb nicht mehr an der Fixture-Teardown-Maschinerie.

**Umgestellt auf `open-user-script-dialog` (gemessen 24.07.2026):**
`select-broker-dialog` ueber `#header-toolbar-trade-desktop` liess sich nicht
mehr provozieren -- echter CDP-Klick ausgefuehrt, der Dialog blieb aus (kein
Codefehler dieses Projekts, TradingView hat den Ablauf offenbar geaendert).
Gemessener, weiterhin tragfaehiger Ausweichweg, derselben generischen
`[data-dialog-name]`-Familie zugehoerig: der Pine-Editor-Dialog "Skript
oeffnen" (`open-user-script-dialog`, Ctrl+O ueber den Skript-Titel-Button --
derselbe Weg wie `_delete_test_script_by_exact_name()` in
`test_pine_live_smoke.py`, hier aber rein lesend: kein Anlegen, kein
Loeschen, kein `pine_save`). Der Nachweis gilt weiterhin dem
Waechter-MECHANISMUS, nicht einem bestimmten Dialogtyp.

**Zeichnungs-Zustandsschutz (26.07.2026):** ein weiterer, eigenstaendiger
Nachweis nach demselben Muster wie oben (echte, isolierte Session, echter
erzwungener Fehlschlag) -- ein generierter Test legt per direkter
JS-Injektion eine Zeichnung an und wirft danach eine Ausnahme. GRUEN heisst
hier: die Menge der Zeichnungs-IDs entspricht danach wieder dem
Ausgangszustand, gemessen unabhaengig ueber `draw_state_guard.
snapshot_shape_ids()`, nicht ueber eine Hilfsvariable der Fixture selbst.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_chart_state_guard_live.py
"""

from __future__ import annotations

import asyncio
import json

import pytest

from cdp import connection, discovery
from cdp.client import PAGE_PING
from cdp.js_loader import render_js
from cdp.sanitize import require_finite, safe_string
from config import load_config
from tools import health, pine_common

import chart_state_guard
import dialog_guard
import draw_state_guard

pytestmark = pytest.mark.live

# Modul-globale Bruecke zwischen den beiden Tests des Zustandswieder-
# herstellungs-Nachweises: der erste traegt die von der Fixture gesicherte
# Baseline ein, der zweite liest sie unabhaengig gegen den dann laengst
# wiederhergestellten Chart nach.
_BASELINE: dict = {}


async def _current_state() -> dict:
    """Unabhaengiger, frischer Schnappschuss -- ohne die Fixture zu benutzen,
    damit der Nachweis nicht an derselben Maschinerie haengt, die er belegen soll."""
    config = load_config()
    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    if not charts:
        pytest.fail("Kein Chart-Tab offen -- Voraussetzung fuer diesen Nachweis.")
    client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    try:
        expression = chart_state_guard.load_js(
            "chart_state_snapshot", js_dir=chart_state_guard.JS_DIR
        )
        return await client.evaluate(expression)
    finally:
        await connection.close_all()


async def _current_shape_ids() -> set:
    """Unabhaengiger, frischer Schnappschuss der Zeichnungs-IDs -- ohne die
    Fixture zu benutzen, damit der Nachweis nicht an derselben Maschinerie
    haengt, die er belegen soll."""
    config = load_config()
    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [p for p in pages if "/chart" in (p.get("url") or "")]
    if not charts:
        pytest.fail("Kein Chart-Tab offen -- Voraussetzung fuer diesen Nachweis.")
    client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    try:
        ids = await draw_state_guard.snapshot_shape_ids(client)
        return ids if ids is not None else set()
    finally:
        await connection.close_all()


def _other_symbol(current: str) -> str:
    return "BINANCE:ETHUSDT" if current != "BINANCE:ETHUSDT" else "BINANCE:BTCUSDT"


def _other_resolution(current: str) -> str:
    return "60" if current != "60" else "1D"


def _other_chart_type(current: int) -> int:
    return 1 if current != 1 else 9  # Candles <-> HollowCandles, beides existierende Typen


# -- Absichtliche Veraenderung, danach der Ausgangszustand ---------------------


def test_live_absichtliche_veraenderung_symbol_timeframe_typ_und_study(
    protected_chart_state,
) -> None:
    """Veraendert Symbol, Timeframe, Chart-Typ und eine Study-Sichtbarkeit und
    belegt, dass der Zwischenzustand wirklich abweicht. Wirft nichts -- die
    Fixture stellt im normalen Teardown wieder her; der NAECHSTE Test misst das."""
    _BASELINE.clear()
    _BASELINE.update(protected_chart_state)
    assert _BASELINE["studies"], "Baseline ohne Studies -- Voraussetzung fuer diesen Nachweis"

    first_study = _BASELINE["studies"][0]
    new_symbol = _other_symbol(_BASELINE["symbol"])
    new_resolution = _other_resolution(_BASELINE["resolution"])
    new_chart_type = _other_chart_type(_BASELINE["chart_type"])
    new_study_visible = not bool(first_study["visible"])

    async def scenario() -> dict:
        config = load_config()
        targets = await discovery.fetch_targets(config.debug_port)
        pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
        charts = [page for page in pages if "/chart" in (page.get("url") or "")]
        client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
        try:
            await client.evaluate(
                f'window.TradingViewApi.activeChart().setSymbol({json.dumps(new_symbol)}, {{}})'
            )
            await asyncio.sleep(1.5)
            await client.evaluate(
                f'window.TradingViewApi.activeChart().setResolution({json.dumps(new_resolution)}, {{}})'
            )
            await asyncio.sleep(1.0)
            await client.evaluate(
                f'window.TradingViewApi.activeChart().setChartType({new_chart_type})'
            )
            study_toggle = (
                'var s = window.TradingViewApi.activeChart().getStudyById(%s); '
                's.setVisible(%s);'
            ) % (json.dumps(first_study["id"]), "true" if new_study_visible else "false")
            await client.evaluate(study_toggle)
            await asyncio.sleep(0.5)

            expression = chart_state_guard.load_js(
                "chart_state_snapshot", js_dir=chart_state_guard.JS_DIR
            )
            return await client.evaluate(expression)
        finally:
            await connection.close_all()

    mid = asyncio.run(scenario())

    assert mid["symbol"] == new_symbol
    assert mid["symbol"] != _BASELINE["symbol"], "Zwischenzustand weicht nicht ab -- Nachweis wertlos"
    assert mid["resolution"] == new_resolution
    assert mid["chart_type"] == new_chart_type
    mid_first_study = next(s for s in mid["studies"] if s["id"] == first_study["id"])
    assert mid_first_study["visible"] == new_study_visible


def test_live_danach_steht_der_ausgangszustand_wieder_da() -> None:
    """Laeuft NACH dem vorigen Test -- dessen Fixture-Teardown ist zu diesem
    Zeitpunkt bereits durchgelaufen. Misst den echten, aktuellen Chart-Zustand
    gegen die vom vorigen Test hinterlegte Baseline."""
    if not _BASELINE:
        pytest.fail(
            "Keine Baseline hinterlegt -- dieser Test muss nach "
            "test_live_absichtliche_veraenderung_... laufen."
        )
    after = asyncio.run(_current_state())

    assert after["symbol"] == _BASELINE["symbol"], (after, _BASELINE)
    assert after["resolution"] == _BASELINE["resolution"], (after, _BASELINE)
    assert after["chart_type"] == _BASELINE["chart_type"], (after, _BASELINE)

    baseline_by_id = {s["id"]: s["visible"] for s in _BASELINE["studies"]}
    after_by_id = {s["id"]: s["visible"] for s in after["studies"]}
    assert after_by_id == baseline_by_id, (after_by_id, baseline_by_id)


# -- Wiederherstellung auch bei erzwungenem Fehlschlag -------------------------


def test_live_fixture_stellt_zustand_auch_bei_erzwungenem_fehlschlag_wieder_her(
    pytester, protected_chart_state
) -> None:
    """Isolierte, aber echte Pytest-Session: ein generierter Test benutzt die
    ECHTE `protected_chart_state`-Fixture, veraendert das Symbol und wirft dann
    absichtlich eine Ausnahme. Die aeussere Assertion sieht dessen Fehlschlag --
    das ist der Beweis, dass wirklich mitten im Test abgebrochen wurde, keine
    Attrappe. Danach wird unabhaengig gemessen, dass der Chart trotzdem wieder
    beim Ausgangszustand steht."""
    baseline = protected_chart_state
    new_symbol = _other_symbol(baseline["symbol"])
    # `!r` erzeugt ein bereits vollstaendig als Python-Quellcode escapetes Literal
    # -- so kollidieren die Anfuehrungszeichen der eingebetteten JS-Zeile nicht
    # mit denen der umschliessenden generierten Python-Datei.
    js_call = 'window.TradingViewApi.activeChart().setSymbol(%s, {})' % json.dumps(new_symbol)

    pytester.makepyfile(
        f"""
        import asyncio
        from chart_state_guard import protected_chart_state
        from cdp import connection, discovery
        from cdp.client import PAGE_PING
        from config import load_config
        from tools import health

        def test_erzwungener_fehlschlag_mitten_im_test(protected_chart_state):
            async def scenario():
                config = load_config()
                targets = await discovery.fetch_targets(config.debug_port)
                pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
                charts = [p for p in pages if "/chart" in (p.get("url") or "")]
                client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
                try:
                    await client.evaluate({js_call!r})
                finally:
                    await connection.close_all()
            asyncio.run(scenario())
            raise RuntimeError("erzwungener Fehlschlag mitten im Test")
        """
    )

    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)

    after = asyncio.run(_current_state())
    assert after["symbol"] == baseline["symbol"], (
        "Zustand nach erzwungenem Fehlschlag NICHT wiederhergestellt",
        after,
        baseline,
    )


# -- Zeichnungs-Zustandsschutz ---------------------------------------------


def test_live_fixture_entfernt_zeichnung_auch_bei_erzwungenem_fehlschlag(
    pytester, protected_chart_state
) -> None:
    """Rot-Nachweis fuer den Zeichnungs-Zustandsschutz (`draw_state_guard.py`):
    isolierte, aber echte Pytest-Session nach demselben Muster wie
    `test_live_fixture_stellt_zustand_auch_bei_erzwungenem_fehlschlag_wieder_her`
    oben. Ein generierter Test benutzt die ECHTE `protected_chart_state`-
    Fixture, legt per direkter JS-Injektion (derselbe Produktbaustein wie
    `tv_draw_create_drawing`, `cdp/js/chart_draw_create_point.js`) eine Zeichnung an
    und wirft danach absichtlich eine Ausnahme. Die aeussere Assertion sieht
    dessen Fehlschlag -- das ist der Beweis, dass wirklich mitten im Test
    abgebrochen wurde, keine Attrappe. Danach wird unabhaengig gemessen, dass
    die Menge der Zeichnungs-IDs wieder dem Ausgangszustand entspricht."""
    baseline_ids = asyncio.run(_current_shape_ids())

    async def _visible_range() -> dict:
        config = load_config()
        targets = await discovery.fetch_targets(config.debug_port)
        pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
        charts = [p for p in pages if "/chart" in (p.get("url") or "")]
        client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
        try:
            return await client.evaluate(
                "window.TradingViewApi.activeChart().getVisibleRange()"
            )
        finally:
            await connection.close_all()

    visible = asyncio.run(_visible_range())
    draw_time = round(visible["from"] + (visible["to"] - visible["from"]) * 0.5)
    # Derselbe Produktbaustein wie `tv_draw_create_drawing` (s. `tools/draw_write.py`),
    # hier direkt gerendert statt ueber das Tool aufgerufen -- der erzeugte
    # Ausdruck wandert unveraendert als String in die generierte Testdatei.
    draw_expression = render_js(
        "chart_draw_create_point",
        SHAPE_TYPE=safe_string("horizontal_line"),
        PRICE=str(require_finite(59999.11)),
        TIME=str(require_finite(draw_time)),
        TEXT="null",
    )

    pytester.makepyfile(
        f"""
        import asyncio
        from chart_state_guard import protected_chart_state
        from cdp import connection, discovery
        from cdp.client import PAGE_PING
        from config import load_config
        from tools import health

        def test_erzwungener_fehlschlag_nach_zeichnung_anlegen(protected_chart_state):
            async def scenario():
                config = load_config()
                targets = await discovery.fetch_targets(config.debug_port)
                pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
                charts = [p for p in pages if "/chart" in (p.get("url") or "")]
                client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
                try:
                    result = await client.evaluate({draw_expression!r}, await_promise=True)
                    assert result.get("ok"), result
                finally:
                    await connection.close_all()
            asyncio.run(scenario())
            raise RuntimeError("erzwungener Fehlschlag nach dem Anlegen einer Zeichnung")
        """
    )

    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)

    after_ids = asyncio.run(_current_shape_ids())
    assert after_ids == baseline_ids, (
        "Zeichnung nach erzwungenem Fehlschlag NICHT entfernt",
        after_ids,
        baseline_ids,
    )


# -- Generischer Dialog-Waechter -----------------------------------------------


async def _stray_dialog_names_present() -> list:
    """Unabhaengiger Schnappschuss ausserhalb der Fixture -- misst, was der
    Nutzer sieht, nicht eine Hilfsvariable der Fixture selbst. Generisch
    (`[data-dialog-name]`), nicht an einen bestimmten Dialogtyp gebunden."""
    config = load_config()
    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [p for p in pages if "/chart" in (p.get("url") or "")]
    client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
    try:
        expr = (
            "Array.from(document.querySelectorAll('[data-dialog-name]'))"
            ".map(function(e){return e.getAttribute('data-name');})"
        )
        return await client.evaluate(expr)
    finally:
        await connection.close_all()


def test_live_sichtbarer_bereich_wird_exakt_wiederhergestellt(protected_chart_state) -> None:
    """Beweist, dass der Zustandsschutz den sichtbaren Bereich
    EXAKT wiederherstellt -- `to` UND `right_offset` (der Leerraum rechts vom
    letzten Balken) sowie `bar_spacing`, nicht nur naeherungsweise. Der linke
    Rand wird gegen die Zeichenbreite geprueft, s. unten.

    **Praezisiert 26.07.2026 (gemessen).** Bis dahin verlangte dieser Test auch
    `from` bitgleich und war je nach Startposition des Charts reproduzierbar
    rot. Die Ursache liegt nicht im Wiederherstellungs-Weg: `visible_range.from`
    folgt aus (bar_spacing, right_offset, **Zeichenbreite**, baseIndex), und die
    Zeichenbreite veraendert die Stoerung dieses Tests selbst -- weit heraus-
    gezoomt zeigt der Chart andere Preis-Labels, TradingView verbreitert die
    Preisskala, die Zeichenflaeche schrumpft. Gemessen 1159 -> 1153 px, exakt
    ein Balken bei `bar_spacing=6`, mit `delta_from` von genau +86400 s bei
    `delta_bar_spacing`/`delta_right_offset` von 0. Die Breite kehrt nicht
    zurueck (auch nicht nach 3 s Ruhe) und laesst sich nicht setzen; beide
    Groessen zugleich zu treffen ist unmoeglich (waehlte man `right_offset` so,
    dass `from` passt, laege der Leerraum rechts daneben). Geprueft wird
    deshalb, dass der linke Rand sich um GENAU die Balkenzahl verschoben hat,
    die die Breitenaenderung hergibt -- bei unveraenderter Breite ist das 0,
    also weiterhin bitgleich. Das ist keine Toleranz, sondern eine Erwartung
    mit einem zweiten Messwert darin.

    Ruft `chart_state_restore.js` DIREKT auf (derselbe `load_js`/`render_js`-
    Aufruf wie im echten Fixture-Teardown, s. `chart_state_guard._restore_
    scenario`) statt auf den Fixture-Teardown zu warten -- einfacherer,
    aequivalenter Nachweis desselben Codepfads.
    Die Fixture selbst restauriert danach zusaetzlich im normalen Teardown --
    redundant, aber harmlos.

    Verstellwerte (`bar_spacing=2`, `right_offset=-120`) sind extern gegen
    genau diesen Baustein verifiziert (gemessen 23.07.2026): treiben
    `from`/`to` messbar auseinander UND `right_offset` von `0` weit ins Minus
    -- der Leerraum rechts vom letzten Balken verschwindet dabei vollstaendig,
    genau das Feld, das der alte Bar-Index-Nachbau nicht traf.
    """
    baseline = protected_chart_state
    assert baseline.get("bar_spacing") is not None, "Baseline ohne bar_spacing -- Voraussetzung fuer diesen Nachweis"
    assert baseline.get("right_offset") is not None, "Baseline ohne right_offset -- Voraussetzung fuer diesen Nachweis"
    assert baseline.get("width") is not None, "Baseline ohne width -- der linke Rand waere nicht beurteilbar"
    assert baseline.get("first_bar") is not None, "Baseline ohne first_bar -- der linke Rand waere nicht beurteilbar"

    async def scenario() -> tuple[dict, dict, dict]:
        config = load_config()
        targets = await discovery.fetch_targets(config.debug_port)
        pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
        charts = [p for p in pages if "/chart" in (p.get("url") or "")]
        client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
        try:
            perturb_expr = (
                "(function(){var ts = window.TradingViewApi.activeChart()._chartWidget.model().timeScale();"
                "ts.setBarSpacing(2); ts.setRightOffset(-120); return {ok:true};})();"
            )
            await client.evaluate(perturb_expr)
            await asyncio.sleep(0.5)

            snapshot_expr = chart_state_guard.load_js(
                "chart_state_snapshot", js_dir=chart_state_guard.JS_DIR
            )
            mid = await client.evaluate(snapshot_expr)

            restore_expr = chart_state_guard.render_js(
                "chart_state_restore",
                js_dir=chart_state_guard.JS_DIR,
                state=json.dumps(baseline, ensure_ascii=True),
            )
            restore_result = await client.evaluate(restore_expr)
            await asyncio.sleep(0.5)

            after = await client.evaluate(snapshot_expr)
            return mid, restore_result, after
        finally:
            await connection.close_all()

    mid, restore_result, after = asyncio.run(scenario())

    # Zwischenzustand muss wirklich abweichen -- sonst waere der Nachweis wertlos.
    assert mid["right_offset"] != baseline["right_offset"], (mid, baseline)
    assert (
        mid["visible_range"]["from"] != baseline["visible_range"]["from"]
        or mid["visible_range"]["to"] != baseline["visible_range"]["to"]
    ), (mid, baseline)

    assert restore_result.get("ok") is True, restore_result
    assert restore_result.get("applied", {}).get("visible_range") is True, restore_result

    # Exakte Gleichheit, nicht "ungefaehr" -- inklusive des Leerraums rechts
    # vom letzten Balken (`right_offset`), den der alte Bar-Index-Nachbau
    # prinzipiell nicht treffen konnte. Der rechte Rand (`to`) haengt nur an
    # `right_offset` und `baseIndex`, nicht an der Zeichenbreite, und bleibt
    # deshalb bitgleich gefordert.
    assert after["visible_range"]["to"] == baseline["visible_range"]["to"], (after, baseline)
    assert after["right_offset"] == baseline["right_offset"], (after, baseline)
    assert after["bar_spacing"] == baseline["bar_spacing"], (after, baseline)

    # Der linke Rand: um genau die Balkenzahl verschoben, die die Aenderung der
    # Zeichenbreite hergibt. Blieb die Breite gleich, ist die Erwartung 0 --
    # dann muss `first_bar` bitgleich sein und `from` mit ihm. Der Rest der
    # Formel (`baseIndex`, Bar-Zeitstempel) ist unveraendert, weil weder Symbol
    # noch Aufloesung angefasst wurden.
    assert after["width"] is not None and after["first_bar"] is not None, after
    erwartete_verschiebung = round((baseline["width"] - after["width"]) / baseline["bar_spacing"])
    tatsaechliche_verschiebung = after["first_bar"] - baseline["first_bar"]
    assert tatsaechliche_verschiebung == erwartete_verschiebung, (
        "Linker Rand nicht durch die Breitenaenderung erklaert",
        {
            "erwartete_verschiebung_in_balken": erwartete_verschiebung,
            "tatsaechliche_verschiebung_in_balken": tatsaechliche_verschiebung,
            "width_baseline": baseline["width"],
            "width_after": after["width"],
            "from_baseline": baseline["visible_range"]["from"],
            "from_after": after["visible_range"]["from"],
        },
    )


def test_live_fixture_erkennt_und_schliesst_generischen_dialog(protected_chart_state) -> None:
    """Rot->Gruen-Nachweis fuer den Waechter-MECHANISMUS selbst (s. `tests/
    dialog_guard.py` fuer den vollen Rot-Befund: die allererste Fassung mit
    `[data-name="close"]`-only + Escape-Fallback liess `open-user-script-
    dialog` nachweislich offen -- `left_open: true` nach allen Runden, per
    echtem, nicht simuliertem Testlauf gemessen).

    Dieser Test oeffnet den Pine-Editor, provoziert per echtem CDP-Mausklick
    auf den Skript-Titel-Button und den `Ctrl+O`-Menuepunkt einen echten
    `open-user-script-dialog` ("Skript oeffnen", rein lesend -- kein Anlegen,
    kein Loeschen, kein `pine_save`) und ruft `close_stray_dialogs()` direkt
    auf (der Waechter ist ein Sicherheitsnetz, kein Anklaeger --
    `protected_chart_state`s Teardown
    wirft dafuer bewusst NICHTS mehr, s. `chart_state_guard.py`; der Beweis,
    dass das Aufraeumen selbst funktioniert, gehoert deshalb hierher, nicht
    in einen Teardown-Fehlschlag). `protected_chart_state` sichert und
    restauriert den geoeffneten Editor selbst."""

    async def scenario() -> dict:
        config = load_config()
        targets = await discovery.fetch_targets(config.debug_port)
        pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
        charts = [p for p in pages if "/chart" in (p.get("url") or "")]
        client = await connection.get_client(charts[0]["webSocketDebuggerUrl"], ping=PAGE_PING)
        try:
            opened = await pine_common.ensure_editor_open(client)
            assert opened, "Pine-Editor liess sich nicht oeffnen -- Nachweis waere wertlos"
            title_click = await client.evaluate(
                '(function(){var b=document.querySelector(\'[data-qa-id="pine-script-title-button"]\');'
                "if(!b) return {ok:false, reason:'title_button_not_found'}; b.click(); return {ok:true};})();"
            )
            assert title_click.get("ok"), title_click
            await asyncio.sleep(1.0)
            ctrl_o_click = await client.evaluate(
                '(function(){var item=document.querySelector(\'[aria-keyshortcuts="Ctrl+O"]\');'
                "if(!item) return {ok:false, reason:'open_item_not_found'}; item.click(); return {ok:true};})();"
            )
            assert ctrl_o_click.get("ok"), ctrl_o_click
            await asyncio.sleep(1.0)
            present = await client.evaluate('!!document.querySelector(\'[data-name="open-user-script-dialog"]\')')
            assert present, "Dialog wurde nicht provoziert -- Nachweis waere wertlos"

            return await dialog_guard.close_stray_dialogs(client)
        finally:
            await connection.close_all()

    sweep = asyncio.run(scenario())

    assert sweep["closed"] == ["open-user-script-dialog"], sweep
    assert sweep["left_open"] is False, sweep  # GRUEN: der Dialog ist wirklich zu

    after = asyncio.run(_stray_dialog_names_present())
    assert after == [], f"generischer Dialog steht nach dem Aufraeumen noch offen: {after}"
