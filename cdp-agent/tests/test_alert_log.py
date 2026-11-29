# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_list_triggered_events` -- Reiter-Wechsel und Wiederherstellung, Feld-Abbildung,
Leer-Fall, Warnung bei aktiven Filtern, Kontraktform. Ohne echten Browser.
Ob `alert_log_read.js` und der Anker `clear-log-button` in der echten Seite
greifen, beweist erst `test_alert_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import alert_log
from tools.contract import has_contract_fields

PANEL_OPEN = {"ok": True, "open": True, "active_page": "alerts"}
# Ausgangsreiter "Alarme" (list), Wechsel auf "Protokoll" (log) hat gegriffen.
TAB_VON_LIST_AUF_LOG = {"ok": True, "previous_tab_id": "list", "was_active": False, "now_active": True}
# Das Panel stand schon auf "Protokoll" -- kein Wechsel, keine Rückstellung.
TAB_SCHON_LOG = {"ok": True, "previous_tab_id": "log", "was_active": True, "now_active": True}
TAB_ZURUECK_AUF_LIST = {"ok": True, "previous_tab_id": "log", "was_active": False, "now_active": True}

_RAW_EVENT = {
    "eventId": "11111111111",
    "firedAt": 1785387788,
    "firedAtIso": "2026-07-30T05:03:08.000Z",
    "fireTimeDisplay": "07:03:08",
    "symbol": "BINANCE:BTCUSDT",
    "ticker": "BTCUSDT",
    "name": "zz_test_log_090",
    "message": "zz_test_log_090 Protokollmessung",
    "webhookStatus": None,
}
_KEINE_FILTER = {"symbol": None, "resolution": None, "types": None}


def _log_result(entries, *, filters=None, fully_loaded=True) -> dict:
    return {
        "ok": True,
        "entries": entries,
        "filters": filters if filters is not None else dict(_KEINE_FILTER),
        "fully_loaded": fully_loaded,
    }


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(alert_log, "resolve_chart_client", fake_resolver)


def test_alert_log_liest_und_bildet_felder_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([_RAW_EVENT]), TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["count"] == 1
    assert result["data"]["events"][0] == {
        "event_id": "11111111111",
        "fired_at": 1785387788,
        "fired_at_iso": "2026-07-30T05:03:08.000Z",
        "fire_time_display": "07:03:08",
        "symbol": "BINANCE:BTCUSDT",
        "ticker": "BTCUSDT",
        "name": "zz_test_log_090",
        "message": "zz_test_log_090 Protokollmessung",
        "webhook_status": None,
    }


def test_alert_log_stellt_den_ausgangsreiter_wieder_her(monkeypatch) -> None:
    """Aus "Alarme" heraus aufgerufen steht danach wieder "Alarme"."""
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([]), TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is True, result
    assert result["side_effects"] == ["reiter_zurueckgestellt_auf_list"]
    assert len(client.expressions) == 4  # Panel, Wechsel, Lesen, Rueckstellung


def test_alert_log_stellt_nichts_zurueck_wenn_protokoll_schon_aktiv_war(monkeypatch) -> None:
    """Aus "Protokoll" heraus aufgerufen steht danach "Protokoll" -- und es
    wird gar nicht erst geklickt."""
    client = ScriptedClient([PANEL_OPEN, TAB_SCHON_LOG, _log_result([_RAW_EVENT])])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is True, result
    assert result["side_effects"] == []
    assert len(client.expressions) == 3  # kein vierter Aufruf zur Rueckstellung


def test_alert_log_stellt_den_reiter_auch_nach_einem_lesefehler_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, {"ok": False, "reason": "anchor_not_found"}, TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is False
    assert result["status"] == "anchor_not_found"
    assert result["side_effects"] == ["reiter_zurueckgestellt_auf_list"]


def test_alert_log_leeres_protokoll_ist_erfolg_mit_leerer_liste(monkeypatch) -> None:
    client = ScriptedClient([PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([]), TAB_ZURUECK_AUF_LIST])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is True, result
    assert result["data"] == {
        "events": [],
        "count": 0,
        "filters": _KEINE_FILTER,
        "fully_loaded": True,
    }
    assert result["warnings"] == []


def test_alert_log_warnt_bei_aktivem_filter(monkeypatch) -> None:
    """Ein gefiltertes Protokoll als vollstaendig zu melden waere eine
    falsche Erfolgsmeldung."""
    gefiltert = {"symbol": "BINANCE:BTCUSDT", "resolution": None, "types": None}
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([_RAW_EVENT], filters=gefiltert), TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is True, result
    assert len(result["warnings"]) == 1
    assert "symbol" in result["warnings"][0]


def test_alert_log_warnt_wenn_die_liste_noch_nachlaedt(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([_RAW_EVENT], fully_loaded=False), TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is True, result
    assert result["data"]["fully_loaded"] is False
    assert len(result["warnings"]) == 1


def test_alert_log_reicht_einen_panel_fehlschlag_unveraendert_durch(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    assert result["ok"] is False
    assert result["status"] == "widgetbar_unavailable"


def test_alert_log_eintrag_ohne_echten_zeitwert_meldet_null_statt_zu_raten(monkeypatch) -> None:
    """Ist `entry.date` keine `Date`-Instanz, bleibt `fired_at` leer -- der
    Anzeigestring wird NICHT zurueckgerechnet."""
    ohne_datum = dict(_RAW_EVENT, firedAt=None, firedAtIso=None)
    client = ScriptedClient(
        [PANEL_OPEN, TAB_VON_LIST_AUF_LOG, _log_result([ohne_datum]), TAB_ZURUECK_AUF_LIST]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(alert_log.alert_list_triggered_events({}))

    event = result["data"]["events"][0]
    assert event["fired_at"] is None
    assert event["fired_at_iso"] is None
    assert event["fire_time_display"] == "07:03:08"
