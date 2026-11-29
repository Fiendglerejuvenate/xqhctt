# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_ui_click_element`/`tv_ui_click_at_position` ohne echten Browser.

Geprueft wird hier ausschliesslich die Python-Entscheidungslogik: welche
Eingaben abgewiesen werden, wann ein Klick UNTERBLEIBT (verdeckt,
ausgescrollt, ausserhalb des Fensters) und dass der echte Mausklick, wenn er
kommt, an der gemessenen Elementmitte landet. Ob die JS-Sonden am echten
TradingView dieselben Werte liefern, beweist kein Unit-Test -- dafuer gibt es
`test_ui_click_live_smoke.py`.

Der Nachweis "kein Klick abgesetzt" laeuft ueber `ScriptedClient.calls`: dort
landen die `Input.dispatchMouseEvent`-Aufrufe von `cdp.keyboard.click_at`,
waehrend `evaluate()` in `expressions` mitgeschrieben wird. Eine leere
`calls`-Liste ist damit ein gemessener Beleg, keine Behauptung.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import ui_click


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(ui_click, "resolve_chart_client", fake_resolver)


def _probe(**overrides) -> dict:
    """Antwort von `ui_click_element_probe.js` mit brauchbaren Vorgabewerten."""
    probe = {
        "ok": True,
        "rect": {"left": 100.0, "top": 50.0, "width": 40.0, "height": 20.0},
        "x": 120.0,
        "y": 60.0,
        "in_viewport": True,
        "covered": False,
        "target": {"tag": "div", "data_name": "base", "id": None, "class": "widgetbar-tab"},
        "hit": {"tag": "div", "data_name": "base", "id": None, "class": "widgetbar-tab"},
        "viewport": {"width": 1920, "height": 1080},
    }
    probe.update(overrides)
    return probe


# -- tv_ui_click_element: Eingabepruefung ------------------------------------


