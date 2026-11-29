"""Live-Smoke-Test fuer `tv_system_get_object_inventory` -- der fachliche
Beleg, dass das Tool nicht nur antwortet (das prueft schon der generische
Konformitaetslauf), sondern die tatsaechliche Wirkung zeigt: ein absichtlich
hinterlassener Rest wird NAMENTLICH gemeldet, ein sauberes Konto meldet
keine Abweichung, und die rechte Widgetbar steht danach wieder auf der Seite,
auf der sie vorher stand.

Baseline-Zahlen werden nicht hart verdrahtet -- das Konto waechst legitim
ueber die Zeit (Pine-Skripte, Watchlists, Alarme kommen und gehen ausserhalb
dieses Tests). Ein erster, unverglichener Aufruf liest den IST-Stand; der
dient danach als Sollwert.

**Widgetbar-Wiederherstellung, beide Richtungen** (live gemessen im
Kontrolllauf: ein blinder Aufruf liess die Leiste immer auf 'Alarme' zurueck,
unabhaengig vom Ausgangszustand, und ein NACHFOLGENDER Watchlist-Test scheiterte
dadurch in einem echten kalten Vollauf, reproduziert): der erste Test startet
mit der Leiste auf 'Watchlist' offen, der zweite mit ihr geschlossen -- beide
muessen den jeweiligen Ausgangszustand nach dem Aufruf wieder vorfinden.

Ein normaler Testlauf uebersptring diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_inventory_live_smoke.py
"""

from __future__ import annotations

import asyncio
from typing import Optional

import pytest

from tools import alert_write, inventory
from tools.chart_common import resolve_chart_client
from tools.ui_panel import _WIDGETBAR_STATE_EXPRESSION, _toggle_widgetbar_panel

pytestmark = pytest.mark.live


async def _widgetbar_page() -> Optional[str]:
    client, _config, failure = await resolve_chart_client({})
    assert failure is None, failure
    state = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
    assert state.get("ok"), state
    return state.get("active_page") if state.get("open") else None


async def _set_widgetbar(page: Optional[str]) -> None:
    client, _config, failure = await resolve_chart_client({})
    assert failure is None, failure
    if page is None:
        current = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
        if current.get("ok") and current.get("open"):
            await _toggle_widgetbar_panel(client, current.get("active_page"), "close")
    else:
        await _toggle_widgetbar_panel(client, page, "open")


def _expected_from_baseline(baseline_data: dict) -> dict:
    """Baut die `expected_*`-Parameter aus einem unverglichenen Aufruf --
    keine hart verdrahtete Kontostand-Zahl."""
    chart = baseline_data["chart"]
    return {
        "expected_pine_scripts": baseline_data["pine_scripts"]["count"],
        "expected_watchlist_rows": baseline_data["watchlist"]["count"],
        "expected_alerts": baseline_data["alerts"]["count"],
        "expected_drawings": baseline_data["drawings"]["count"],
        "expected_symbol": chart["symbol"],
        "expected_resolution": chart["resolution"],
        "expected_chart_type": chart["chart_type"],
        "expected_visible_indicators": chart["visible_indicators"],
    }


def test_live_sauberes_konto_meldet_keine_abweichung_und_stellt_watchlist_wieder_her() -> None:
    asyncio.run(_set_widgetbar("watchlist"))
    assert asyncio.run(_widgetbar_page()) == "watchlist"

    baseline = asyncio.run(inventory.system_get_object_inventory({}))
    assert baseline["ok"] is True, baseline
    assert baseline["data"]["compared"] is False

    result = asyncio.run(inventory.system_get_object_inventory(_expected_from_baseline(baseline["data"])))

    assert result["ok"] is True, result
    assert result["data"]["compared"] is True
    assert result["data"]["deviations"] == {}, result["data"]["deviations"]
    assert result["data"]["clean"] is True
    assert result["data"]["duration_seconds"] < 30, result["data"]  # "Sekunden, nicht Minuten"
    assert result["warnings"] == []

    assert asyncio.run(_widgetbar_page()) == "watchlist", (
        "Widgetbar nicht auf die urspruengliche Seite ('watchlist') zurueckgestellt"
    )


def test_live_absichtlich_hinterlassener_rest_wird_namentlich_gemeldet(protected_test_alerts) -> None:
    baseline = asyncio.run(inventory.system_get_object_inventory({}))
    assert baseline["ok"] is True, baseline
    baseline_alert_count = baseline["data"]["alerts"]["count"]

    test_alert_name = "zz_test_inventory_076"
    # `alert_create_price_alert` stellt seine eigene Panel-Vorbedingung her (`alerts`
    # offen) und schliesst sie nicht wieder -- deshalb wird der Ausgangszustand
    # fuer DIESEN Aufruf erst JETZT gesetzt, nicht schon zu Beginn des Tests
    # (sonst wuerde dieser Test seinen eigenen Vorher-Zustand ueberschreiben,
    # nicht der geprueften `system_get_object_inventory`-Aufruf).
    create_result = asyncio.run(
        alert_write.alert_create_price_alert(
            {"condition": "greater_than", "threshold": 999999.0, "name": test_alert_name}
        )
    )
    assert create_result["ok"] is True, create_result

    asyncio.run(_set_widgetbar(None))
    assert asyncio.run(_widgetbar_page()) is None

    result = asyncio.run(inventory.system_get_object_inventory({"expected_alerts": baseline_alert_count}))

    assert result["ok"] is True, result
    deviation = result["data"]["deviations"]["alerts"]
    assert deviation["expected_count"] == baseline_alert_count
    assert deviation["actual_count"] == baseline_alert_count + 1
    assert test_alert_name in deviation["names"], deviation
    assert result["data"]["clean"] is False

    assert asyncio.run(_widgetbar_page()) is None, "Widgetbar nicht wieder geschlossen"
