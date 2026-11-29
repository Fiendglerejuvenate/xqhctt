# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_ui_get_panel_state` ohne echten Browser.

Geprueft wird die Auswertung der vier Messwege -- die Zuordnung
Widgetbar-Seite -> Panel, der Unterschied zwischen "Strategie-Tester zu" und
"kein Report vorhanden", und dass eine Teilmessung `ok:false` liefert statt
eines geglaetteten Erfolgs.

Ob die vier JS-Bausteine an der echten Seite die richtigen Werte liefern,
beweist kein Unit-Test -- sie sind dieselben, die `tools/ui_panel.py` seit dem
23.07.2026 live benutzt.

Reihenfolge der Antworten im `ScriptedClient` = Reihenfolge der Lesevorgaenge
im Tool: Pine-Editor, Widgetbar, Strategie-Tester, Handelspanel.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import ui_panel_state


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(ui_panel_state, "resolve_chart_client", fake_resolver)


def _alle_lesbar(
    *,
    editor_open: bool = False,
    bar_open: bool = False,
    active_page=None,
    tester_visible: bool = False,
    tester_available: bool = False,
    trading_open: bool = False,
) -> list:
    return [
        {"ok": True, "open": editor_open},
        {"ok": True, "open": bar_open, "active_page": active_page, "width": 346 if bar_open else 45},
        {"ok": True, "available": tester_available, "visible": tester_visible},
        {"ok": False, "reason": "broker_connection_required", "panel_open": trading_open},
    ]


def test_alle_panels_zu(monkeypatch) -> None:
    client = ScriptedClient(_alle_lesbar())
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is True
    assert result["status"] == "ok"
    assert result["side_effects"] == []
    assert {name: state["open"] for name, state in result["data"]["panels"].items()} == {
        "pine-editor": False,
        "watchlist": False,
        "alerts": False,
        "strategy-tester": False,
        "trading": False,
    }
    assert result["data"]["unmeasured"] == {}
    assert result["data"]["active_page"] is None


def test_widgetbar_offen_auf_alerts_meldet_nur_alerts_offen(monkeypatch) -> None:
    """Die rechte Leiste zeigt hoechstens eine Seite -- offen zaehlt nur das
    Panel, dessen Seite aktiv ist."""
    client = ScriptedClient(_alle_lesbar(bar_open=True, active_page="alerts"))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is True
    assert result["data"]["panels"]["alerts"]["open"] is True
    assert result["data"]["panels"]["watchlist"]["open"] is False
    assert result["data"]["active_page"] == "alerts"


def test_widgetbar_offen_auf_fremder_seite(monkeypatch) -> None:
    """Leiste offen, aber weder Watchlist noch Alarme (z. B. Details oder
    Nachrichten) -- beide Panels zu, `active_page` erklaert warum."""
    client = ScriptedClient(_alle_lesbar(bar_open=True, active_page="other"))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is True
    assert result["data"]["panels"]["watchlist"]["open"] is False
    assert result["data"]["panels"]["alerts"]["open"] is False
    assert result["data"]["active_page"] == "other"


def test_strategie_tester_offen_mit_report(monkeypatch) -> None:
    client = ScriptedClient(_alle_lesbar(tester_visible=True, tester_available=True))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["data"]["panels"]["strategy-tester"] == {"open": True, "available": True}


def test_strategie_tester_ohne_report_ist_nicht_dasselbe_wie_zu(monkeypatch) -> None:
    """`available:false` heisst: es gibt gar keinen Report zu zeigen. Das ist
    eine andere Aussage als `open:false` und wird nicht dahinter versteckt."""
    client = ScriptedClient(_alle_lesbar(tester_visible=False, tester_available=False))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["data"]["panels"]["strategy-tester"] == {"open": False, "available": False}


def test_pine_editor_offen(monkeypatch) -> None:
    client = ScriptedClient(_alle_lesbar(editor_open=True))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["data"]["panels"]["pine-editor"]["open"] is True


def test_handelspanel_offen_trotz_ok_false_der_sonde(monkeypatch) -> None:
    """`ui_panel_trading_probe.js` meldet grundsaetzlich `ok:false` -- das ist
    die Aussage seines Oeffnen-Zweigs, kein Lesefehler. `panel_open` gilt."""
    client = ScriptedClient(_alle_lesbar(trading_open=True))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is True
    assert result["data"]["panels"]["trading"]["open"] is True
    assert result["data"]["unmeasured"] == {}


# -- Teilmessung ist kein Erfolg --------------------------------------------


def test_fehlender_widgetbar_macht_beide_panels_unmessbar(monkeypatch) -> None:
    antworten = _alle_lesbar()
    antworten[1] = {"ok": False, "reason": "widgetbar_not_found"}
    client = ScriptedClient(antworten)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is False
    assert result["status"] == "panel_state_incomplete"
    assert result["data"]["unmeasured"] == {
        "watchlist": "widgetbar_not_found",
        "alerts": "widgetbar_not_found",
    }
    # Die uebrigen drei sind trotzdem gemessen und stehen im Ergebnis.
    assert set(result["data"]["panels"]) == {"pine-editor", "strategy-tester", "trading"}


def test_unlesbare_sichtbarkeit_des_testers_wird_nicht_geraten(monkeypatch) -> None:
    """`isVisible()` nicht lesbar -> kein Zustand behaupten (der JS-Baustein
    liefert dann `visible: null`)."""
    antworten = _alle_lesbar()
    antworten[2] = {"ok": True, "available": True, "visible": None}
    client = ScriptedClient(antworten)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is False
    assert result["data"]["unmeasured"] == {"strategy-tester": "visibility_unreadable"}
    assert "strategy-tester" not in result["data"]["panels"]


def test_fehlendes_panel_open_der_trading_sonde_ist_unmessbar(monkeypatch) -> None:
    antworten = _alle_lesbar()
    antworten[3] = {"ok": False, "reason": "exception"}
    client = ScriptedClient(antworten)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is False
    assert result["data"]["unmeasured"] == {"trading": "exception"}


def test_liest_nur_und_klickt_nicht(monkeypatch) -> None:
    """Vier Lesevorgaenge, kein fuenfter Aufruf -- das Tool veraendert nichts."""
    client = ScriptedClient(_alle_lesbar(bar_open=True, active_page="watchlist"))
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel_state.ui_get_panel_state({}))

    assert result["ok"] is True
    assert len(client.expressions) == 4
    assert client.calls == []  # keine CDP-Input-Domain, kein Klick
