# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_set_active_list` -- Parameterprüfung, Weiterleitung an
`_activate_list_by_name()` (`tools/watchlist_target.py`), gemessene
`previous_list`/`switched`-Meldung, `list_not_found` bei unbekannter Liste.
Ohne echten Browser. Ob der Zeilenklick auf der echten Seite wirklich
aktiviert, beweist erst `test_watchlist_set_active_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_set_active
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
MENU_OPENED = {"ok": True}
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
LISTS_DIALOG_OPENED = {"ok": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_set_active, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_set_active, "resolve_chart_client", fail_if_called)


def test_set_active_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_set_active.watchlist_set_active_list({"name": "  "}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_set_active_aktiviert_noch_nicht_aktive_liste_und_meldet_previous_list(monkeypatch) -> None:
    """Kernfall: die benannte Liste ist noch nicht aktiv -- `switched: true`,
    `previous_list` trägt die vorher (VOR dem Wechsel) gemessene aktive
    Liste. Kein Rückstellen danach: kein weiterer Zeilenklick nach dem
    einen, der "Aktien" aktiviert."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            {"ok": True, "name": "Krypto USDT"},  # previous_list, gemessen VOR dem Wechsel
            PANEL_ALREADY_OPEN,  # _ensure_panel_open() innerhalb _open_lists_dialog()
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},  # _find_row_by_name()
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_set_active.watchlist_set_active_list({"name": "Aktien"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"] == {"name": "Aktien", "previous_list": "Krypto USDT", "switched": True}
    assert result["side_effects"] == ["watchlist_aktiviert"]
    assert client._responses == []  # kein Rückstellungs-Zyklus danach


def test_set_active_bereits_aktive_liste_ist_gemessener_no_op(monkeypatch) -> None:
    """Die benannte Liste ist schon aktiv -- `switched: false`, kein
    Zeilenklick, keine Erfolgsbehauptung über einen Wechsel, der nicht
    stattfand."""
    target_row = {"id": "1", "title": "Krypto USDT", "symbols": 5, "active": True}
    client = ScriptedClient(
        [
            {"ok": True, "name": "Krypto USDT"},  # previous_list == die schon aktive Liste
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            # kein Zeilenklick -- die Liste ist schon aktiv
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_set_active.watchlist_set_active_list({"name": "Krypto USDT"}))

    assert result["ok"] is True, result
    assert result["data"] == {"name": "Krypto USDT", "previous_list": "Krypto USDT", "switched": False}
    assert result["side_effects"] == []
    assert client._responses == []


def test_set_active_unbekannte_liste_ist_list_not_found(monkeypatch) -> None:
    """Eine unbekannte Liste ist eine ehrliche Absage -- kein stiller
    Erfolg, kein Zugriff auf die aktive Liste."""
    client = ScriptedClient(
        [
            {"ok": True, "name": "Krypto USDT"},
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        watchlist_set_active.watchlist_set_active_list({"name": "NICHT_VORHANDENE_LISTE_XYZ123"})
    )

    assert result["ok"] is False
    assert result["status"] == "list_not_found"
    assert result["data"] == {"name": "NICHT_VORHANDENE_LISTE_XYZ123"}


def test_set_active_gibt_client_fehlschlag_unveraendert_weiter(monkeypatch) -> None:
    async def failing_resolver(overrides, *, config=None):
        return None, None, {"ok": False, "status": "chart_locked", "warnings": [], "side_effects": [], "data": {}}

    monkeypatch.setattr(watchlist_set_active, "resolve_chart_client", failing_resolver)

    result = asyncio.run(watchlist_set_active.watchlist_set_active_list({"name": "Aktien"}))

    assert result["ok"] is False
    assert result["status"] == "chart_locked"
