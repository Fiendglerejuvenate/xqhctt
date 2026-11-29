# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_add` -- Parameterprüfung, `symbol`-Parsing (Hausmuster, ein
Symbol oder JSON-Array, bereits geparste Liste), Kontraktform, `list_name`
im Ergebnis, das optionale `name` (Zielliste -- Aktivwechsel + Rückstellung
im `finally`) und Regel 1 (Erfolg wird zurückgelesen, nicht behauptet),
alles ohne echten Browser. Ob die injizierten JS-Bausteine in der echten
Seite greifen, beweist erst `test_watchlist_live_smoke.py`.
`tv_watchlist_remove_symbols` hat seine eigene Testdatei, `test_watchlist_remove.py`
(Vorbild: reine Modultrennung wie bei `tools/watchlist_write.py`/
`tools/watchlist_remove.py`).
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_write
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
ACTIVE_LIST_NAME = {"ok": True, "name": "Krypto USDT"}
MENU_OPENED = {"ok": True}
# Ein Menue-Durchgang im "Watchlisten"-Dialog: oeffnen, dann die Eintraege
# lesen -- innerhalb von `_open_lists_dialog()`/`_click_menu_item()`.
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
LISTS_DIALOG_OPENED = {"ok": True}  # Klick auf "Liste öffnen"


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_write, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_write, "resolve_chart_client", fail_if_called)


# -- Parameterprüfung ---------------------------------------------------------


