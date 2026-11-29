# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_create_price_alert` -- Parameterprüfung VOR jedem Kontozugriff, der
symbol-Abgleich VOR dem Alarm-Panel, Kontraktform und Regel 1 (Erfolg wird
über die Collection zurückgelesen: neue Alarm-ID = Menge danach minus Menge
davor, nie der Klick-Rückgabewert), ohne echten Browser. Ob die injizierten
JS-Bausteine (insbesondere Bedingungsauswahl und die per Tastatur commitete
Schwelle) in der echten Seite greifen, beweist erst
`test_alert_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

import pytest
import math

from conftest import RecordingSleep, ScriptedClient

from tools import alert_verify, alert_write
from tools.contract import has_contract_fields

SYMBOL_INFO = {"ok": True, "full_name": "BINANCE:BTCUSDT"}
PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "alerts"}
TAB_ALREADY_ACTIVE = {"ok": True, "was_active": True, "now_active": True}
COLLECTION_BEFORE = {"ok": True, "alerts": [{"alertId": 111}]}
OPEN_RECT = {"ok": True, "rect": {"left": 0.0, "top": 0.0, "width": 10.0, "height": 10.0}}
OPERATOR_ALREADY_CROSSING = {"ok": True, "text": "Kreuzend", "expanded": False}
CLICK_OK = {"ok": True}
NAME_SET_OK = {"ok": True, "value": "zz_test_erfolg"}
NOTIFICATIONS_BOTH_ON = {
    "ok": True,
    "before": {"send-email": True, "notify-on-app": True},
    "flipped": ["send-email", "notify-on-app"],
}
VALUE_RECT = {"ok": True, "rect": {"left": 0.0, "top": 0.0, "width": 10.0, "height": 10.0}, "current_value": "63000"}


@pytest.fixture(autouse=True)
def _server_unreadable(monkeypatch):
    """Diese Tests prüfen den Panel-Weg: die Serverliste gilt als nicht
    lesbar. Der Serverweg steht in `test_alert_verify.py`."""

    async def unreadable(_client):
        return None

    monkeypatch.setattr(alert_verify, "read_server_alert_ids", unreadable)


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(alert_write, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(alert_write, "resolve_chart_client", fail_if_called)


# -- Parameterprüfung, KEIN Client aufgelöst --------------------------------


def test_create_unbekannte_bedingung_ohne_client(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "unsinn", "threshold": 1.0, "name": "zz_test_x"}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_create_nicht_endlicher_threshold_ohne_client(monkeypatch) -> None:
    """NaN/Infinity werden von `require_finite()` abgewiesen -- vor jedem
    Kontozugriff, kein halb angelegter Alarm möglich."""
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(
        alert_write.alert_create_price_alert({"condition": "crossing", "threshold": math.nan, "name": "zz_test_x"})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_create_leerer_name_ohne_client(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_create_fehlender_name_ohne_client(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_create_falscher_message_typ_ohne_client(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(
        alert_write.alert_create_price_alert(
            {"condition": "crossing", "threshold": 1.0, "name": "zz_test_x", "message": 123}
        )
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Symbol-Abgleich VOR dem Alarm-Panel -------------------------------------


def test_create_abweichendes_symbol_ist_fehlschlag_vor_dem_alarm_panel(monkeypatch) -> None:
    """Nur der Chart-Symbol-Lesezugriff findet statt -- das Alarm-Panel wird
    gar nicht erst geöffnet, kein einziger Alarm-Bezogener Aufruf."""
    client = ScriptedClient([SYMBOL_INFO])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        alert_write.alert_create_price_alert(
            {"condition": "crossing", "threshold": 1.0, "name": "zz_test_x", "symbol": "NASDAQ:AAPL"}
        )
    )

    assert result["ok"] is False
    assert result["status"] == "symbol_mismatch"
    assert result["data"]["chart_symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["wanted_symbol"] == "NASDAQ:AAPL"
    assert len(client.expressions) == 1  # ausschließlich der Symbol-Check, kein Alarm-Zugriff


def test_create_gibt_reiter_fehlschlag_unveraendert_weiter(monkeypatch) -> None:
    """Lässt sich der Reiter 'Alarme' nicht herstellen, bricht `tv_alert_
    create` mit dem benannten Grund ab -- kein Collection-Read, kein
    geöffneter Erstellen-Dialog."""
    client = ScriptedClient([SYMBOL_INFO, PANEL_ALREADY_OPEN, {"ok": False, "reason": "tab_switch_failed"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}))

    assert result["ok"] is False
    assert result["status"] == "tab_switch_failed"
    assert len(client.expressions) == 3


def test_create_symbol_nicht_aufgeloest_gibt_grund_weiter(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "symbol_not_resolved"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}))

    assert result["ok"] is False
    assert result["status"] == "symbol_not_resolved"


def test_create_passendes_symbol_wird_akzeptiert(monkeypatch) -> None:
    """Groß-/Kleinschreibung und Randleerzeichen sind egal -- derselbe
    Vergleich, der ein abweichendes Symbol ablehnt, lässt das passende durch."""
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,
            NAME_SET_OK,
            CLICK_OK,
            CLICK_OK,
            NOTIFICATIONS_BOTH_ON,
            CLICK_OK,
            VALUE_RECT,
            {"ok": True, "alerts": [{"alertId": 111}, {"alertId": 222}]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        alert_write.alert_create_price_alert(
            {
                "condition": "crossing",
                "threshold": 1.0,
                "name": "zz_test_erfolg",
                "symbol": " binance:btcusdt ",
            },
            sleep=sleep,
        )
    )

    assert result["ok"] is True, result


# -- Erfolgsfall: Feld-Abbildung, Erfolg über die Collection -----------------


def test_create_erfolgreich_liest_neue_alert_id_ueber_collection_zurueck(monkeypatch) -> None:
    """Kein Feld des Erfolgs stammt aus dem Klick-Rückgabewert -- `alert_id`
    ist die Differenz der Alarm-ID-Mengen nach minus vor dem Anlegen."""
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,  # message-button öffnen
            NAME_SET_OK,  # #alert-name setzen
            CLICK_OK,  # Nachricht-Unterdialog "Anwenden"
            CLICK_OK,  # notifications-button öffnen
            NOTIFICATIONS_BOTH_ON,
            CLICK_OK,  # Benachrichtigungen-Unterdialog "Anwenden"
            VALUE_RECT,
            {"ok": True, "alerts": [{"alertId": 111}, {"alertId": 222}]},  # nach dem Anlegen: 222 ist neu
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        alert_write.alert_create_price_alert(
            {"condition": "crossing", "threshold": 63000.0, "name": "zz_test_erfolg"}, sleep=sleep
        )
    )

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"] == {
        "alert_id": 222,
        "symbol": "BINANCE:BTCUSDT",
        "condition": "crossing",
        "threshold": 63000.0,
        "name": "zz_test_erfolg",
        "notifications_before": {"send-email": True, "notify-on-app": True},
        "notifications_flipped": ["send-email", "notify-on-app"],
    }
    assert result["side_effects"] == ["alarm_angelegt"]
    assert len(client.calls) >= 3  # echter CDP-Mausklick beim Dialog-Öffnen


def test_create_kein_neuer_alarm_meldet_create_failed_nach_ausgeschoepftem_poll(monkeypatch) -> None:
    """Die Alarm-ID-Menge bleibt über den GESAMTEN Poll-Deckel unverändert --
    `create_failed` erst nach `CREATE_VERIFY_ATTEMPTS` erfolglosen Runden,
    nicht schon nach einem einzelnen Lesevorgang."""
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,
            NAME_SET_OK,
            CLICK_OK,
            CLICK_OK,
            NOTIFICATIONS_BOTH_ON,
            CLICK_OK,
            VALUE_RECT,
            *([COLLECTION_BEFORE] * alert_write.CREATE_VERIFY_ATTEMPTS),  # jede Runde: kein neuer Alarm
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}, sleep=sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "create_failed"
    # alle Runden bis auf die letzte gefolgt von einer Wartezeit
    assert sleep.calls.count(alert_write.CREATE_VERIFY_INTERVAL) == alert_write.CREATE_VERIFY_ATTEMPTS - 1


def test_create_pollt_ueber_mehrere_runden_bis_der_alarm_auftaucht(monkeypatch) -> None:
    """Race-Fall: der neue Alarm erscheint erst in einer späteren Poll-Runde,
    nicht schon in der ersten -- der Poll holt das nach, statt sofort
    `create_failed` zu melden (genau der Unterschied zur vormals einmaligen
    Wartezeit, s. Moduldocstring)."""
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,
            NAME_SET_OK,
            CLICK_OK,
            CLICK_OK,
            NOTIFICATIONS_BOTH_ON,
            CLICK_OK,
            VALUE_RECT,
            COLLECTION_BEFORE,  # Runde 1: noch nicht da
            COLLECTION_BEFORE,  # Runde 2: noch nicht da
            {"ok": True, "alerts": [{"alertId": 111}, {"alertId": 222}]},  # Runde 3: da
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}, sleep=sleep)
    )

    assert result["ok"] is True, result
    assert result["data"]["alert_id"] == 222
    assert sleep.calls.count(alert_write.CREATE_VERIFY_INTERVAL) == 2


def test_create_mehrere_neue_ids_meldet_create_ambiguous(monkeypatch) -> None:
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,
            NAME_SET_OK,
            CLICK_OK,
            CLICK_OK,
            NOTIFICATIONS_BOTH_ON,
            CLICK_OK,
            VALUE_RECT,
            {"ok": True, "alerts": [{"alertId": 111}, {"alertId": 222}, {"alertId": 333}]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}, sleep=sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "create_ambiguous"
    assert result["data"]["new_alert_ids"] == [222, 333]


# -- Abbruch mittendrin: Escape, kein Halb-Alarm -----------------------------


def test_create_bricht_dialog_per_escape_ab_wenn_bedingungsauswahl_scheitert(monkeypatch) -> None:
    """Scheitert ein Schritt nach dem Öffnen des Dialogs, wird per Escape
    abgebrochen -- vor dem finalen Enter ist nichts gespeichert."""
    client = ScriptedClient(
        [SYMBOL_INFO, PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, COLLECTION_BEFORE, OPEN_RECT, OPERATOR_ALREADY_CROSSING]
    )
    _patch_resolver(monkeypatch, client)

    async def fake_set_condition(_client, _condition, *, sleep=None):
        return {"ok": False, "reason": "operator_option_not_found"}

    monkeypatch.setattr(alert_write, "_set_condition", fake_set_condition)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "greater_than", "threshold": 1.0, "name": "zz_test_x"}))

    assert result["ok"] is False
    assert result["status"] == "operator_option_not_found"
    # Escape: keyDown + keyUp -- zwei echte Tastatur-Calls, kein DOM-Klick
    escape_calls = [c for c in client.calls if c[0] == "Input.dispatchKeyEvent"]
    assert len(escape_calls) == 2


def test_create_bricht_bei_fehlschlag_der_benachrichtigungen_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [
            SYMBOL_INFO,
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            COLLECTION_BEFORE,
            OPEN_RECT,
            OPERATOR_ALREADY_CROSSING,
            CLICK_OK,
            NAME_SET_OK,
            CLICK_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    async def fake_ensure_notifications_off(_client, *, sleep=None):
        return {"ok": False, "reason": "toggle_not_found"}

    monkeypatch.setattr(alert_write, "_ensure_notifications_off", fake_ensure_notifications_off)

    result = asyncio.run(alert_write.alert_create_price_alert({"condition": "crossing", "threshold": 1.0, "name": "zz_test_x"}))

    assert result["ok"] is False
    assert result["status"] == "toggle_not_found"
