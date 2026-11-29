# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_list_definitions` -- Panel-Öffnen-Weiterleitung, Reiter-Vorbedingung
("Alarme"/"Protokoll"), Fiber-Collection-Ergebnis, Feld-Abbildung,
Leer-Fall, Kontraktform. Ohne echten Browser. Ob `alert_read_collection.js`
und der Reiter-Anker in der echten Seite tatsächlich greifen, beweist erst
`test_alert_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import alert_read
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "alerts"}
TAB_ALREADY_ACTIVE = {"ok": True, "previous_tab_id": "list", "was_active": True, "now_active": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(alert_read, "resolve_chart_client", fake_resolver)


_RAW_PRICE_ALERT = {
    "alertId": 123456789,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "type": "price",
    "active": True,
    "lastStopReason": "auto",
    "name": "LONG 1h BTC",
    "message": "BTCUSDT Kreuzend 63.849,99",
    "conditionType": "cross",
    "threshold": 15.21943528679254,
    "email": False,
    "mobilePush": False,
    "popup": True,
    "webhook": False,
}


def test_alert_list_liest_und_bildet_felder_ab(monkeypatch) -> None:
    client = ScriptedClient([PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, {"ok": True, "alerts": [_RAW_PRICE_ALERT]}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["count"] == 1
    alert = result["data"]["alerts"][0]
    assert alert == {
        "alert_id": 123456789,
        "symbol": "BINANCE:BTCUSDT",
        "resolution": "1D",
        "alert_type": "price",
        "active": True,
        "stop_reason": "auto",
        "name": "LONG 1h BTC",
        "message": "BTCUSDT Kreuzend 63.849,99",
        "condition": "cross",
        "threshold": 15.21943528679254,
        "notify_email": False,
        "notify_mobile_push": False,
        "notify_popup": True,
        "notify_webhook": False,
    }


def test_alert_list_leeres_konto_ist_ok_true_mit_leerer_liste(monkeypatch) -> None:
    client = ScriptedClient([PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, {"ok": True, "alerts": []}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert result["ok"] is True, result
    assert result["data"]["alerts"] == []
    assert result["data"]["count"] == 0


def test_alert_list_ohne_einfachen_schwellenwert_ist_threshold_none(monkeypatch) -> None:
    """Ein Alarm auf eine Trendlinie (`line`-Serie statt `{type:"value"}`) --
    `threshold` bleibt `None`, kein Fehler."""
    raw = dict(_RAW_PRICE_ALERT, threshold=None, conditionType="less")
    client = ScriptedClient([PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, {"ok": True, "alerts": [raw]}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert result["ok"] is True, result
    assert result["data"]["alerts"][0]["threshold"] is None
    assert result["data"]["alerts"][0]["condition"] == "less"


def test_alert_list_meldet_lesefehlschlag(monkeypatch) -> None:
    client = ScriptedClient([PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, {"ok": False, "reason": "viewmodel_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert result["ok"] is False
    assert result["status"] == "alerts_unavailable"


def test_alert_list_gibt_panel_fehlschlag_unveraendert_weiter(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert result["ok"] is False
    assert result["status"] == "widgetbar_unavailable"
    assert len(client.expressions) == 1  # kein Reiter-/Collection-Read nach fehlgeschlagenem Panel-Öffnen


def test_alert_list_gibt_reiter_fehlschlag_unveraendert_weiter(monkeypatch) -> None:
    """Steht das Panel offen, lässt sich aber der Reiter 'Alarme' nicht
    herstellen, bricht `tv_alert_list_definitions` mit dem benannten Grund ab -- kein
    Collection-Read gegen den falschen Reiter."""
    client = ScriptedClient([PANEL_ALREADY_OPEN, {"ok": False, "reason": "tabs_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_read.alert_list_definitions({}))

    assert result["ok"] is False
    assert result["status"] == "tabs_not_found"
    assert len(client.expressions) == 2  # Panel-Read + Reiter-Versuch, kein Collection-Read


# -- `_ensure_panel_open`: Panel UND Reiter -----------------------------------


def test_ensure_panel_open_meldet_fehlschlag_mit_eigenem_grund(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])

    result = asyncio.run(alert_read._ensure_panel_open(client))

    assert result["ok"] is False
    assert result["status"] == "widgetbar_unavailable"


def test_ensure_panel_open_meldet_erfolg_ohne_kontraktform() -> None:
    """Erfolgsfall ist bewusst kein volles Kontrakt-Ergebnis, sondern nur
    `ok` plus der vorher aktive Reiter -- Vorbild
    `watchlist_read._ensure_panel_open`."""
    client = ScriptedClient([{"ok": True, "open": True, "active_page": "alerts"}, TAB_ALREADY_ACTIVE])

    result = asyncio.run(alert_read._ensure_panel_open(client))

    assert result == {"ok": True, "previous_tab_id": "list"}


def test_ensure_panel_open_meldet_reiter_fehlschlag_mit_eigenem_grund() -> None:
    client = ScriptedClient([{"ok": True, "open": True, "active_page": "alerts"}, {"ok": False, "reason": "tabs_empty"}])

    result = asyncio.run(alert_read._ensure_panel_open(client))

    assert result["ok"] is False
    assert result["status"] == "tabs_empty"


# -- `_ensure_alerts_tab_active`: Regressionsschutz für den Reiter-Fehler ----
# (28.07.2026: der Reiter "Protokoll" wird automatisch aktiv, sobald ein
# Alarm auslöst, und überlebt sowohl `Browser.close` als auch `system_ensure_chart_session_ready`
# -- ohne diese Vorbedingung liefert die Collection auf diesem Reiter nichts.)


def test_ensure_alerts_tab_active_klickt_nicht_wenn_schon_aktiv(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "previous_tab_id": "list", "was_active": True, "now_active": True}])

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client))

    assert result == {"ok": True, "previous_tab_id": "list"}
    assert len(client.expressions) == 1  # ein Lesezugriff, der zugleich den IST-Zustand prüft -- kein Klick nötig


def test_ensure_alerts_tab_active_klickt_wenn_protokoll_aktiv_ist(monkeypatch) -> None:
    """Reiter 'Protokoll' war aktiv (`was_active: False`) -- der Baustein
    klickt und bestätigt den Wechsel im selben Aufruf (`now_active: True`,
    gemessen synchron)."""
    client = ScriptedClient([{"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": True}])

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client))

    assert result == {"ok": True, "previous_tab_id": "log"}


def test_ensure_alerts_tab_active_pollt_bis_der_klick_greift(monkeypatch) -> None:
    """Ein seltener langsamer Render: die ersten beiden Lesezugriffe zeigen
    den Klick noch ohne Wirkung, erst der dritte bestätigt ihn."""
    client = ScriptedClient(
        [
            {"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": False},
            {"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": False},
            {"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": True},
        ]
    )
    sleep = RecordingSleep()

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client, sleep=sleep))

    # Der Ausgangsreiter stammt aus dem ERSTEN Durchlauf -- ab dem zweiten
    # haette der eigene Klick ihn schon verschoben.
    assert result == {"ok": True, "previous_tab_id": "log"}
    assert sleep.calls == [alert_read.TAB_VERIFY_INTERVAL, alert_read.TAB_VERIFY_INTERVAL]


def test_ensure_alerts_tab_active_meldet_fehlschlag_nach_ausgeschoepftem_fenster(monkeypatch) -> None:
    """Der Klick bleibt über das gesamte Poll-Fenster hinweg ohne Wirkung --
    `tab_switch_failed`, kein stiller Erfolg."""
    never_active = {"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": False}
    client = ScriptedClient([never_active] * alert_read.TAB_VERIFY_ATTEMPTS)
    sleep = RecordingSleep()

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client, sleep=sleep))

    assert result == {"ok": False, "reason": "tab_switch_failed", "previous_tab_id": "log"}
    assert len(sleep.calls) == alert_read.TAB_VERIFY_ATTEMPTS - 1


def test_ensure_alerts_tab_active_reiterliste_fehlt_ist_sauberer_fehlschlag(monkeypatch) -> None:
    """Fehlt die Reiterleiste ganz, wird NICHT gepollt -- ein struktureller
    Fehler, kein transientes Timing-Problem."""
    client = ScriptedClient([{"ok": False, "reason": "tabs_not_found"}])

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client))

    assert result == {"ok": False, "reason": "tabs_not_found"}
    assert len(client.expressions) == 1  # kein Retry auf einen strukturellen Fehler


def test_ensure_alerts_tab_active_reiterliste_leer_ist_sauberer_fehlschlag(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "tabs_empty"}])

    result = asyncio.run(alert_read._ensure_alerts_tab_active(client))

    assert result == {"ok": False, "reason": "tabs_empty"}
