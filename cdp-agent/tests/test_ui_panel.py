"""`tv_ui_open_panel`/`tv_ui_close_panel` ohne echten Browser.

Ob `[data-name="base"|"alerts"]`, `window.TradingView.bottomWidgetBar` und
`[aria-label="Handelsfeld"]` in der echten Seite genau dieses Verhalten
zeigen, ist am 23.07.2026 live gemessen (s. Moduldocstring `tools/ui_panel.py`)
und wird vom Live-Konformitaetslauf mitgeprueft -- an einem JS-String
beweisen Unit-Tests nichts.

**Seit 01.08.2026:** `tv_ui_open_panel` (`action`=open|close) wurde in
zwei Tools aufgeteilt -- `tv_ui_open_panel` (nur oeffnen) und
`tv_ui_close_panel` (nur schliessen). Beide rufen denselben Koerper
(`ui_panel._panel_toggle_body`) mit festem Richtungswert -- die Tests hier
pruefen deshalb beide Tools statt eines mit `action`-Parameter.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import ui_panel


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(ui_panel, "resolve_chart_client", fake_resolver)


def test_invalid_panel_wert_open() -> None:
    result = asyncio.run(ui_panel.ui_open_panel({"panel": "nichtvorhanden"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_invalid_panel_wert_close() -> None:
    result = asyncio.run(ui_panel.ui_close_panel({"panel": "nichtvorhanden"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- watchlist/alerts: Widgetbar-Klick-Logik ---------------------------------


def test_watchlist_open_bereits_offen_ist_noop(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "open": True, "active_page": "watchlist"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "watchlist"}))

    assert result["ok"] is True
    assert result["data"]["applied"] is False
    assert result["side_effects"] == []
    assert len(client.expressions) == 1  # nur der Zustands-Read, kein Klick


def test_watchlist_open_klickt_wenn_geschlossen(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": False, "active_page": None},  # vorher: zu
            {"ok": True},  # Klick
            {"ok": True, "open": True, "active_page": "watchlist"},  # danach: offen
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "watchlist"}))

    assert result["ok"] is True
    assert result["data"]["before_open"] is False
    assert result["data"]["after_open"] is True
    assert result["data"]["applied"] is True
    assert result["side_effects"] == ["panel_geoeffnet"]


def test_watchlist_open_klickt_wenn_alerts_aktiv_ist(monkeypatch) -> None:
    """Widgetbar ist offen, aber auf der Alarme-Seite -- `before_open` fuer
    'watchlist' ist damit False (Seiten-Abgleich, nicht nur Breite), ein
    Klick schaltet auf die Watchlist-Seite um. Genau das Szenario, in dem
    `[data-name="watchlists-button"]` ganz im DOM fehlt."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True, "active_page": "alerts"},  # vorher: Alarme aktiv
            {"ok": True},  # Klick
            {"ok": True, "open": True, "active_page": "watchlist"},  # danach: Watchlist aktiv
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "watchlist"}))

    assert result["ok"] is True
    assert result["data"]["before_open"] is False
    assert result["data"]["after_open"] is True
    assert result["data"]["applied"] is True
    assert result["side_effects"] == ["panel_geoeffnet"]


def test_open_panel_zweiter_aufruf_ist_noop(monkeypatch) -> None:
    """No-op-Nachweis je Tool (Akzeptanzkriterium): zweimal
    hintereinander geoeffnet, der zweite Aufruf meldet `applied: false`."""
    client = ScriptedClient(
        [
            {"ok": True, "open": False, "active_page": None},  # vorher: zu
            {"ok": True},  # Klick
            {"ok": True, "open": True, "active_page": "watchlist"},  # danach: offen
            {"ok": True, "open": True, "active_page": "watchlist"},  # zweiter Aufruf: schon offen
        ]
    )
    _patch_resolver(monkeypatch, client)

    first = asyncio.run(ui_panel.ui_open_panel({"panel": "watchlist"}))
    assert first["data"]["applied"] is True

    second = asyncio.run(ui_panel.ui_open_panel({"panel": "watchlist"}))
    assert second["ok"] is True
    assert second["data"]["applied"] is False


def test_alerts_open_bereits_aktiv_ist_noop(monkeypatch) -> None:
    """Regressionstest zum Reiter-Fehler vom 28.07.2026: die Alarm-Seite
    ist bereits aktiv (die Zustandslesung unterscheidet nicht, welcher der
    beiden Reiter "Alarme"/"Protokoll" gerade gewählt ist) -- ein
    'open'-Aufruf darf NICHT klicken. Vorher fehlte der Alarm-Seite ein
    zweiter Anker: stand der Reiter "Protokoll" vorn, meldete die
    Zustandslesung fälschlich active_page=None/"other", und ein
    nachfolgender Klick klappte die bereits offene Leiste zu (live
    gemessen: Breite fiel von 346 auf 45px)."""
    client = ScriptedClient([{"ok": True, "open": True, "active_page": "alerts"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "alerts"}))

    assert result["ok"] is True
    assert result["data"]["applied"] is False
    assert len(client.expressions) == 1  # kein Klick -- die Leiste bleibt offen


def test_alerts_close_klickt_wenn_aktiv(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True, "active_page": "alerts"},  # vorher: alerts aktiv
            {"ok": True},  # Klick
            {"ok": True, "open": False, "active_page": None},  # danach: zu
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_close_panel({"panel": "alerts"}))

    assert result["ok"] is True
    assert result["data"]["before_open"] is True
    assert result["data"]["after_open"] is False
    assert result["side_effects"] == ["panel_geschlossen"]


