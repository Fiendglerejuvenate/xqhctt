# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Erfolgsprüfung der Alarm-Tools am Server (`tools/alert_verify.py`) --
maßgeblich ist die Serverliste, das Panel nur als Rückfall mit Warnung.

Anlass (gemessen 24.09.2026): das Panel führte drei Alarme, der Server
keinen; `tv_alert_delete_one_by_id` meldete deshalb `delete_failed` für einen
Alarm, den es nicht mehr gab. Ob der `fetch` auf `list_alerts` in der echten
Seite greift, belegt erst ein Live-Aufruf.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from conftest import RecordingSleep

from tools import alert_delete, alert_verify
from tools.alert_read import ALERT_COLLECTION_EXPRESSION


class _SplitClient:
    """Antwortet getrennt für Serverliste und Panel-Collection, je Aufruf der
    nächste Stand; der letzte Stand bleibt stehen."""

    def __init__(self, server: list, panel: list, other: Optional[list] = None) -> None:
        self._server = list(server)
        self._panel = list(panel)
        self._other = list(other or [])
        self.expressions: list[str] = []
        self.calls: list = []

    @staticmethod
    def _next(states: list):
        return states.pop(0) if len(states) > 1 else states[0]

    async def evaluate(self, expression: str, **_kwargs):
        self.expressions.append(expression)
        if expression == alert_verify.SERVER_LIST_EXPRESSION:
            ids = self._next(self._server)
            return {"ok": False, "reason": "fetch_failed"} if ids is None else {"ok": True, "alert_ids": ids}
        if expression == ALERT_COLLECTION_EXPRESSION:
            ids = self._next(self._panel)
            return {"ok": True, "alerts": [{"alertId": i} for i in ids]}
        return self._other.pop(0)

    async def call(self, method: str, params: Optional[dict] = None, **_kwargs) -> dict:
        self.calls.append((method, params))
        return {}


def _poll_deleted(client, alert_id: int) -> dict:
    return asyncio.run(
        alert_verify.poll_deleted(client, alert_id, attempts=5, interval=0.3, sleeper=RecordingSleep())
    )


def _poll_created(client, panel_before: set, server_before) -> dict:
    return asyncio.run(
        alert_verify.poll_created(
            client, panel_before, server_before, attempts=5, interval=0.1, sleeper=RecordingSleep()
        )
    )


def test_server_liste_wird_gelesen() -> None:
    client = _SplitClient(server=[[1, 2]], panel=[[]])
    assert asyncio.run(alert_verify.read_server_alert_ids(client)) == {1, 2}


def test_server_liste_nicht_lesbar_ist_none() -> None:
    client = _SplitClient(server=[None], panel=[[]])
    assert asyncio.run(alert_verify.read_server_alert_ids(client)) is None


def test_geloescht_zaehlt_der_server_auch_wenn_das_panel_ihn_noch_zeigt() -> None:
    client = _SplitClient(server=[[]], panel=[[111, 222]])
    verdict = _poll_deleted(client, 111)
    assert verdict["gone"] is True
    assert verdict["after_count"] == 0
    assert verdict["warnings"] == [alert_verify.STALE_PANEL_WARNING]


def test_geloescht_scheitert_solange_der_server_ihn_fuehrt() -> None:
    client = _SplitClient(server=[[111]], panel=[[]])
    verdict = _poll_deleted(client, 111)
    assert verdict["gone"] is False
    assert verdict["readable"] is True


def test_geloescht_ohne_server_urteilt_das_panel_mit_warnung() -> None:
    client = _SplitClient(server=[None], panel=[[111], [222]])
    verdict = _poll_deleted(client, 111)
    assert verdict["gone"] is True
    assert verdict["warnings"] == [alert_verify.PANEL_ONLY_WARNING]


def test_angelegt_zaehlt_der_server_auch_wenn_das_panel_ihn_nicht_zeigt() -> None:
    client = _SplitClient(server=[[1, 5]], panel=[[1]])
    verdict = _poll_created(client, {1}, {1})
    assert verdict["new_ids"] == {5}
    assert verdict["warnings"] == [alert_verify.STALE_PANEL_WARNING]


def test_angelegt_ohne_server_vorher_urteilt_das_panel_mit_warnung() -> None:
    client = _SplitClient(server=[[1, 5]], panel=[[1, 5]])
    verdict = _poll_created(client, {1}, None)
    assert verdict["new_ids"] == {5}
    assert verdict["warnings"] == [alert_verify.PANEL_ONLY_WARNING]


def test_angelegt_ohne_abweichung_bleibt_ohne_warnung() -> None:
    client = _SplitClient(server=[[1], [1, 5]], panel=[[1], [1, 5]])
    verdict = _poll_created(client, {1}, {1})
    assert verdict["new_ids"] == {5}
    assert verdict["warnings"] == []


def test_delete_klickt_nichts_wenn_der_server_den_alarm_nicht_fuehrt(monkeypatch) -> None:
    """Panel zeigt den Alarm, der Server nicht: `alert_not_on_server`,
    keine Zeile angeklickt, kein Bestätigungsklick."""
    panel_open = {"ok": True, "open": True, "active_page": "alerts"}
    tab_active = {"ok": True, "was_active": True, "now_active": True}
    client = _SplitClient(server=[[]], panel=[[111]], other=[panel_open, tab_active])

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(alert_delete, "resolve_chart_client", fake_resolver)

    result = asyncio.run(alert_delete.alert_delete_one_by_id({"alert_id": 111}))

    assert result["ok"] is False
    assert result["status"] == "alert_not_on_server"
    assert client.calls == []
    assert not any("alert-delete-button" in e for e in client.expressions)


def test_nachhinkendes_panel_beim_loeschen_bleibt_ohne_warnung() -> None:
    """Gemessen 24.09.2026: der Server meldet den Alarm vor dem Panel als
    gelöscht. Zieht das Panel im Fenster nach, ist das kein veralteter Stand."""
    client = _SplitClient(server=[[]], panel=[[111], [111], []])
    verdict = _poll_deleted(client, 111)
    assert verdict["gone"] is True
    assert verdict["warnings"] == []


def test_nachhinkendes_panel_beim_anlegen_bleibt_ohne_warnung() -> None:
    client = _SplitClient(server=[[1, 5]], panel=[[1], [1], [1, 5]])
    verdict = _poll_created(client, {1}, {1})
    assert verdict["new_ids"] == {5}
    assert verdict["warnings"] == []
