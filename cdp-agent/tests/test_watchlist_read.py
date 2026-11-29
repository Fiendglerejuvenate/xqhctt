# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Geteilte Bausteine der Tool-Gruppe Beobachtungsliste in
`tools/watchlist_read.py` -- `_find_row_by_name()`, `_open_lists_dialog()`,
`_read_dialog_rows()`. Ohne echten Browser. `tv_watchlist_get_active_list_symbols` selbst hat
seine eigene Testdatei, `test_watchlist_get.py` (Vorbild: reine
Modultrennung wie bei `tools/watchlist_read.py`/`tools/watchlist_get.py`).
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_read

def test_find_row_by_name_case_insensitiv(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "rows": [
                    {"id": "1", "title": "Krypto USDT", "symbols": 210, "active": True},
                    {"id": "2", "title": "zz_test_watchlist", "symbols": 0, "active": False},
                ],
            }
        ]
    )

    row, rows = asyncio.run(watchlist_read._find_row_by_name(client, "ZZ_TEST_WATCHLIST"))

    assert row is not None
    assert row["id"] == "2"
    assert len(rows) == 2


def test_find_row_by_name_kein_treffer(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]}])

    row, rows = asyncio.run(watchlist_read._find_row_by_name(client, "nicht vorhanden"))

    assert row is None
    assert len(rows) == 1


# -- `_open_lists_dialog` -- stellt die Panel-Vorbedingung selbst her -------


def test_open_lists_dialog_oeffnet_panel_wenn_alarme_aktiv_sind() -> None:
    """`[data-name="watchlists-button"]` sitzt im Watchlist-Panel, nicht in
    der Kopfzeile -- stand vorher das Alarm-Panel offen, fehlt der Knopf im
    DOM. `_open_lists_dialog()` stellt die Vorbedingung deshalb selbst her,
    statt sie vorauszusetzen."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True, "active_page": "alerts"},  # vorher: Alarme aktiv
            {"ok": True},  # Klick auf den Watchlist-Reiter
            {"ok": True, "open": True, "active_page": "watchlist"},  # danach: Watchlist aktiv
            {"ok": True},  # Kopfzeilen-Menü öffnen
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},  # "Liste öffnen" geklickt
        ]
    )

    result = asyncio.run(watchlist_read._open_lists_dialog(client))

    assert result["ok"] is True
    assert len(client.expressions) == 6


def test_open_lists_dialog_meldet_panel_fehlschlag_ohne_menue_versuch() -> None:
    """Lässt sich das Panel nicht öffnen, bricht die Funktion sofort ab --
    kein Versuch, das Menü zu öffnen, und kein Retry (der würde die Lücke
    verdecken, statt sie zu melden)."""
    client = ScriptedClient([{"ok": False, "reason": "widgetbar_unavailable"}])

    result = asyncio.run(watchlist_read._open_lists_dialog(client))

    assert result == {"ok": False, "reason": "widgetbar_unavailable"}
    assert len(client.expressions) == 1  # kein Menü-Öffnen-Versuch nach Panel-Fehlschlag


def test_open_lists_dialog_ueberspringt_klick_wenn_watchlist_schon_aktiv() -> None:
    """Gegenrichtung: steht die Watchlist-Seite schon, klickt
    `_open_lists_dialog()` nicht erneut auf den Panel-Umschalter -- nur der
    Zustands-Read, dann direkt das Kopfzeilen-Menü."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True, "active_page": "watchlist"},
            {"ok": True},  # Kopfzeilen-Menü öffnen
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},  # "Liste öffnen" geklickt
        ]
    )

    result = asyncio.run(watchlist_read._open_lists_dialog(client))

    assert result["ok"] is True
    assert len(client.expressions) == 4  # kein Panel-Klick, nur Zustands-Read + Menü


# -- `_read_dialog_rows` -- Kaltstart-Poll -----------------------------------


async def _no_sleep(_seconds: float) -> None:
    return None