def test_add_verlangt_symbol(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_write.watchlist_add({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_add_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT", "name": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- ohne `name`: aktive Liste, Bestandsverhalten ------------------------------


def test_add_bereits_enthaltenes_symbol_erzeugt_keinen_doppeleintrag(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["already_contained"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["added"] == []
    assert result["data"]["list_name"] == "Krypto USDT"
    assert result["side_effects"] == []
    # kein Dialog geöffnet -- schon enthalten, kein UI-Zugriff nötig
    assert len(client.expressions) == 3


def test_add_einzelnes_symbol_liefert_die_je_symbol_aufschluesselung(monkeypatch) -> None:
    """Ein einzelnes Symbol bekommt dieselbe Rückgabeform wie vormals nur
    mehrere Symbole -- added/already_contained/
    not_found/list_full, statt eines eigenen Einzelfall-Schemas."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            {"ok": True},  # Ergebniszeile geklickt (erster Versuch)
            {"ok": True, "present": False, "closed": False},  # Limit-Dialog-Check: kein Dialog
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"}, sleep=sleep))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["already_contained"] == []
    assert result["data"]["not_found"] == []
    assert result["data"]["list_full"] == []
    assert result["data"]["list_name"] == "Krypto USDT"
    assert result["side_effects"] == ["symbole_hinzugefügt"]


def test_add_stellt_den_zurueckgesetzten_suchfilter_beim_schliessen_wieder_her(monkeypatch) -> None:
    """Meldet die Eingabe, dass sie einen gemerkten Kategorie-Reiter (hier
    `futures`) auf "Alle" zuruecksetzen musste, bekommt der Schliess-Baustein
    genau diese Reiter-`id` zum Wiederherstellen -- auch wenn spaetere
    Eingaben nichts mehr zuruecksetzen."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True, "filter_reset_from": "futures"},  # tippen, Filter zurückgesetzt
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": False, "closed": False},
            {"ok": True, "filter_reset_from": None},  # zweites Symbol, Filter steht schon auf "Alle"
            {"ok": True},
            {"ok": True, "present": False, "closed": False},
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:BTCUSDT","BINANCE:ETHUSDT"]'}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is True, result
    schliessen = client.expressions[-2]
    assert 'const restoreFilter = "futures";' in schliessen


def test_add_ohne_zurueckgesetzten_filter_stellt_nichts_wieder_her(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},
            {"ok": True, "filter_reset_from": None},
            {"ok": True},
            {"ok": True, "present": False, "closed": False},
            {"ok": True},
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"}, sleep=RecordingSleep()))

    assert 'const restoreFilter = "";' in client.expressions[-2]


def test_add_unbekanntes_symbol_landet_in_not_found_und_meldet_ok_false(monkeypatch) -> None:
    """Ein unbekanntes Symbol steht danach nicht in der Liste, also ist die
    verlangte Aktion nicht eingetreten: ok=false mit `symbols_not_found`.
    Die Endzustands-Aufschlüsselung in `data` bleibt davon unberührt -- sie
    trägt den Grund, der Status fasst ihn nur zusammen."""
    no_match = {"ok": False, "reason": "no_exact_match"}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            *([no_match] * watchlist_write.ADD_RESULT_RETRY_ATTEMPTS),  # kein Treffer, alle Versuche ausgeschöpft
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": []},  # nach dem Versuch unverändert
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "XYZNOTAREALSYMBOL999"}, sleep=sleep))

    assert result["ok"] is False, result
    assert result["status"] == "symbols_not_found"
    assert result["data"]["not_found"] == ["XYZNOTAREALSYMBOL999"]
    assert result["data"]["added"] == []
    assert result["data"]["list_name"] == "Krypto USDT"


def test_add_einzelnes_symbol_bei_vollem_limit_landet_in_list_full(monkeypatch) -> None:
    """Das Eintragslimit wird auch beim Aufnehmen eines einzelnen Symbols
    gemeldet."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": True, "closed": True},  # Limit-Dialog steht, wird geschlossen
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": []},  # nichts hinzugekommen -- Liste war voll
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"}, sleep=sleep))

    # Das Symbol steht danach NICHT in der Liste -- die Warnung und `ok`
    # sagen dasselbe, statt einander zu widersprechen.
    assert result["ok"] is False, result
    assert result["status"] == "watchlist_full"
    assert result["data"]["list_full"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["added"] == []
    assert "BINANCE:BTCUSDT" in result["warnings"][-1]


def test_add_dialog_zeigt_limit_aber_symbol_kam_doch_durch_zaehlt_als_added(monkeypatch) -> None:
    """Randfall: der Klick gelingt, der Limit-Dialog-Check meldet `present:
    true` (Race zwischen Bestandssprung und Dialog-Aufbau), das Symbol taucht
    im zurückgelesenen Endzustand aber TROTZDEM auf -- der Endzustand
    entscheidet, nicht der Dialog-Rückgabewert: das Symbol gehört in added,
    nicht in list_full."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": True, "closed": True},  # Dialog meldete sich, wurde geschlossen
            {"ok": True},  # Dialog schließen (Symbol-Suche)
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # kam trotzdem durch
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": '["BINANCE:BTCUSDT"]'}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["list_full"] == []
    assert result["data"]["not_found"] == []


# -- JSON-Array: dieselbe Struktur für mehrere Symbole -------------------------


def test_add_lehnt_leeres_array_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "[]"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_add_akzeptiert_bereits_geparste_liste(monkeypatch) -> None:
    client = ScriptedClient([PANEL_ALREADY_OPEN, ACTIVE_LIST_NAME, {"ok": True, "symbols": ["BINANCE:BTCUSDT"]}])
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": ["BINANCE:BTCUSDT"]}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["already_contained"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["list_name"] == "Krypto USDT"


def test_add_json_array_liefert_dieselbe_struktur_fuer_mehrere_symbole(monkeypatch) -> None:
    """Ein unbekanntes Symbol zwischen zwei gültigen -- kein pauschaler
    Abbruch, jedes Symbol landet in genau einer Kategorie. Weil eines der
    verlangten Symbole danach fehlt, ist der Teilerfolg trotzdem `ok: false`:
    ein Aufrufer, der nur `ok` liest, darf nicht glauben, alle drei stünden
    in der Liste. Was durchkam, steht unverändert in `added`."""
    no_match = {"ok": False, "reason": "no_exact_match"}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": ["BINANCE:ETHUSDT"]},  # vorher: ETH schon drin
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen BTCUSDT
            {"ok": True},  # Ergebniszeile BTCUSDT geklickt
            {"ok": True, "present": False, "closed": False},  # Limit-Dialog-Check: kein Dialog
            {"ok": True},  # tippen XYZNOTAREAL
            *([no_match] * watchlist_write.ADD_RESULT_RETRY_ATTEMPTS),  # kein Treffer fuer XYZNOTAREAL
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": ["BINANCE:ETHUSDT", "BINANCE:BTCUSDT"]},  # XYZ landete nicht
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:ETHUSDT","BINANCE:BTCUSDT","XYZNOTAREAL"]'}, sleep=sleep
        )
    )

    assert result["ok"] is False, result
    assert result["status"] == "symbols_not_found"
    assert result["data"]["already_contained"] == ["BINANCE:ETHUSDT"]
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["not_found"] == ["XYZNOTAREAL"]
    assert result["data"]["list_full"] == []
    assert result["data"]["list_name"] == "Krypto USDT"
    assert "XYZNOTAREAL" in result["warnings"][0]


