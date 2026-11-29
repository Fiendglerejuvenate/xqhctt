"""`tv_watchlist_get_active_list_symbols` -- Panel-Öffnen-Weiterleitung, Fiber-Lese-Ergebnis,
"leere Liste"-Übersetzung von `tree_not_found`, Kontraktform, das optionale
`name` (Zielliste -- Aktivwechsel + Rückstellung im `finally`). Ohne echten
Browser. Ob `watchlist_tree_symbols.js` in der echten Seite eine 210er-Liste
vollständig liest, beweist erst `test_watchlist_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_get
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
ACTIVE_LIST_NAME = {"ok": True, "name": "Krypto USDT"}
MENU_OPENED = {"ok": True}
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
LISTS_DIALOG_OPENED = {"ok": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_get, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_get, "resolve_chart_client", fail_if_called)


# -- ohne `name`: aktive Liste, Bestandsverhalten ------------------------------


def test_watchlist_get_liest_symbole_und_list_name(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
            ACTIVE_LIST_NAME,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["symbols"] == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]
    assert result["data"]["count"] == 2
    assert result["data"]["list_name"] == "Krypto USDT"
    assert result["side_effects"] == []


def test_watchlist_get_leere_liste_ist_ok_true_mit_leerem_ergebnis(monkeypatch) -> None:
    """`tree_not_found` heißt "0 Symbole", kein Fehler (gemessenes
    Leer-Verhalten -- s. `watchlist_tree_symbols.js`)."""
    client = ScriptedClient([PANEL_ALREADY_OPEN, {"ok": False, "reason": "tree_not_found"}, ACTIVE_LIST_NAME])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert result["ok"] is True, result
    assert result["data"]["symbols"] == []
    assert result["data"]["count"] == 0
    assert result["data"]["list_name"] == "Krypto USDT"


def test_watchlist_get_meldet_unavailable_bei_echtem_lesefehlschlag(monkeypatch) -> None:
    """Ein Fehlschlag OHNE `tree_not_found` (z. B. `fiber_not_found`) ist ein
    echter Fehler, keine leere Liste."""
    client = ScriptedClient([PANEL_ALREADY_OPEN, {"ok": False, "reason": "fiber_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_unavailable"


def test_watchlist_get_gibt_panel_fehlschlag_unverändert_weiter(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert result["ok"] is False
    assert result["status"] == "widgetbar_unavailable"
    assert len(client.expressions) == 1  # kein Symbol-Read nach fehlgeschlagenem Panel-Öffnen


# -- optionales `name` --------------------------------------------------------


def test_watchlist_get_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({"name": "  "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_watchlist_get_unbekannter_name_ist_ok_false_ohne_zugriff_auf_die_aktive_liste(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,  # das eigene, direkte _ensure_panel_open() von watchlist_get
            ACTIVE_LIST_NAME,  # previous_active_name in _resolve_named_list()
            PANEL_ALREADY_OPEN,  # panel check innerhalb _open_lists_dialog()
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({"name": "Nicht Vorhanden"}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_not_found"
    joined = "".join(client.expressions)
    assert "watchlist_tree_symbols" not in joined  # kein Griff zur aktiven Liste


def test_watchlist_get_mit_name_aktiviert_zielliste_und_stellt_vorherige_wieder_her(monkeypatch) -> None:
    """Gegenprobe: `name` trifft die benannte Liste,
    OHNE sie dauerhaft zur aktiven zu machen."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,  # watchlist_get._ensure_panel_open()
            ACTIVE_LIST_NAME,  # previous_active_name == "Krypto USDT"
            PANEL_ALREADY_OPEN,  # innerhalb _open_lists_dialog()
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            {"ok": True, "symbols": ["NYSE:KO"]},  # gelesene Symbole der Zielliste
            {"ok": True, "name": "Aktien"},  # list_name nach dem Wechsel
            # Rückstellung:
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Krypto USDT", "symbols": 5, "active": False}]},
            {"ok": True},  # Zeilenklick aktiviert "Krypto USDT" wieder
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({"name": "Aktien"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["symbols"] == ["NYSE:KO"]
    assert result["data"]["list_name"] == "Aktien"
    assert result["data"]["previous_list_restored"] is True
    assert result["side_effects"] == ["liste_gewechselt_und_zurückgestellt"]
    assert result["warnings"] == []
    assert client._responses == []


def test_watchlist_get_meldet_previous_list_restored_false_wenn_rueckstellung_scheitert(monkeypatch) -> None:
    """Das Lesen gelingt, die Rückstellung der vorher aktiven Liste
    scheitert -- ok:true fürs Lesen bleibt stehen, previous_list_restored
    und eine Warnung machen den Rückstellungs-Fehlschlag sichtbar."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            {"ok": True, "symbols": ["NYSE:KO"]},
            {"ok": True, "name": "Aktien"},
            # Rückstellung: das Panel lässt sich nicht öffnen -- Aktivierung scheitert
            {"ok": False, "reason": "widgetbar_unavailable"},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({"name": "Aktien"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["symbols"] == ["NYSE:KO"]
    assert result["data"]["previous_list_restored"] is False
    assert len(result["warnings"]) == 1
    assert "Krypto USDT" in result["warnings"][0]


# -- Abschnittstrenner ---------------------------------------------------------


def test_watchlist_get_haelt_abschnitte_aus_symbols_heraus_und_weist_sie_getrennt_aus(monkeypatch) -> None:
    """Gemessen 03.08.2026: TradingView führt Abschnitte als Pseudo-Symbole
    ("###SECTION 1") in derselben Liste. Sie gehören nicht in `symbols` und
    nicht in `count` -- eine Liste mit 6 Symbolen und einem Abschnitt meldete
    vorher `count: 7`."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            {
                "ok": True,
                "symbols": [
                    "BINANCE:BTCUSDT",
                    "###SECTION 1",
                    "BINANCE:ETHUSDT",
                    "BINANCE:SOLUSDT",
                    "###SECTION 2",
                ],
            },
            ACTIVE_LIST_NAME,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert result["ok"] is True, result
    assert result["data"]["symbols"] == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT", "BINANCE:SOLUSDT"]
    assert result["data"]["count"] == 3
    assert result["data"]["sections"] == 2


def test_watchlist_get_meldet_sections_null_ohne_abschnitte(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_ALREADY_OPEN, {"ok": True, "symbols": ["BINANCE:BTCUSDT"]}, ACTIVE_LIST_NAME]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_get.watchlist_get_active_list_symbols({}))

    assert result["data"]["sections"] == 0
    assert result["data"]["count"] == 1