def test_alerts_close_wenn_watchlist_aktiv_ist_noop(monkeypatch) -> None:
    # alerts ist nicht die aktive Seite -- "schon nicht offen", kein Klick.
    client = ScriptedClient([{"ok": True, "open": True, "active_page": "watchlist"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_close_panel({"panel": "alerts"}))

    assert result["ok"] is True
    assert result["data"]["applied"] is False
    assert len(client.expressions) == 1


def test_close_panel_zweiter_aufruf_ist_noop(monkeypatch) -> None:
    """No-op-Nachweis je Tool (Akzeptanzkriterium): zweimal
    hintereinander geschlossen, der zweite Aufruf meldet `applied: false`."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True, "active_page": "alerts"},  # vorher: alerts aktiv
            {"ok": True},  # Klick
            {"ok": True, "open": False, "active_page": None},  # danach: zu
            {"ok": True, "open": False, "active_page": None},  # zweiter Aufruf: schon zu
        ]
    )
    _patch_resolver(monkeypatch, client)

    first = asyncio.run(ui_panel.ui_close_panel({"panel": "alerts"}))
    assert first["data"]["applied"] is True

    second = asyncio.run(ui_panel.ui_close_panel({"panel": "alerts"}))
    assert second["ok"] is True
    assert second["data"]["applied"] is False


# -- strategy-tester: bottomWidgetBar-API ------------------------------------


def test_strategy_tester_open_ohne_report_meldet_ehrlich() -> None:
    client = ScriptedClient([{"ok": True, "available": False, "visible": False}])
    result = asyncio.run(ui_panel._toggle_strategy_tester(client, "open"))
    assert result["ok"] is False
    assert result["reason"] == "no_strategy_report"


def test_strategy_tester_open_ruft_show_wenn_verfuegbar_aber_zu() -> None:
    client = ScriptedClient(
        [
            {"ok": True, "available": True, "visible": False},
            {"ok": True},  # show()
            {"ok": True, "available": True, "visible": True},
        ]
    )
    result = asyncio.run(ui_panel._toggle_strategy_tester(client, "open"))
    assert result["ok"] is True
    assert result["before_open"] is False
    assert result["after_open"] is True


def test_strategy_tester_close_wenn_bereits_zu_ist_noop() -> None:
    client = ScriptedClient([{"ok": True, "available": True, "visible": False}])
    result = asyncio.run(ui_panel._toggle_strategy_tester(client, "close"))
    assert result["ok"] is True
    assert result["before_open"] is False
    assert result["after_open"] is False
    assert len(client.expressions) == 1  # kein hide()-Aufruf noetig


def test_ui_open_panel_strategy_tester_end_to_end(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "available": True, "visible": True},  # schon offen
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "strategy-tester"}))

    assert result["ok"] is True
    assert result["data"]["applied"] is False


# -- trading: Weg gemessen, aber Kontoaenderung nicht ungefragt getroffen ---


def test_trading_panel_open_meldet_immer_ok_false(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": False,
                "reason": "broker_connection_required",
                "button_present": True,
                "panel_present_but_empty": True,
                "panel_open": False,
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "trading"}))

    assert result["ok"] is False
    assert result["status"] == "broker_connection_required"


def test_trading_panel_close_gemessen_zu_ist_noop(monkeypatch) -> None:
    """Der Broker-Sonderfall gilt nur fuers Oeffnen -- fuers Schliessen wird
    der tatsaechliche Panel-Zustand ueber dieselbe Sonde gemessen
    (`panel_open`). Gemessen zu: gemessener No-op, kein Fehler."""
    client = ScriptedClient(
        [{"ok": False, "reason": "broker_connection_required", "button_present": True, "panel_present_but_empty": True, "panel_open": False}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_close_panel({"panel": "trading"}))

    assert result["ok"] is True
    assert result["data"]["before_open"] is False
    assert result["data"]["after_open"] is False
    assert result["data"]["applied"] is False


def test_trading_panel_close_gemessen_offen_sagt_ehrlich_ab(monkeypatch) -> None:
    """Steht das Panel gemessen offen -- z. B. weil der Nutzer selbst eine
    Broker-/Paper-Trading-Verbindung hergestellt hat --, behauptet das Tool
    keinen ungemessenen Erfolg: es gibt keinen gebauten Klickpfad zum
    Schliessen, der Grund sagt das explizit (nicht
    'broker_connection_required' -- der traefe hier nicht zu, das Konto ist
    ja verbunden)."""
    client = ScriptedClient(
        [{"ok": False, "reason": "broker_connection_required", "button_present": True, "panel_present_but_empty": False, "panel_open": True}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(ui_panel.ui_close_panel({"panel": "trading"}))

    assert result["ok"] is False
    assert result["status"] == "trading_panel_close_not_built"


# -- pine-editor: bestehende Mechanik wiederverwendet ------------------------


def test_pine_editor_open_ruft_ensure_editor_open(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, client)

    async def fake_is_open(_client):
        return False

    async def fake_ensure_open(_client, *, sleep=None):
        return True

    monkeypatch.setattr(ui_panel.pine_common, "is_editor_open", fake_is_open)
    monkeypatch.setattr(ui_panel.pine_common, "ensure_editor_open", fake_ensure_open)

    result = asyncio.run(ui_panel.ui_open_panel({"panel": "pine-editor"}))

    assert result["ok"] is True
    assert result["data"]["before_open"] is False
    assert result["data"]["after_open"] is True
    assert result["side_effects"] == ["panel_geoeffnet"]


# -- ensure_strategy_tester_open: der lockfreie Baustein fuer strategy_common --


def test_ensure_strategy_tester_open_wirft_nie() -> None:
    class ExplodingClient:
        async def evaluate(self, *_args, **_kwargs):
            raise RuntimeError("boom")

    result = asyncio.run(ui_panel.ensure_strategy_tester_open(ExplodingClient()))
    assert result["ok"] is False