def test_add_limit_dialog_bricht_zugabeschleife_ab(monkeypatch) -> None:
    """Steht nach dem Klick auf das zweite Symbol TradingViews Eintragslimit-
    Warnung, bricht die Schleife ab -- das dritte Symbol wird gar nicht mehr
    getippt. Beide gehören in list_full, nicht in not_found; das erste, vor
    dem Limit erfolgreich hinzugefügte Symbol bleibt in added."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen BTCUSDT
            {"ok": True},  # Ergebniszeile BTCUSDT geklickt
            {"ok": True, "present": False, "closed": False},  # Limit-Dialog-Check: noch nichts
            {"ok": True},  # tippen ETHUSDT
            {"ok": True},  # Ergebniszeile ETHUSDT geklickt -- Liste jetzt voll
            {"ok": True, "present": True, "closed": True},  # Limit-Dialog steht, wird geschlossen
            # KEIN Tippen fuer SOLUSDT -- die Schleife brach ab, bevor es versucht wurde
            {"ok": True},  # Dialog schließen (Symbol-Suche)
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # nur das erste kam durch
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:BTCUSDT","BINANCE:ETHUSDT","BINANCE:SOLUSDT"]'}, sleep=sleep
        )
    )

    # Zwei der drei verlangten Symbole fehlen, alle aus derselben Ursache --
    # der Status nennt sie, weil sie eindeutig ist.
    assert result["ok"] is False, result
    assert result["status"] == "watchlist_full"
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["not_found"] == []
    assert result["data"]["list_full"] == ["BINANCE:ETHUSDT", "BINANCE:SOLUSDT"]
    assert "BINANCE:ETHUSDT" in result["warnings"][-1]
    assert "BINANCE:SOLUSDT" in result["warnings"][-1]
    # Kein weiterer Aufruf mehr fuer SOLUSDT -- exakt die gescriptete Anzahl.
    assert len(client.expressions) == 12


def test_add_zwei_ursachen_zugleich_melden_incomplete(monkeypatch) -> None:
    """Fehlt ein Symbol, weil es die Liste nicht gibt, und ein zweites, weil
    die Liste voll ist, trägt `status` nicht eine der beiden Ursachen -- das
    Feld fasst nur einen Grund, und einer von zweien wäre eine Halbwahrheit.
    Dann heißt der Status `incomplete`, und `data` trennt auf."""
    no_match = {"ok": False, "reason": "no_exact_match"}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen XYZNOTAREAL
            *([no_match] * watchlist_write.ADD_RESULT_RETRY_ATTEMPTS),  # kein Treffer -> not_found
            {"ok": True},  # tippen ETHUSDT
            {"ok": True},  # Ergebniszeile ETHUSDT geklickt
            {"ok": True, "present": True, "closed": True},  # Limit-Dialog -> list_full
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": []},  # nichts kam durch
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(
        watchlist_write.watchlist_add({"symbol": '["XYZNOTAREAL","BINANCE:ETHUSDT"]'}, sleep=sleep)
    )

    assert result["ok"] is False, result
    assert result["status"] == "incomplete"
    assert result["data"]["not_found"] == ["XYZNOTAREAL"]
    assert result["data"]["list_full"] == ["BINANCE:ETHUSDT"]
    assert result["data"]["added"] == []
    # Beide Ursachen stehen als eigene Warnung da, nicht zu einer verschmolzen.
    assert len(result["warnings"]) == 2, result["warnings"]


# -- optionales `name`: benannte, nicht zwingend aktive Zielliste -------------


def test_add_unbekannter_name_ist_ok_false_ohne_zugriff_auf_die_aktive_liste(monkeypatch) -> None:
    """Kein stiller Rückfall auf die aktive Liste -- ein unbekannter `name`
    ist ein eigener, sauberer Fehlergrund, und es wird gar nicht erst
    gearbeitet (kein Symbolsuche-Dialog geöffnet)."""
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME,  # previous_active_name in _resolve_named_list()
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT", "name": "Nicht Vorhanden"}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_not_found"
    assert result["data"]["name"] == "Nicht Vorhanden"
    joined = "".join(client.expressions)
    assert "watchlist_add_symbol_open" not in joined  # kein Griff zur aktiven Liste


def test_add_mit_name_aktiviert_zielliste_und_stellt_vorherige_wieder_her(monkeypatch) -> None:
    """Gegenprobe: `name` trifft die benannte Liste,
    OHNE sie dauerhaft zur aktiven zu machen -- die vorher aktive Liste wird
    danach wiederhergestellt, als eigener, benannter side_effect."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME,  # previous_active_name == "Krypto USDT"
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},  # Zielzeile gefunden, nicht aktiv
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            # _add_symbols() läuft jetzt auf der (jetzt aktiven) Zielliste --
            # es öffnet das Panel und liest den Listennamen selbst erneut:
            PANEL_ALREADY_OPEN,
            {"ok": True, "name": "Aktien"},
            {"ok": True, "symbols": []},  # before
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": False, "closed": False},  # kein Limit-Dialog
            {"ok": True},  # Dialog schließen
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},  # after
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

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT", "name": "Aktien"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["list_name"] == "Aktien"
    assert result["data"]["previous_list_restored"] is True
    assert result["side_effects"] == ["symbole_hinzugefügt", "liste_gewechselt_und_zurückgestellt"]
    assert result["warnings"] == []
    # Alle gescripteten Antworten wurden verbraucht -- die Rückstellungs-
    # Sequenz lief tatsächlich mit, kein vorzeitiges Ende.
    assert client._responses == []


