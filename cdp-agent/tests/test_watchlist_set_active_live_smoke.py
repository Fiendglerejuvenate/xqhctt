"""Live-Smoke-Test für `tv_watchlist_set_active_list` gegen einen echten
Windows-Browser -- ausschließlich auf `zz_test_watchlist`
(`protected_test_watchlist`, s. `watchlist_state_guard.py`).

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann:
dass ein Aktivwechsel über dieses Tool tatsächlich auf der echten Oberfläche
bestehen bleibt, ohne dass irgendetwas ihn zurückstellt -- genau das können
die übrigen sechs `name`-Tools der Gruppe NICHT: sie stellen ihren eigenen
Wechsel am Ende selbst zurück. Die Fixture selbst
räumt am Ende auf (Testliste entfernen, ursprünglich aktive Liste
wiederherstellen) -- dieser Test prüft nur, was das Tool WÄHREND des Laufs
tut, nicht das Aufräumen danach.

Ein normaler Testlauf überspringt diese Datei. Manuell anstoßen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_watchlist_set_active_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

import watchlist_state_guard
from tools import watchlist_lists, watchlist_manage, watchlist_set_active

TEST_NAME = watchlist_state_guard.TEST_WATCHLIST_NAME

# Braucht eine zweite, eigene Liste -- im Free-Plan des Entwicklungskontos
# nicht anlegbar (gemessen 16.09.2026). Die Farb-Sammlungen der
# Favoriten-Faehnchen ("Rote Liste") sind keine umschaltbaren Listen.
pytestmark = [
    pytest.mark.live,
    pytest.mark.skip(
        reason=(
            "braucht eine zweite Beobachtungsliste -- im Free-Plan des Entwicklungskontos nicht "
            "anlegbar; Messung nur auf ausdrueckliche Freigabe am Produktionsprofil"
        )
    ),
]


def _active_row_title(rows: list) -> str:
    """Aktive Zeile aus einem Waechter-Schnappschuss (`_read_dialog_rows()`):
    Dialog-Zeilen fuehren den Namen unter `title`."""
    active = next(r for r in rows if r["active"])
    return active["title"]


def _active_list_name(lists: list) -> str:
    """Aktive Liste aus dem Ergebnis von `tv_watchlist_list_all_lists`: dort
    heisst dasselbe Feld `name`. Bewusst ein zweiter Helfer statt eines
    schemaneutralen `name or title` -- es sind zwei verschiedene Datenformen,
    und ein Rueckfall wuerde den Unterschied verdecken statt ihn zu zeigen."""
    active = next(r for r in lists if r["active"])
    return active["name"]


def test_live_watchlist_set_active_list_bleibt_aktiv_ohne_rueckstellung(
    protected_test_watchlist,
) -> None:
    """`tv_watchlist_new` macht `zz_test_watchlist` automatisch zur aktiven
    Liste. Von dort aus: zurück zur ursprünglich aktiven Liste wechseln
    (`switched: true`, `previous_list` == Testliste), denselben Wechsel
    wiederholen (`switched: false`, gemessener No-op), dann wieder auf die
    Testliste wechseln (`switched: true`, `previous_list` == ursprüngliche
    Liste) und über `tv_watchlist_list_all_lists` gegenprüfen, dass sie
    danach als `active: true` steht -- OHNE dass ein weiterer Aufruf sie
    zurückgestellt hätte. Eine unbekannte Liste bleibt `list_not_found`."""
    before_rows = protected_test_watchlist
    original_name = _active_row_title(before_rows)

    async def scenario() -> dict:
        new_result = await watchlist_manage.watchlist_new({"name": TEST_NAME})
        assert new_result["ok"] is True, new_result

        switch_back = await watchlist_set_active.watchlist_set_active_list({"name": original_name})
        assert switch_back["ok"] is True, switch_back
        assert switch_back["data"] == {
            "name": original_name,
            "previous_list": TEST_NAME,
            "switched": True,
        }, switch_back

        after_switch_back = await watchlist_lists.watchlist_list_all_lists({})
        assert after_switch_back["ok"] is True, after_switch_back
        assert _active_list_name(after_switch_back["data"]["lists"]) == original_name, after_switch_back

        no_op = await watchlist_set_active.watchlist_set_active_list({"name": original_name})
        assert no_op["ok"] is True, no_op
        assert no_op["data"] == {
            "name": original_name,
            "previous_list": original_name,
            "switched": False,
        }, no_op

        switch_to_test = await watchlist_set_active.watchlist_set_active_list({"name": TEST_NAME})
        assert switch_to_test["ok"] is True, switch_to_test
        assert switch_to_test["data"] == {
            "name": TEST_NAME,
            "previous_list": original_name,
            "switched": True,
        }, switch_to_test

        after_switch_to_test = await watchlist_lists.watchlist_list_all_lists({})
        assert after_switch_to_test["ok"] is True, after_switch_to_test
        assert _active_list_name(after_switch_to_test["data"]["lists"]) == TEST_NAME, after_switch_to_test

        unknown = await watchlist_set_active.watchlist_set_active_list(
            {"name": "NICHT_VORHANDENE_LISTE_XYZ123"}
        )
        assert unknown["ok"] is False, unknown
        assert unknown["status"] == "list_not_found", unknown

        return {"original_name": original_name}

    protokoll = asyncio.run(scenario())
    assert protokoll["original_name"] == original_name
