# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Zustandsschutz-Baustein fuer Panels -- ergaenzt `chart_state_guard.py`,
ausgelagert wegen der 350-Zeilen-Regel des Projekts (Vorbild
`dialog_guard.py`/`draw_state_guard.py`, die aus demselben Grund neben
`chart_state_guard.py` stehen statt darin).

Die Strategy-Tester-Tool-Gruppe oeffnet die rechte Widgetbar
(Watchlist/Alarme) und das Strategie-Tester-Footer-Panel (`tools/ui_panel.py`)
-- ohne diesen Waechter waere ein offen gelassenes Panel nach einem solchen
Testlauf die Regel, nicht die Ausnahme (dieselbe Begruendung wie bei den
uebrigen Zustandsbereichen in `chart_state_guard.py`s Moduldocstring). Beide
Panel-Arten werden ueber dieselben Bausteine wie das Produkt-Tool gelesen und
zurueckgestellt (`tools.ui_panel._WIDGETBAR_STATE_EXPRESSION`/
`_toggle_widgetbar_panel`/`_toggle_strategy_tester`) -- kein Test-eigener
Nachbau. Study-Sichtbarkeit (z. B. eine waehrend des Tests automatisch
eingeblendete Strategie) deckt der bereits bestehende
`chart_state_restore.js`-Schritt ab, hier nicht verdoppelt.
"""

from __future__ import annotations

from tools import ui_panel


async def snapshot_panel_state(client) -> dict:
    """Liest Offen/Zu-Zustand der Widgetbar (inkl. aktiver Seite) und
    Sichtbarkeit des Strategie-Tester-Panels. Liefert `{"widgetbar_open":
    bool, "widgetbar_active_page": str | None, "strategy_tester_visible":
    bool | None}`."""
    widgetbar_before = await client.evaluate(ui_panel._WIDGETBAR_STATE_EXPRESSION)
    widgetbar_open = bool(widgetbar_before.get("open")) if widgetbar_before.get("ok") else False
    widgetbar_active_page = widgetbar_before.get("active_page") if widgetbar_before.get("ok") else None

    tester_before = await client.evaluate(ui_panel._STRATEGY_TESTER_STATE_EXPRESSION)
    strategy_tester_visible = tester_before.get("visible") if tester_before.get("ok") else None

    return {
        "widgetbar_open": widgetbar_open,
        "widgetbar_active_page": widgetbar_active_page,
        "strategy_tester_visible": strategy_tester_visible,
    }


async def restore_widgetbar(client, wanted_open, wanted_page) -> dict:
    """Stellt Offen/Zu-Zustand und aktive Seite der Widgetbar wieder her.
    Best-effort (s. Moduldocstring): ein Fehlschlag wird gemeldet, wirft aber
    nicht."""
    try:
        widgetbar_now = await client.evaluate(ui_panel._WIDGETBAR_STATE_EXPRESSION)
        now_open = bool(widgetbar_now.get("open")) if widgetbar_now.get("ok") else False
        now_page = widgetbar_now.get("active_page") if widgetbar_now.get("ok") else None
        if (now_open, now_page) != (wanted_open, wanted_page):
            if wanted_open and wanted_page in ui_panel._WIDGETBAR_BUTTON:
                await ui_panel._toggle_widgetbar_panel(client, wanted_page, "open")
            elif now_open and now_page in ui_panel._WIDGETBAR_BUTTON:
                await ui_panel._toggle_widgetbar_panel(client, now_page, "close")
        return {"widgetbar_restored": True}
    except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
        return {"widgetbar_restored": False, "widgetbar_restore_error": str(exc)}


async def restore_strategy_tester(client, wanted_visible) -> dict:
    """Stellt die Sichtbarkeit des Strategie-Tester-Footer-Panels wieder
    her. Best-effort (s. Moduldocstring): ein Fehlschlag wird gemeldet,
    wirft aber nicht."""
    try:
        tester_now = await client.evaluate(ui_panel._STRATEGY_TESTER_STATE_EXPRESSION)
        now_visible = tester_now.get("visible") if tester_now.get("ok") else None
        if wanted_visible is not None and now_visible is not None and wanted_visible != now_visible:
            await ui_panel._toggle_strategy_tester(client, "open" if wanted_visible else "close")
        return {"strategy_tester_restored": True}
    except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
        return {"strategy_tester_restored": False, "strategy_tester_restore_error": str(exc)}