def test_add_meldet_previous_list_restored_false_wenn_rueckstellung_scheitert(monkeypatch) -> None:
    """Die eigentliche Arbeit gelingt, aber die Rückstellung der vorher
    aktiven Liste scheitert (Panel lässt sich beim Rückstellungsversuch
    nicht öffnen) -- das Ergebnis bleibt ok:true für die Arbeit, meldet den
    Rückstellungs-Fehlschlag aber sichtbar über previous_list_restored und
    eine Warnung, statt ihn stillschweigend zu verwerfen."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            PANEL_ALREADY_OPEN,
            {"ok": True, "name": "Aktien"},
            {"ok": True, "symbols": []},
            {"ok": True},
            {"ok": True},
            {"ok": True},
            {"ok": True, "present": False, "closed": False},
            {"ok": True},
            {"ok": True, "symbols": ["BINANCE:BTCUSDT"]},
            # Rückstellung: das Panel lässt sich nicht öffnen -- Aktivierung scheitert
            {"ok": False, "reason": "widgetbar_unavailable"},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT", "name": "Aktien"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:BTCUSDT"]
    assert result["data"]["previous_list_restored"] is False
    assert len(result["warnings"]) == 1
    assert "Krypto USDT" in result["warnings"][0]


def test_add_mit_name_stellt_vorherige_liste_auch_bei_fehlschlag_wieder_her(monkeypatch) -> None:
    """Die Wiederherstellung läuft im `finally`, nicht nur bei Erfolg --
    scheitert die eigentliche Arbeit (hier: Symbolliste nach dem Hinzufügen
    nicht lesbar), aktiviert `_restore_previous_list()` die vorher aktive
    Liste trotzdem wieder."""
    target_row = {"id": "42", "title": "Aktien", "symbols": 3, "active": False}
    client = ScriptedClient(
        [
            ACTIVE_LIST_NAME,
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            LISTS_DIALOG_OPENED,
            {"ok": True, "rows": [target_row]},
            {"ok": True},  # Zeilenklick aktiviert "Aktien"
            PANEL_ALREADY_OPEN,
            {"ok": True, "name": "Aktien"},
            {"ok": True, "symbols": []},  # before
            {"ok": True},  # Dialog öffnen
            {"ok": True},  # tippen
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": False, "closed": False},
            {"ok": True},  # Dialog schließen
            {"ok": False, "reason": "fiber_not_found"},  # after -- echter Lesefehlschlag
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

    result = asyncio.run(watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT", "name": "Aktien"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "watchlist_unavailable"
    # Alle gescripteten Antworten wurden verbraucht -- die Rückstellungs-
    # Sequenz lief tatsächlich, kein vorzeitiger Abbruch des `finally`.
    assert client._responses == []


# -- Mehrfachnennung desselben Symbols im selben Aufruf -----------------------
# Befund vom 21.08.2026, live gemessen: symbol=["BINANCE:XRPUSDT",
# "BINANCE:XRPUSDT"] gegen eine Liste ohne das Symbol endete mit
# after_count == before_count und BEIDEN Vorkommen in `not_found` -- das
# Symbol war hinterher gar nicht in der Liste, obwohl derselbe Einzelaufruf
# gelingt. Ursache: die Ergebniszeile des Suchdialogs schaltet um, der zweite
# Klick auf dieselbe Zeile nahm das gerade aufgenommene Symbol wieder heraus.
# Nicht nur die Meldung war falsch, die Arbeit unterblieb.


def test_add_klickt_ein_doppelt_genanntes_symbol_nur_einmal(monkeypatch) -> None:
    """Der Kern des Fixes: EIN Klick-Zyklus statt zweier. Nachgewiesen ueber
    die Antwortliste -- waere das Symbol ein zweites Mal getippt und geklickt
    worden, liefe der ScriptedClient leer und der Test faellt."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog oeffnen
            {"ok": True},  # tippen -- GENAU EINMAL
            {"ok": True},  # Ergebniszeile geklickt
            {"ok": True, "present": False, "closed": False},  # Limit-Dialog-Check
            {"ok": True},  # Dialog schliessen
            {"ok": True, "symbols": ["BINANCE:XRPUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:XRPUSDT", "BINANCE:XRPUSDT"]'}, sleep=RecordingSleep()
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:XRPUSDT"], "genau einmal, nicht zweimal gefuehrt"
    assert result["data"]["not_found"] == []
    assert result["data"]["already_contained"] == []
    assert result["data"]["after_count"] == 1
    assert result["side_effects"] == ["symbole_hinzugefügt"]


def test_add_fasst_doppelte_zusammen_ohne_die_uebrigen_zu_verlieren(monkeypatch) -> None:
    """Gegenprobe mit gemischter Liste: das doppelt genannte Symbol wird
    zusammengefasst, die anderen bleiben in ihrer Reihenfolge erhalten."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            ACTIVE_LIST_NAME,
            {"ok": True, "symbols": []},
            {"ok": True},  # Dialog oeffnen
            # zwei Zyklen fuer zwei verschiedene Symbole, nicht drei
            {"ok": True}, {"ok": True}, {"ok": True, "present": False, "closed": False},
            {"ok": True}, {"ok": True}, {"ok": True, "present": False, "closed": False},
            {"ok": True},  # Dialog schliessen
            {"ok": True, "symbols": ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:BTCUSDT", "BINANCE:ETHUSDT", "BINANCE:BTCUSDT"]'},
            sleep=RecordingSleep(),
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["added"] == ["BINANCE:BTCUSDT", "BINANCE:ETHUSDT"]


def test_dedupe_behaelt_die_reihenfolge_des_ersten_vorkommens() -> None:
    """Die Hilfsfunktion selbst, ohne Browserumweg -- die Reihenfolge zaehlt,
    weil die Symbole in genau dieser Folge in TradingViews Dialog getippt
    werden."""
    assert watchlist_write._dedupe_preserving_order(["c", "a", "c", "b", "a"]) == ["c", "a", "b"]
    assert watchlist_write._dedupe_preserving_order([]) == []
    assert watchlist_write._dedupe_preserving_order(["x"]) == ["x"]
