# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_delete_one_by_id` -- Parameterprüfung VOR jedem Kontozugriff, unbekannte
`alert_id` als benannter Fehlschlag statt leerem Erfolg, Mehrdeutigkeits-
Fälle beim Zeilenfund, das Poll-Verhalten des verzögerten Löschens (pollt,
bricht beim Verschwinden ab, meldet nach ausgeschöpftem Fenster einen
Fehlschlag statt eines stillen Erfolgs) und die Feld-Abbildung des
Erfolgsfalls -- ohne echten Browser. Ob die injizierten JS-Bausteine
(insbesondere der echte CDP-Mausklick auf den Bestätigungsdialog) in der
echten Seite greifen, beweist erst `test_alert_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

import pytest

from conftest import RecordingSleep, ScriptedClient

from tools import alert_delete, alert_verify
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "alerts"}
TAB_ALREADY_ACTIVE = {"ok": True, "was_active": True, "now_active": True}
CONFIRM_RECT = {"ok": True, "rect": {"left": 100.0, "top": 200.0, "width": 80.0, "height": 30.0}}

TARGET = {"alertId": 111, "message": "LONG 1h BTC"}
OTHER = {"alertId": 222, "message": "SHORT 1h BTC"}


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

    monkeypatch.setattr(alert_delete, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(alert_delete, "resolve_chart_client", fail_if_called)


# -- Parameterprüfung, KEIN Client aufgelöst --------------------------------


def test_delete_verlangt_alert_id(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_delete_alert_id_falscher_typ_bool(monkeypatch) -> None:
    """`bool` ist in Python ein `int` -- explizit ausgeschlossen, sonst
    würde `True`/`False` unbemerkt als `1`/`0` durchrutschen."""
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": True}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_delete_alert_id_falscher_typ_string(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": "111"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_delete_gibt_reiter_fehlschlag_unveraendert_weiter(monkeypatch) -> None:
    """Lässt sich der Reiter 'Alarme' nicht herstellen, bricht `tv_alert_
    delete` mit dem benannten Grund ab -- kein Collection-Read gegen den
    falschen Reiter, keine Zeile angeklickt."""
    client = ScriptedClient([PANEL_ALREADY_OPEN, {"ok": False, "reason": "tab_switch_failed"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}))

    assert result["ok"] is False
    assert result["status"] == "tab_switch_failed"
    assert len(client.expressions) == 2


# -- Unbekannte alert_id: benannter Fehlschlag, kein leerer Erfolg -----------


def test_delete_unbekannte_alert_id_meldet_alert_not_found(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_ALREADY_OPEN, TAB_ALREADY_ACTIVE, {"ok": True, "alerts": [TARGET, OTHER]}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 999}))

    assert result["ok"] is False
    assert result["status"] == "alert_not_found"
    assert result["data"]["alert_id"] == 999
    assert len(client.expressions) == 3  # Panel-Check + Reiter-Check + Collection-Lesen -- keine Zeile angeklickt


# -- Zeilenfund: Mehrdeutigkeit wird gemeldet, nie geraten -------------------


def test_delete_row_ambiguous_bei_mehreren_treffern(monkeypatch) -> None:
    """`row_ambiguous` bedeutet seit der Umstellung auf ID-basierten Zeilenfund
    NICHT mehr "zwei Alarme mit gleichem Anzeigetext" (das löst die JS-Seite
    jetzt über die `alertId` auf) -- hier steht der Fall dafür, dass die
    Fiber-Suche für dieselbe `alertId` MEHR als eine DOM-Zeile findet, ein
    struktureller Rendering-Defekt. Python bekommt nur `match_count` von der
    JS-Seite gemeldet, unabhängig von der Ursache."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": False, "reason": "row_not_unique", "match_count": 2},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}))

    assert result["ok"] is False
    assert result["status"] == "row_ambiguous"
    assert result["data"]["match_count"] == 2


def test_delete_zwei_alarme_gleicher_text_werden_ueber_id_unterschieden(monkeypatch) -> None:
    """Zwei Alarme mit identischem Anzeigetext und unterschiedlichem Namen
    ließen sich früher BEIDE nicht löschen, weil die Zeile über den
    Anzeigetext gesucht wurde und zwei textgleiche Zeilen als Mehrdeutigkeit
    galten. Die Python-Seite reicht jetzt nur noch die `alert_id` an den
    JS-Baustein durch und vertraut dessen `match_count` -- ob die JS-Seite
    zwei textgleiche Zeilen wirklich über die `alertId` auseinanderhält,
    beweist der Live-Test; hier wird nur geprüft, dass ein `match_count:1`
    von der JS-Seite (wie es die ID-basierte Suche bei echtem
    Text-Zusammenstoß liefert) zu einem echten Erfolg führt, kein
    `row_ambiguous` mehr."""
    same_text_a = {"alertId": 111, "message": "SHORT 1h BTC"}
    same_text_b = {"alertId": 222, "message": "SHORT 1h BTC"}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [same_text_a, same_text_b]},  # before -- gleicher Text, verschiedene ID
            {"ok": True, "match_count": 1},  # JS unterscheidet über alertId, nicht Text
            CONFIRM_RECT,
            {"ok": True, "alerts": [same_text_b]},  # nach der Bestätigung: 111 verschwunden, 222 (gleicher Text!) bleibt
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"] == {"alert_id": 111, "before_count": 2, "after_count": 1}


def test_delete_row_not_in_dom_bei_keinem_treffer(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": False, "reason": "row_not_unique", "match_count": 0},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}))

    assert result["ok"] is False
    assert result["status"] == "row_not_in_dom"


def test_delete_confirm_dialog_not_found(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": True, "match_count": 1},
            {"ok": False, "reason": "confirm_dialog_not_found"},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "confirm_dialog_not_found"


# -- Erfolgsfall: Feld-Abbildung, Erfolg über die Collection -----------------


def test_delete_erfolgreich_liest_ueber_collection_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},  # before
            {"ok": True, "match_count": 1},  # Zeile gefunden, Löschknopf geklickt
            CONFIRM_RECT,
            {"ok": True, "alerts": [OTHER]},  # nach der Bestätigung: 111 verschwunden
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"] == {"alert_id": 111, "before_count": 2, "after_count": 1}
    assert result["side_effects"] == ["alarm_gelöscht"]
    assert len(client.calls) >= 3  # echter CDP-Mausklick auf den Bestätigungsdialog


# -- Poll-Verhalten des verzögerten Löschens ---------------------------------


def test_delete_pollt_bis_zum_verschwinden_und_bricht_dann_ab(monkeypatch) -> None:
    """Zwei Runden zeigen den Alarm noch, die dritte nicht mehr -- die
    Funktion pollt so lange und bricht GENAU beim Verschwinden ab, statt das
    volle Fenster auszuschöpfen."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": True, "match_count": 1},
            CONFIRM_RECT,
            {"ok": True, "alerts": [TARGET, OTHER]},  # Runde 1: noch da
            {"ok": True, "alerts": [TARGET, OTHER]},  # Runde 2: noch da
            {"ok": True, "alerts": [OTHER]},  # Runde 3: weg
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert result["ok"] is True, result
    # 0.3s vor dem Bestätigungs-Klick, dann zwei Poll-Intervalle zwischen den
    # drei Runden -- kein Warten NACH der letzten (erfolgreichen) Runde.
    assert sleep.calls == [0.3, alert_delete.ALERT_DELETE_VERIFY_INTERVAL, alert_delete.ALERT_DELETE_VERIFY_INTERVAL]


def test_delete_meldet_fehlschlag_wenn_das_poll_fenster_ausgeschoepft_ist(monkeypatch) -> None:
    """Der Alarm bleibt über das GESAMTE Poll-Fenster hinweg sichtbar --
    `delete_failed`, kein stiller Erfolg nur weil das Fenster irgendwann
    endet."""
    still_present = {"ok": True, "alerts": [TARGET, OTHER]}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": True, "match_count": 1},
            CONFIRM_RECT,
        ]
        + [still_present] * alert_delete.ALERT_DELETE_VERIFY_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "delete_failed"
    assert result["data"]["alert_id"] == 111
    # 0.3s vor dem Klick, plus (ATTEMPTS-1) Wartezeiten zwischen den Runden --
    # nach der letzten (weiterhin erfolglosen) Runde wird nicht mehr gewartet.
    assert sleep.calls == [0.3] + [alert_delete.ALERT_DELETE_VERIFY_INTERVAL] * (
        alert_delete.ALERT_DELETE_VERIFY_ATTEMPTS - 1
    )


def test_delete_meldet_alarmliste_nicht_lesbar_nach_dem_loeschen(monkeypatch) -> None:
    """Ein Lesefehlschlag nach der Bestätigung ist ein eigener, benannter
    Grund -- nicht dasselbe wie `delete_failed` (dort ist die Liste lesbar,
    zeigt den Alarm aber weiterhin)."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            TAB_ALREADY_ACTIVE,
            {"ok": True, "alerts": [TARGET, OTHER]},
            {"ok": True, "match_count": 1},
            CONFIRM_RECT,
        ]
        + [{"ok": False, "reason": "exception"}] * alert_delete.ALERT_DELETE_VERIFY_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "alerts_unavailable"