def test_read_dialog_rows_liefert_sofort_ohne_poll_wenn_container_schon_da() -> None:
    """Erster Lesezugriff trifft den Container direkt -- kein zweiter
    `evaluate()`-Aufruf, kein Poll-Overhead im Regelfall (warmer Dialog)."""
    client = ScriptedClient([{"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]}])

    result = asyncio.run(watchlist_read._read_dialog_rows(client, sleep=_no_sleep))

    assert result["ok"] is True
    assert len(result["rows"]) == 1
    assert len(client.expressions) == 1


def test_read_dialog_rows_pollt_bis_der_container_montiert_ist() -> None:
    """Kaltstart-Fall: der erste Lesezugriff trifft den Dialog-Container noch
    nicht (`dialog_not_open`), der zweite liest die vollständige Liste."""
    client = ScriptedClient(
        [
            {"ok": False, "reason": "dialog_not_open"},
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )

    result = asyncio.run(watchlist_read._read_dialog_rows(client, sleep=_no_sleep))

    assert result["ok"] is True
    assert len(result["rows"]) == 1
    assert len(client.expressions) == 2


def test_read_dialog_rows_leere_liste_ist_ok_true_ohne_poll() -> None:
    """Eine leere Liste (Container da, keine Zeilen) ist KEIN Kaltstart-Fall
    -- `ok:true` mit leerem `rows` kommt sofort zurück, ohne zu pollen. Das
    ist die geforderte Unterscheidung zwischen 'leerer Dialog' (montiert,
    aber ohne Watchlist) und 'noch nicht montiert' (`dialog_not_open`)."""
    client = ScriptedClient([{"ok": True, "rows": []}])

    result = asyncio.run(watchlist_read._read_dialog_rows(client, sleep=_no_sleep))

    assert result["ok"] is True
    assert result["rows"] == []
    assert len(client.expressions) == 1


def test_read_dialog_rows_andere_fehlerursache_wird_nicht_gepollt() -> None:
    """Eine Ausnahme im JS (`reason: "exception"`) ist eine feststehende
    Antwort, keine Ambiguität wie `dialog_not_open` -- kein Poll-Versuch."""
    client = ScriptedClient([{"ok": False, "reason": "exception", "error": "kaputt"}])

    result = asyncio.run(watchlist_read._read_dialog_rows(client, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["reason"] == "exception"
    assert len(client.expressions) == 1


def test_read_dialog_rows_gibt_nach_erschoepften_versuchen_ehrlich_false_zurueck(monkeypatch) -> None:
    monkeypatch.setattr(watchlist_read, "DIALOG_ROWS_POLL_ATTEMPTS", 2)
    client = ScriptedClient(
        [
            {"ok": False, "reason": "dialog_not_open"},
            {"ok": False, "reason": "dialog_not_open"},
            {"ok": False, "reason": "dialog_not_open"},
        ]
    )

    result = asyncio.run(watchlist_read._read_dialog_rows(client, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["reason"] == "dialog_not_open"
    assert len(client.expressions) == 3


# -- Abschnittstrenner: Symbole und Abschnitte trennen -------------------------
# TradingView führt Abschnitte als Pseudo-Symbole in DERSELBEN Liste
# ("###SECTION 1", gemessen 03.08.2026). Vorher wurden sie als Symbol
# weitergereicht und mitgezählt.


def test_split_tree_entries_trennt_abschnitte_von_symbolen() -> None:
    symbole, abschnitte = watchlist_read.split_tree_entries(
        [
            "BINANCE:BTCUSDT",
            "###SECTION 1",
            "BINANCE:ETHUSDT",
            "BINANCE:SOLUSDT",
            "###SECTION 2",
        ]
    )

    assert symbole == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT", "BINANCE:SOLUSDT"]
    assert abschnitte == ["###SECTION 1", "###SECTION 2"]


def test_split_tree_entries_ohne_abschnitte_laesst_alles_stehen() -> None:
    symbole, abschnitte = watchlist_read.split_tree_entries(["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"])

    assert symbole == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]
    assert abschnitte == []


def test_split_tree_entries_haelt_die_baumreihenfolge_der_symbole() -> None:
    """Die Reihenfolge der Symbole bleibt die des Baums -- ein Abschnitt
    zwischen ihnen verschiebt nichts."""
    symbole, _ = watchlist_read.split_tree_entries(
        ["###SECTION 1", "B:Z", "B:A", "###SECTION 2", "B:M"]
    )

    assert symbole == ["B:Z", "B:A", "B:M"]


def test_read_tree_symbols_liefert_nur_echte_symbole() -> None:
    client = ScriptedClient([{"ok": True, "symbols": ["###SECTION 1", "BINANCE:BTCUSDT"]}])

    symbols = asyncio.run(watchlist_read._read_tree_symbols(client))

    assert symbols == ["BINANCE:BTCUSDT"]


def test_read_tree_entries_liefert_den_baum_roh() -> None:
    """Der rohe Leser behält die Abschnitte -- darüber bleiben sie
    adressierbar (`tv_watchlist_remove_symbols`)."""
    client = ScriptedClient([{"ok": True, "symbols": ["###SECTION 1", "BINANCE:BTCUSDT"]}])

    entries = asyncio.run(watchlist_read._read_tree_entries(client))

    assert entries == ["###SECTION 1", "BINANCE:BTCUSDT"]


def test_read_tree_symbols_uebersetzt_tree_not_found_weiterhin_zu_leer() -> None:
    client = ScriptedClient([{"ok": False, "reason": "tree_not_found"}])

    assert asyncio.run(watchlist_read._read_tree_symbols(client)) == []


def test_read_tree_symbols_meldet_echten_lesefehlschlag_als_none() -> None:
    client = ScriptedClient([{"ok": False, "reason": "fiber_not_found"}])

    assert asyncio.run(watchlist_read._read_tree_symbols(client)) is None
