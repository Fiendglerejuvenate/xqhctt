# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Mock-Tests für `alert_state_guard.py` -- reine Python-Logik des
Aufräumzweigs (`_remove_new_alerts`), ohne echten Browser: räumt GENAU die
Alarm-IDs ab, die seit dem Vorher-Bild neu sind (Differenz gegen die Menge
VOR dem Eingriff), nicht per Namens-Präfix gefiltert -- ein fremder
Bestandsalarm bleibt dabei unangetastet, auch wenn er zufällig ein
`zz_test_`-Präfix trüge. Die JS-Bausteine selbst deckt ausschließlich
`test_alert_live_smoke.py` ab (Live-Voraussetzung, s. dortiger Docstring)."""

from __future__ import annotations

import asyncio

import alert_state_guard as asg

FOREIGN_ALERT = {"alert_id": 111, "name": None, "message": "LONG 1h BTC"}
OTHER_FOREIGN_ALERT = {"alert_id": 222, "name": "Altcoins Verkaufen", "message": "Altcoins Verkaufen\nX"}


def _patch_alert_list(monkeypatch, alerts: list) -> None:
    async def fake_alert_list(_overrides):
        return {"ok": True, "data": {"alerts": alerts, "count": len(alerts)}}

    monkeypatch.setattr(asg.alert_read, "alert_list_definitions", fake_alert_list)


def test_remove_new_alerts_loescht_nur_die_differenz_gegen_die_vorher_menge(monkeypatch) -> None:
    """Zwei fremde Bestandsalarme standen schon vorher da (`before_ids`),
    ein dritter (333) ist neu hinzugekommen -- NUR der wird gelöscht, die
    beiden fremden bleiben unangetastet (kein Löschversuch für ihre IDs)."""
    new_alert = {"alert_id": 333, "name": "zz_test_x", "message": "zz_test_x"}
    _patch_alert_list(monkeypatch, [FOREIGN_ALERT, OTHER_FOREIGN_ALERT, new_alert])

    deleted_ids: list = []

    async def fake_delete(overrides):
        deleted_ids.append(overrides["alert_id"])
        return {"ok": True, "data": {"alert_id": overrides["alert_id"]}}

    monkeypatch.setattr(asg.alert_delete, "alert_delete_one_by_id", fake_delete)

    result = asyncio.run(asg._remove_new_alerts({111, 222}))

    assert result["ok"] is True, result
    assert result["new_ids"] == [333]
    assert deleted_ids == [333]  # NUR die neue ID -- keine fremde jemals angefasst


def test_remove_new_alerts_ohne_differenz_loescht_nichts(monkeypatch) -> None:
    """Kein Alarm ist seit dem Vorher-Bild neu hinzugekommen -- der
    Aufräumzweig ruft `tv_alert_delete_one_by_id` kein einziges Mal auf."""
    _patch_alert_list(monkeypatch, [FOREIGN_ALERT, OTHER_FOREIGN_ALERT])

    async def fail_if_called(_overrides):
        raise AssertionError("alert_delete hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(asg.alert_delete, "alert_delete_one_by_id", fail_if_called)

    result = asyncio.run(asg._remove_new_alerts({111, 222}))

    assert result == {"ok": True, "outcomes": [], "new_ids": []}


def test_remove_new_alerts_meldet_lesefehlschlag(monkeypatch) -> None:
    async def fake_alert_list(_overrides):
        return {"ok": False, "status": "alerts_unavailable", "data": {}}

    monkeypatch.setattr(asg.alert_read, "alert_list_definitions", fake_alert_list)

    result = asyncio.run(asg._remove_new_alerts({111}))

    assert result == {"ok": False, "reason": "alerts_unreadable", "outcomes": []}


def test_remove_new_alerts_teilfehlschlag_haelt_die_uebrigen_nicht_auf(monkeypatch) -> None:
    """Zwei neue Alarme, das Löschen des ersten schlägt fehl -- der zweite
    wird trotzdem versucht, und der Fehlschlag steht sichtbar im Ergebnis
    (kein stilles Verschlucken)."""
    new_a = {"alert_id": 301, "name": "zz_test_a", "message": "zz_test_a"}
    new_b = {"alert_id": 302, "name": "zz_test_b", "message": "zz_test_b"}
    _patch_alert_list(monkeypatch, [FOREIGN_ALERT, new_a, new_b])

    attempted: list = []

    async def fake_delete(overrides):
        attempted.append(overrides["alert_id"])
        if overrides["alert_id"] == 301:
            return {"ok": False, "status": "delete_failed"}
        return {"ok": True, "data": {"alert_id": overrides["alert_id"]}}

    monkeypatch.setattr(asg.alert_delete, "alert_delete_one_by_id", fake_delete)

    result = asyncio.run(asg._remove_new_alerts({111}))

    assert attempted == [301, 302]  # beide versucht, der erste Fehlschlag hielt den zweiten nicht auf
    assert result["ok"] is False  # Gesamtergebnis meldet den Teilfehlschlag, kein stiller Erfolg
    assert result["new_ids"] == [301, 302]
    outcome_301 = next(o for o in result["outcomes"] if o["alert_id"] == 301)
    assert outcome_301["outcome"]["ok"] is False


def test_remove_new_alerts_faengt_ausnahme_je_alarm_ab(monkeypatch) -> None:
    """Eine Ausnahme beim Löschen EINES Alarms wird sichtbar ins Ergebnis
    übernommen (kein Absturz des ganzen Aufräumzyklus)."""
    new_alert = {"alert_id": 401, "name": "zz_test_c", "message": "zz_test_c"}
    _patch_alert_list(monkeypatch, [new_alert])

    async def fake_delete(_overrides):
        raise RuntimeError("simulierter Absturz")

    monkeypatch.setattr(asg.alert_delete, "alert_delete_one_by_id", fake_delete)

    result = asyncio.run(asg._remove_new_alerts(set()))

    assert result["ok"] is False
    outcome = result["outcomes"][0]["outcome"]
    assert outcome["ok"] is False
    assert outcome["reason"] == "exception"
