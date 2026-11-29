# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_delete_entire_list` -- Parameterprüfung, `confirm`-Verweigerungszweig
(Präzedenzfall `tv_draw_remove_all_drawings`), das optionale `name` (Zielliste -- KEIN
Aktivwechsel nötig, da die Lösch-Aktion über die Zeilen-ID wirkt), Kontraktform
und Regel 1 (Erfolg wird über das Inventar zurückgelesen, nicht behauptet),
ohne echten Browser. Ob die injizierten JS-Bausteine (insbesondere der echte
CDP-Mausklick auf den Bestätigungsdialog) in der echten Seite greifen,
beweist erst `test_watchlist_live_smoke.py`. `tv_watchlist_remove_all_symbols` hat seine
eigene Testdatei, `test_watchlist_clear.py` (Vorbild: reine Modultrennung
wie bei `tools/watchlist_delete.py`/`tools/watchlist_clear.py`).
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_delete
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
MENU_OPENED = {"ok": True}
# Ein Menue-Durchgang: oeffnen, dann die Eintraege lesen. `_click_menu_item()`
# liest sie, bevor es klickt -- die Auswahl faellt in Python, nicht im Browser.
MENU_ROUND = [MENU_OPENED, watchlist_menu_listing()]
CONFIRM_RECT = {"ok": True, "rect": {"left": 100.0, "top": 200.0, "width": 80.0, "height": 30.0}}

TEST_ROW = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_delete, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_delete, "resolve_chart_client", fail_if_called)


# -- tv_watchlist_delete_entire_list ---------------------------------------------------


def test_delete_lehnt_leeren_namen_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "  ", "confirm": True}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_delete_verweigert_ohne_confirm_und_rührt_den_browser_nicht_an(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist"}))

    assert result["ok"] is False
    assert result["status"] == "confirm_required"
    assert "confirm" in result["data"]["detail"]


def test_delete_verweigert_wenn_confirm_false_ist(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": False}))

    assert result["ok"] is False
    assert result["status"] == "confirm_required"


def test_delete_watchlist_not_found(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},  # "Liste öffnen" geklickt
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}))

    assert result["ok"] is False
    assert result["status"] == "watchlist_not_found"


