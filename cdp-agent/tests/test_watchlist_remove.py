# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_remove_symbols` -- Parameterprüfung, `symbol`-Parsing (ein Symbol
oder JSON-Array), Kontraktform, `list_name` im Ergebnis, das optionale
`name` (Zielliste -- Aktivwechsel + Rückstellung im `finally`) und Regel 1
(Erfolg wird zurückgelesen, nicht behauptet), alles ohne echten Browser. Ob
die injizierten JS-Bausteine in der echten Seite greifen, beweist erst
`test_watchlist_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_remove
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
ACTIVE_LIST_NAME = {"ok": True, "name": "Krypto USDT"}
MENU_OPENED = {"ok": True}
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
LISTS_DIALOG_OPENED = {"ok": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_remove, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_remove, "resolve_chart_client", fail_if_called)


def test_remove_verlangt_symbol(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_remove_einzelnes_nicht_enthaltenes_symbol_meldet_ok_false_mit_list_name(monkeypatch) -> None:
    client = ScriptedClient(
        [PANEL_ALREADY_OPEN, ACTIVE_LIST_NAME, {"ok": True, "symbols": ["BINANCE:ETHUSDT"]}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"}))

    assert result["ok"] is False
    assert result["status"] == "symbol_not_found"
    assert result["data"]["list_name"] == "Krypto USDT"
    assert len(client.expressions) == 3  # kein Klick-Versuch ins Leere


def test_remove_einzelnes_symbol_erfolgreich_nennt_list_name(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
            {"ok": True},  # Klick auf Entfernen-Icon
            {"ok": True, "symbols": ["BINANCE:ETHUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["list_name"] == "Krypto USDT"
    assert result["side_effects"] == ["symbol_entfernt"]


def test_remove_meldet_ok_false_wenn_symbol_nach_angeblichem_erfolg_noch_da_ist(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            {"ok": True},
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # unverändert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"}))

    assert result["ok"] is False
    assert result["status"] == "remove_failed"


def test_remove_mehrere_symbole_ruft_js_pro_symbol_einzeln_auf(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT", "BINANCE:XRPUSDT"]},
            {"ok": True},  # Zyklus 1 -- BTCUSDT
            {"ok": True},  # Zyklus 2 -- ETHUSDT
            {"ok": True, "symbols": ["BINANCE:XRPUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        watchlist_remove.watchlist_remove_symbols({"symbol": '["BINANCE:BTCUSDT","BINANCE:ETHUSDT"]'})
    )

    assert result["ok"] is True, result
    assert result["data"]["removed"] == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]

    # Kein gemeinsamer Batch-Aufruf: pro Symbol ein eigener Zyklus, jeder mit
    # genau einem Symbol im gerenderten Ausdruck (keine Array-Batch-Auswahl).
    remove_calls = [e for e in client.expressions if "removeSelectedSymbols" in e]
    assert len(remove_calls) == 2
    assert "BINANCE:BTCUSDT" in remove_calls[0] and "BINANCE:ETHUSDT" not in remove_calls[0]
    assert "BINANCE:ETHUSDT" in remove_calls[1] and "BINANCE:BTCUSDT" not in remove_calls[1]


def test_remove_verwendet_fiber_weg_statt_dom_klick(monkeypatch) -> None:
    """Der neue Weg fragt nie eine gerenderte Zeile ab -- kein
    `removeButton-`-Selektor, kein `symbol_not_rendered` mehr möglich."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            {"ok": True},
            {"ok": True, "symbols": []},
        ]
    )
    _patch_resolver(monkeypatch, client)

    asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"}))

    remove_call = next(e for e in client.expressions if "removeSelectedSymbols" in e)
    assert "updateWidget" in remove_call
    assert "removeButton-" not in remove_call
    assert "symbol_not_rendered" not in remove_call


def test_remove_mehrere_symbole_über_json_array_nennt_list_name(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
            {"ok": True},  # Klick BTCUSDT
            {"ok": True, "symbols": ["BINANCE:ETHUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": '["BINANCE:BTCUSDT","BINANCE:XYZNOTREAL"]'}))

    assert result["ok"] is True, result
    assert result["data"]["removed"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["not_contained"] == ["BINANCE:XYZNOTREAL"]
    assert result["data"]["list_name"] == "Krypto USDT"


# -- optionales `name`: benannte, nicht zwingend aktive Zielliste -------------


def test_remove_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT", "name": "  "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_remove_unbekannter_name_ist_ok_false_ohne_zugriff_auf_die_aktive_liste(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,  # watchlist_remove eigenes _ensure_panel_open()
            ACTIVE_LIST_NAME,  # previous_active_name in _resolve_named_list()
            PANEL_ALREADY_OPEN,  # panel check innerhalb _open_lists_dialog()
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT", "name": "Nicht Vorhanden"}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_not_found"
    joined = "".join(client.expressions)
    assert "removeSelectedSymbols" not in joined  # kein Griff zur aktiven Liste


def test_remove_mit_name_aktiviert_zielliste_und_stellt_vorherige_wieder_her(monkeypatch) -> None:
    """Gegenprobe: `name` trifft die benannte Liste,
    OHNE sie dauerhaft zur aktiven zu machen."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,  # watchlist_remove eigenes _ensure_panel_open()
            ACTIVE_LIST_NAME,  # previous_active_name == "Krypto USDT"
            PANEL_ALREADY_OPEN,  # innerhalb _open_lists_dialog()
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            {"ok": True, "name": "Aktien"},  # list_name der Zielliste
            {"ok": True, "symbols": ["NYSE:KO"]},  # before
            {"ok": True},  # Klick auf Entfernen-Icon
            {"ok": True, "symbols": []},  # after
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

    result = asyncio.run(
        watchlist_remove.watchlist_remove_symbols({"symbol": "NYSE:KO", "name": "Aktien"}, sleep=sleep)
    )

    assert result["ok"] is True, result
    assert result["data"]["symbol"] == "NYSE:KO"
    assert result["data"]["list_name"] == "Aktien"
    assert result["data"]["previous_list_restored"] is True
    assert result["side_effects"] == ["symbol_entfernt", "liste_gewechselt_und_zurückgestellt"]
    assert result["warnings"] == []
    assert client._responses == []


def test_remove_meldet_previous_list_restored_false_wenn_rueckstellung_scheitert(monkeypatch) -> None:
    """Die eigentliche Arbeit gelingt, die Rückstellung der vorher aktiven
    Liste scheitert -- ok:true für das Entfernen bleibt stehen,
    previous_list_restored und eine Warnung machen den Rückstellungs-
    Fehlschlag sichtbar."""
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
            {"ok": True, "name": "Aktien"},
            {"ok": True, "symbols": ["NYSE:KO"]},
            {"ok": True},  # Klick auf Entfernen-Icon
            {"ok": True, "symbols": []},
            # Rückstellung: das Panel lässt sich nicht öffnen -- Aktivierung scheitert
            {"ok": False, "reason": "widgetbar_unavailable"},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        watchlist_remove.watchlist_remove_symbols({"symbol": "NYSE:KO", "name": "Aktien"}, sleep=sleep)
    )

    assert result["ok"] is True, result
    assert result["data"]["symbol"] == "NYSE:KO"
    assert result["data"]["previous_list_restored"] is False
    assert len(result["warnings"]) == 1
    assert "Krypto USDT" in result["warnings"][0]


def test_remove_mit_name_stellt_vorherige_liste_auch_bei_fehlschlag_wieder_her(monkeypatch) -> None:
    """Die Wiederherstellung läuft im `finally`, nicht nur bei Erfolg."""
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
            {"ok": True, "name": "Aktien"},
            {"ok": False, "reason": "fiber_not_found"},  # before -- echter Lesefehlschlag
            # Rückstellung läuft trotzdem:
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Krypto USDT", "symbols": 5, "active": False}]},
            {"ok": True},  # Zeilenklick aktiviert "Krypto USDT" wieder
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        watchlist_remove.watchlist_remove_symbols({"symbol": "NYSE:KO", "name": "Aktien"}, sleep=sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "watchlist_unavailable"
    assert client._responses == []


# -- Abschnittstrenner ---------------------------------------------------------


def test_remove_zaehlt_abschnitte_nicht_als_symbole(monkeypatch) -> None:
    """`before_count`/`after_count` zählen echte Symbole. Eine Liste mit zwei
    Symbolen und einem Abschnitt meldete vorher 3 statt 2 (gemessen
    03.08.2026)."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["###SECTION 1", "BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
            {"ok": True},
            {"ok": True, "symbols": ["###SECTION 1", "BINANCE:ETHUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"}))

    assert result["ok"] is True, result
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 1


def test_remove_kann_einen_abschnitt_entfernen(monkeypatch) -> None:
    """Gemessen 03.08.2026: `removeSelectedSymbols` nimmt "###SECTION 1" wie
    ein Symbol. Die Enthaltensein-Prüfung läuft deshalb gegen die ROHE
    Baumliste -- sonst meldete das Tool `symbol_not_found` für einen Eintrag,
    den TradingView selbst adressierbar hält. Beide Zahlen bleiben dabei
    gleich: es wurde kein Symbol entfernt."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["###SECTION 1", "BINANCE:BTCUSDT"]},
            {"ok": True},
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_remove.watchlist_remove_symbols({"symbol": "###SECTION 1"}))

    assert result["ok"] is True, result
    assert result["data"]["symbol"] == "###SECTION 1"
    assert result["data"]["before_count"] == 1
    assert result["data"]["after_count"] == 1
