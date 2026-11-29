"""`tv_watchlist_remove_all_symbols` -- Parameterprüfung, `confirm`-Verweigerungszweig
(Präzedenzfall `tv_draw_remove_all_drawings`), das optionale `name` (Zielliste --
Aktivwechsel + Rückstellung im `finally`, tatsächlich getroffene Liste im
Ergebnis) und Regel 1 (Erfolg wird über das Inventar zurückgelesen, nicht
behauptet), ohne echten Browser. Ob die injizierten JS-Bausteine
(insbesondere der echte CDP-Mausklick auf den Bestätigungsdialog) in der
echten Seite greifen, beweist erst `test_watchlist_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_clear
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
MENU_OPENED = {"ok": True}
# Ein Menue-Durchgang: oeffnen, dann die Eintraege lesen. `_click_menu_item()`
# liest sie, bevor es klickt -- die Auswahl faellt in Python, nicht im Browser.
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
CONFIRM_RECT = {"ok": True, "rect": {"left": 100.0, "top": 200.0, "width": 80.0, "height": 30.0}}
LISTS_DIALOG_OPENED = {"ok": True}  # Klick auf "Liste öffnen"

TEST_ROW = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": True}
ACTIVE_LIST_NAME_TEST_ROW = {"ok": True, "name": "zz_test_watchlist"}
ACTIVE_LIST_NAME_OTHER = {"ok": True, "name": "Krypto USDT"}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_clear, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_clear, "resolve_chart_client", fail_if_called)


# -- Parameterprüfung ----------------------------------------------------------


def test_clear_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "   ", "confirm": True}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_clear_verweigert_ohne_confirm(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist"}))

    assert result["ok"] is False
    assert result["status"] == "confirm_required"


def test_clear_verweigert_wenn_confirm_false_ist(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"confirm": False}))

    assert result["ok"] is False
    assert result["status"] == "confirm_required"


# -- mit `name`: benannte, nicht zwingend aktive Zielliste --------------------


def test_clear_watchlist_not_found(monkeypatch) -> None:
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_OTHER,  # previous_active_name in _resolve_named_list()
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_not_found"
    assert result["data"]["name"] == "zz_test_watchlist"


def test_clear_leert_aktive_liste_und_sie_bleibt_im_inventar(monkeypatch) -> None:
    """`row["active"]` ist schon True -- kein Aktivierungs-Klick nötig."""
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_TEST_ROW,  # previous_active_name -- bereits die Zielliste selbst
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [TEST_ROW]},
            # kein Aktivierungs-Klick, da schon aktiv
            ACTIVE_LIST_NAME_TEST_ROW,  # target_name -- tatsächlich getroffene Liste
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},  # before_symbols
            *MENU_ROUND,  # Kopfzeilen-Menü für "Liste löschen"
            {"ok": True},  # "Liste löschen" geklickt
            CONFIRM_RECT,
            {"ok": True, "symbols": []},  # nach dem Leeren
            PANEL_ALREADY_OPEN,  # erneuter `_open_lists_dialog()`-Aufruf fürs Inventar
            *MENU_ROUND,  # erneutes Öffnen für den Inventar-Nachweis
            {"ok": True},
            {"ok": True, "rows": [TEST_ROW]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 0
    assert result["data"]["still_in_inventory"] is True
    # Bereits aktiv -- kein Wechsel, kein zusätzlicher side_effect.
    assert result["side_effects"] == ["watchlist_geleert"]
    assert client._responses == []


def test_clear_meldet_ok_false_wenn_liste_nach_dem_leeren_nicht_mehr_im_inventar_steht(monkeypatch) -> None:
    """Wäre die Zeile weg statt nur ihr Inhalt, wäre das Löschen, nicht
    Leeren -- das Tool meldet das als Fehlschlag, nicht als Erfolg."""
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_TEST_ROW,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [TEST_ROW]},
            ACTIVE_LIST_NAME_TEST_ROW,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            *MENU_ROUND,
            {"ok": True},
            CONFIRM_RECT,
            {"ok": True, "symbols": []},
            PANEL_ALREADY_OPEN,  # erneuter `_open_lists_dialog()`-Aufruf fürs Inventar
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": []},  # Zeile verschwunden -- das wäre Löschen
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "clear_failed"


def test_clear_aktiviert_benannte_liste_und_stellt_vorherige_wieder_her(monkeypatch) -> None:
    """Gegenprobe: `name` trifft die benannte Liste,
    OHNE sie dauerhaft zur aktiven zu machen -- die vorher aktive Liste wird
    danach wiederhergestellt, als eigener, benannter side_effect."""
    target_row = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_OTHER,  # previous_active_name == "Krypto USDT"
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},  # gefunden, nicht aktiv
            {"ok": True},  # Zeilenklick aktiviert "zz_test_watchlist"
            ACTIVE_LIST_NAME_TEST_ROW,  # target_name nach dem Wechsel
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # before_symbols
            *MENU_ROUND,
            {"ok": True},  # "Liste löschen" geklickt
            CONFIRM_RECT,
            {"ok": True, "symbols": []},  # nach dem Leeren
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": [target_row]},  # weiter im Inventar
            # Rückstellung: _restore_previous_list() aktiviert "Krypto USDT" erneut
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Krypto USDT", "symbols": 5, "active": False}]},
            {"ok": True},  # Zeilenklick aktiviert "Krypto USDT" wieder
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["data"]["previous_list_restored"] is True
    assert result["side_effects"] == ["watchlist_geleert", "liste_gewechselt_und_zurückgestellt"]
    assert result["warnings"] == []
    assert client._responses == []


def test_clear_meldet_previous_list_restored_false_wenn_rueckstellung_scheitert(monkeypatch) -> None:
    """Das Leeren gelingt, die Rückstellung der vorher aktiven Liste
    scheitert -- ok:true fürs Leeren bleibt stehen, previous_list_restored
    und eine Warnung machen den Rückstellungs-Fehlschlag sichtbar."""
    target_row = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_OTHER,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "zz_test_watchlist"
            ACTIVE_LIST_NAME_TEST_ROW,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            *MENU_ROUND,
            {"ok": True},
            CONFIRM_RECT,
            {"ok": True, "symbols": []},
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": [target_row]},
            # Rückstellung: das Panel lässt sich nicht öffnen -- Aktivierung scheitert
            {"ok": False, "reason": "widgetbar_unavailable"},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["data"]["previous_list_restored"] is False
    assert len(result["warnings"]) == 1
    assert "Krypto USDT" in result["warnings"][0]


def test_clear_stellt_vorherige_liste_auch_bei_fehlschlag_wieder_her(monkeypatch) -> None:
    """Die Wiederherstellung läuft im `finally`, nicht nur bei Erfolg."""
    target_row = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_OTHER,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "zz_test_watchlist"
            ACTIVE_LIST_NAME_TEST_ROW,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            {"ok": False, "reason": "menu_container_not_found"},  # opened_menu scheitert
            # Rückstellung läuft trotzdem:
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Krypto USDT", "symbols": 5, "active": False}]},
            {"ok": True},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "menu_container_not_found"
    assert client._responses == []


# -- ohne `name`: aktive Liste, kein Wechsel -----------------------------------


def test_clear_ohne_name_trifft_die_aktive_liste_und_nennt_sie(monkeypatch) -> None:
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME_TEST_ROW,  # target_name -- kein vorheriger Aktiv-Read, kein Wechsel
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # before_symbols
            *MENU_ROUND,
            {"ok": True},  # "Liste löschen" geklickt
            CONFIRM_RECT,
            {"ok": True, "symbols": []},  # nach dem Leeren
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": [TEST_ROW]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_clear.watchlist_remove_all_symbols({"confirm": True}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["side_effects"] == ["watchlist_geleert"]