def test_delete_löscht_und_liest_über_das_inventar_zurück(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},  # "Liste öffnen"
            {"ok": True, "rows": [TEST_ROW, {"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
            {"ok": True},  # remove-button-Klick (action-4) auf die Zeile
            CONFIRM_RECT,  # Rect für yes-btn
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},  # nach Bestätigung
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 1
    assert result["side_effects"] == ["watchlist_gelöscht"]
    assert len(client.calls) >= 3  # echter CDP-Mausklick (mouseMoved/Pressed/Released)
    # Erfolgsfall bleibt unverändert -- keine Zeitreihe im Ergebnis, und
    # genauso viele evaluate()-Aufrufe wie vor der Anreicherung (alle sechs
    # oben vorbereiteten Antworten wurden verbraucht, keine weitere Runde).
    assert "verify_timeline" not in result["data"]
    assert len(client.expressions) == 8, client.expressions


def test_delete_not_confirmed_traegt_zeitreihe_und_wartet_mit_frisch_geoeffnetem_dialog(monkeypatch) -> None:
    """Bleibt die Zeile über das GANZE Fenster im Inventar (Verify-Schleife
    plus Warteschleife bis zum Deckel), lautet das Ergebnis
    `delete_not_confirmed` -- nicht `delete_failed`: gemessen ist, dass die
    Wirkung nicht nachweisbar war, nicht dass sie ausblieb. Die Warteschleife
    öffnet den Dialog je Runde frisch (schließen, neu öffnen, erneut lesen)
    und macht hier ZWEI unabhängige Lesevorgänge."""
    monkeypatch.setattr(watchlist_delete, "REOPEN_FOLLOWUP_ATTEMPTS", 2)
    still_present_rows = {"ok": True, "rows": [TEST_ROW, {"id": "1", "title": "Forex", "symbols": 43, "active": False}]}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},  # "Liste öffnen"
            {"ok": True, "rows": [TEST_ROW, {"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
            {"ok": True},  # remove-button-Klick
            CONFIRM_RECT,  # Rect für yes-btn
        ]
        + [dict(still_present_rows) for _ in range(watchlist_delete.VERIFY_ATTEMPTS)]  # volle Verify-Schleife, Zeile bleibt
        + [
            # Nachbeobachtungs-Runde 1: erneutes _open_lists_dialog() + Lesen
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},  # "Liste öffnen"
            dict(still_present_rows),
            # Nachbeobachtungs-Runde 2 (Deckel erreicht, Zeile bleibt)
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            dict(still_present_rows),
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "delete_not_confirmed"
    assert result["side_effects"] == []
    assert len(result["warnings"]) == 1, result["warnings"]
    timeline = result["data"]["verify_timeline"]
    assert len(timeline) == watchlist_delete.VERIFY_ATTEMPTS + 2  # + zwei Warterunden (Deckel)
    assert all(entry["read_ok"] is True and entry["still_present"] is True for entry in timeline)
    assert [e["phase"] for e in timeline[-2:]] == ["reopened_dialog", "reopened_dialog"]
    assert timeline[0]["phase"] == "verify"
    assert "verify_elapsed_total" in result["data"]
    # Zwei Warterunden machen ZWEI unabhängige Lesevorgänge (je Runde: Panel
    # sicherstellen, Menü öffnen, Menüeinträge lesen, "Liste öffnen" klicken,
    # Zeilen lesen -- 5 evaluate()-Aufrufe je Runde), bis zum
    # monkeypatch-Deckel.
    assert len(client.expressions) == 7 + watchlist_delete.VERIFY_ATTEMPTS + 2 * 5, client.expressions
    # Sleeper wird zwischen den Verify-Runden (9x) und EINMAL zwischen den
    # beiden Warterunden aufgerufen -- nicht nach der letzten.
    assert len(sleep.calls) == (watchlist_delete.VERIFY_ATTEMPTS - 1) + 1, sleep.calls


def test_verzoegertes_verschwinden_gilt_als_erfolg_und_bricht_die_warteschleife_ab(monkeypatch) -> None:
    """Gegenfall zum obigen Test: die Zeile verschwindet erst in der DRITTEN
    Warterunde. Die Zeitreihe zeigt den Umschlag von `True` auf `False`, die
    Schleife bricht dort ab (keine weitere Runde, per Aufrufzählung belegt) --
    und das Ergebnis ist ein ERFOLG: das Löschen ist über das Inventar
    nachgewiesen, nur später als die kurze Verify-Schleife hinsah. Die
    Verzögerung bleibt als Warnung und als rohe Zeitreihe sichtbar, statt
    unter den Tisch zu fallen."""
    still_present_rows = {"ok": True, "rows": [TEST_ROW]}
    gone_rows = {"ok": True, "rows": []}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": [TEST_ROW]},
            {"ok": True},  # remove-button-Klick
            CONFIRM_RECT,
        ]
        + [dict(still_present_rows) for _ in range(watchlist_delete.VERIFY_ATTEMPTS)]
        + [
            PANEL_ALREADY_OPEN, *MENU_ROUND, {"ok": True}, dict(still_present_rows),  # Nachbeobachtung Runde 1 -- noch da
            PANEL_ALREADY_OPEN, *MENU_ROUND, {"ok": True}, dict(still_present_rows),  # Runde 2 -- noch da
            PANEL_ALREADY_OPEN, *MENU_ROUND, {"ok": True}, dict(gone_rows),  # Runde 3 -- verschwunden, Abbruch
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["side_effects"] == ["watchlist_gelöscht"]
    assert result["data"]["before_count"] == 1
    # Zählt die Zeilen aus dem Lesevorgang, in dem die Zeile weg war -- nicht
    # den veralteten Stand aus der Verify-Schleife.
    assert result["data"]["after_count"] == 0
    assert len(result["warnings"]) == 1, result["warnings"]
    timeline = result["data"]["verify_timeline"]
    waited = timeline[watchlist_delete.VERIFY_ATTEMPTS :]
    assert [e["still_present"] for e in waited] == [True, True, False]
    # Kein vierter evaluate()-Block mehr -- die Schleife bricht bei "verschwunden"
    # ab, statt bis zum Deckel weiterzulaufen.
    assert len(client.expressions) == 7 + watchlist_delete.VERIFY_ATTEMPTS + 3 * 5, client.expressions


def test_zeitreihe_haelt_fehlgeschlagene_lesezugriffe_fest(monkeypatch) -> None:
    """Ein misslungener Lesezugriff mitten in der Verify-Schleife wird als
    `read_ok: False`, `still_present: None` festgehalten -- nicht
    stillschweigend übersprungen. Ein nicht gelungener Lesevorgang zählt dabei
    NICHT als Nachweis: das Ergebnis bleibt unbestätigt."""
    monkeypatch.setattr(watchlist_delete, "REOPEN_FOLLOWUP_ATTEMPTS", 1)  # nur die Warte-Rundenzahl verkleinert, Logik unveraendert
    failed_read = {"ok": False, "reason": "exception"}  # NICHT "dialog_not_open" -- das loest den internen Poll von `_read_dialog_rows()` aus
    still_present_rows = {"ok": True, "rows": [TEST_ROW]}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            {"ok": True, "rows": [TEST_ROW]},
            {"ok": True},  # remove-button-Klick
            CONFIRM_RECT,
        ]
        + [dict(failed_read)]
        + [dict(still_present_rows) for _ in range(watchlist_delete.VERIFY_ATTEMPTS - 1)]
        + [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},
            dict(still_present_rows),
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"name": "zz_test_watchlist", "confirm": True}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "delete_not_confirmed"
    timeline = result["data"]["verify_timeline"]
    assert timeline[0]["read_ok"] is False
    assert timeline[0]["still_present"] is None


# -- optionales `name`: ohne Angabe die aktive Liste, kein Aktivwechsel ------


def test_delete_ohne_name_trifft_die_aktive_zeile(monkeypatch) -> None:
    active_row = {"id": "42", "title": "zz_test_watchlist", "symbols": 2, "active": True}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            *MENU_ROUND,
            {"ok": True},  # "Liste öffnen"
            {"ok": True, "rows": [active_row, {"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
            {"ok": True},  # remove-button-Klick (action-4) auf die aktive Zeile
            CONFIRM_RECT,
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_delete.watchlist_delete_entire_list({"confirm": True}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["side_effects"] == ["watchlist_gelöscht"]