def test_fehlender_selector_ist_invalid_parameter() -> None:
    result = asyncio.run(ui_click.ui_click_element({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_leerer_selector_ist_invalid_parameter() -> None:
    result = asyncio.run(ui_click.ui_click_element({"selector": "   "}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_unbekannte_methode_ist_invalid_parameter() -> None:
    result = asyncio.run(ui_click.ui_click_element({"selector": "#x", "method": "tastatur"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- tv_ui_click_element, method='mouse' -------------------------------------


def test_mouse_klickt_die_gemessene_elementmitte(monkeypatch) -> None:
    client = ScriptedClient([_probe()])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": '[data-name="base"]'}))

    assert result["ok"] is True
    assert result["data"]["x"] == 120.0
    assert result["data"]["y"] == 60.0
    assert result["data"]["method"] == "mouse"
    assert result["side_effects"] == ["element_geklickt"]
    # Echter CDP-Mausklick auf genau diesen Punkt: mouseMoved/Pressed/Released.
    methoden = [methode for methode, _params in client.calls]
    assert methoden == ["Input.dispatchMouseEvent"] * 3
    assert all(params["x"] == 120.0 and params["y"] == 60.0 for _methode, params in client.calls)


def test_mouse_element_nicht_gefunden_setzt_keinen_klick_ab(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "element_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": "#gibtsnicht"}))

    assert result["ok"] is False
    assert result["status"] == "element_not_found"
    assert client.calls == []


def test_mouse_ungueltiger_selector_wird_durchgereicht(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "invalid_selector", "error": "SyntaxError"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": "[["}))

    assert result["ok"] is False
    assert result["status"] == "invalid_selector"
    assert client.calls == []


def test_mouse_verdecktes_element_sagt_ab_statt_daneben_zu_klicken(monkeypatch) -> None:
    """Der Kern der Sonde: an der Elementmitte liegt ein anderes Element (der
    am 26.07.2026 gemessene Fall 'Pine-Editor-Dialog ueber dem Trade-Knopf').
    Ein Klick traefe den Dialog -- das Tool meldet das, statt einen Erfolg zu
    behaupten, und nennt den Verdecker."""
    verdecker = {"tag": "div", "data_name": None, "id": None, "class": "dialog-aupIVjNs"}
    client = ScriptedClient([_probe(covered=True, hit=verdecker)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": '[data-name="trade"]'}))

    assert result["ok"] is False
    assert result["status"] == "element_covered"
    assert result["data"]["covered_by"] == verdecker
    assert client.calls == []


def test_mouse_ausgescrolltes_element_sagt_ab(monkeypatch) -> None:
    client = ScriptedClient([_probe(in_viewport=False, x=120.0, y=2400.0)])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": "#weit-unten"}))

    assert result["ok"] is False
    assert result["status"] == "element_out_of_viewport"
    assert client.calls == []


def test_mouse_unsichtbares_element_sagt_ab(monkeypatch) -> None:
    """Nullflaeche (`display:none` o. ae.) -- die Sonde meldet
    `element_not_visible`, es gibt keine Mitte zum Klicken."""
    client = ScriptedClient(
        [{"ok": False, "reason": "element_not_visible", "rect": {"left": 0, "top": 0, "width": 0, "height": 0}}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": "#unsichtbar"}))

    assert result["ok"] is False
    assert result["status"] == "element_not_visible"
    assert client.calls == []


# -- tv_ui_click_element, method='dom' ---------------------------------------


def test_dom_klickt_ohne_maus_events(monkeypatch) -> None:
    ziel = {"tag": "button", "data_name": "base", "id": None, "class": "widgetbar-tab"}
    client = ScriptedClient([{"ok": True, "target": ziel}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": '[data-name="base"]', "method": "dom"}))

    assert result["ok"] is True
    assert result["data"]["method"] == "dom"
    assert result["data"]["target"] == ziel
    assert result["side_effects"] == ["element_geklickt"]
    assert client.calls == []  # synthetischer Klick, kein Input-Domain-Aufruf
    assert len(client.expressions) == 1  # keine Sonde noetig


def test_dom_erreicht_auch_ein_verdecktes_element(monkeypatch) -> None:
    """Gegenprobe zu `test_mouse_verdecktes_element_sagt_ab...`: derselbe
    Selektor, den der Mausweg abweist, ist ueber `dom` klickbar -- genau
    dafuer gibt es die zweite Methode."""
    client = ScriptedClient([{"ok": True, "target": {"tag": "div", "data_name": "trade", "id": None, "class": None}}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": '[data-name="trade"]', "method": "dom"}))

    assert result["ok"] is True


def test_dom_element_nicht_gefunden(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "element_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_element({"selector": "#gibtsnicht", "method": "dom"}))

    assert result["ok"] is False
    assert result["status"] == "element_not_found"


# -- tv_ui_click_at_position -------------------------------------------------


def test_position_ohne_koordinaten_ist_invalid_parameter() -> None:
    result = asyncio.run(ui_click.ui_click_at_position({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_position_mit_unendlicher_koordinate_ist_invalid_parameter() -> None:
    """`require_finite` haelt NaN/Infinity von der JS-Injektion fern -- ein
    `Infinity` im Ausdruck waere syntaktisch gueltiges JavaScript und wuerde
    still eine unsinnige Koordinate klicken."""
    result = asyncio.run(ui_click.ui_click_at_position({"x": float("inf"), "y": 10}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_position_mit_text_ist_invalid_parameter() -> None:
    result = asyncio.run(ui_click.ui_click_at_position({"x": "links", "y": 10}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_position_klickt_und_meldet_was_dort_lag(monkeypatch) -> None:
    ziel = {"tag": "canvas", "data_name": "pane-widget-chart-gui-wrapper", "id": None, "class": "chart-markup-table"}
    client = ScriptedClient(
        [{"ok": True, "in_viewport": True, "viewport": {"width": 1920, "height": 1080}, "target": ziel}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_at_position({"x": 800, "y": 400}))

    assert result["ok"] is True
    assert result["data"]["target"] == ziel
    assert result["data"]["x"] == 800.0
    assert result["side_effects"] == ["position_geklickt"]
    assert [methode for methode, _params in client.calls] == ["Input.dispatchMouseEvent"] * 3


def test_position_ausserhalb_des_fensters_setzt_keinen_klick_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [{"ok": True, "in_viewport": False, "viewport": {"width": 1920, "height": 1080}, "target": None}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_at_position({"x": 5000, "y": 400}))

    assert result["ok"] is False
    assert result["status"] == "position_out_of_viewport"
    assert result["data"]["viewport"] == {"width": 1920, "height": 1080}
    assert client.calls == []


def test_position_sonde_wirft_ausnahme_wird_gemeldet(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "exception", "error": "boom"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_click.ui_click_at_position({"x": 10, "y": 10}))

    assert result["ok"] is False
    assert result["status"] == "exception"
    assert client.calls == []
