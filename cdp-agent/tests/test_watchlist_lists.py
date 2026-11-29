"""`tv_watchlist_list_all_lists` -- Panel-Öffnen-Weiterleitung, Dialog-Inventar über
die geteilten Bausteine aus `tools/watchlist_read.py`, Übersetzung in die
öffentliche Zeilenform (Symbole/Abschnitte getrennt, System-Eintrag erkennbar),
Kontraktform. Ohne echten Browser -- ob der Dialog in der echten Seite
tatsächlich zwölf Zeilen liefert, beweist erst `test_watchlist_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_lists
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
MENU_OPENED = {"ok": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_lists, "resolve_chart_client", fake_resolver)


def test_watchlist_lists_trennt_symbole_und_abschnitte_und_erkennt_system_eintrag(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},  # "Liste öffnen" geklickt
            {
                "ok": True,
                "rows": [
                    {"id": "11111111", "title": "Krypto USDT", "symbols": 210, "sections": 0, "active": True},
                    {"id": "222222222", "title": "Aktien", "symbols": 21, "sections": 2, "active": False},
                    {
                        "id": "deleted_symbols_list_id",
                        "title": "Gelöschte Symbole",
                        "symbols": 4,
                        "sections": 0,
                        "active": False,
                    },
                ],
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["count"] == 3
    rows = result["data"]["lists"]

    krypto = next(r for r in rows if r["id"] == "11111111")
    assert krypto == {
        "id": "11111111",
        "name": "Krypto USDT",
        "symbols": 210,
        "sections": 0,
        "active": True,
        "is_system": False,
    }

    aktien = next(r for r in rows if r["id"] == "222222222")
    assert aktien["symbols"] == 21
    assert aktien["sections"] == 2
    assert aktien["is_system"] is False

    system_row = next(r for r in rows if r["id"] == "deleted_symbols_list_id")
    assert system_row["is_system"] is True
    assert system_row["active"] is False


def test_watchlist_lists_belaesst_fehlende_abschnittszahl_als_none(monkeypatch) -> None:
    """Fehlt die zweite Zahl (unbelegter Fall, s. `watchlist_dialog_rows.js`),
    wird sie NICHT still als 0 geraten -- `None` bleibt sichtbar `None`."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "sections": None, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert result["ok"] is True, result
    assert result["data"]["lists"][0]["sections"] is None
    assert result["data"]["lists"][0]["symbols"] == 43


def test_watchlist_lists_leeres_inventar_ist_ok_true(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_ALREADY_OPEN, MENU_OPENED, watchlist_menu_listing(), {"ok": True}, {"ok": True, "rows": []}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert result["ok"] is True, result
    assert result["data"]["lists"] == []
    assert result["data"]["count"] == 0


def test_watchlist_lists_gibt_panel_fehlschlag_unverändert_weiter(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert result["ok"] is False
    assert result["status"] == "widgetbar_unavailable"
    assert len(client.expressions) == 1  # kein Dialog-Öffnen nach fehlgeschlagenem Panel-Öffnen


def test_watchlist_lists_meldet_dialog_öffnen_fehlschlag(monkeypatch) -> None:
    client = ScriptedClient([PANEL_ALREADY_OPEN, {"ok": False, "reason": "menu_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert result["ok"] is False
    assert result["status"] == "menu_not_found"


def test_watchlist_lists_meldet_lesefehlschlag_des_inventars(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},
            {"ok": False, "reason": "exception", "error": "kaputt"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_lists.watchlist_list_all_lists({}))

    assert result["ok"] is False
    assert result["status"] == "exception"
