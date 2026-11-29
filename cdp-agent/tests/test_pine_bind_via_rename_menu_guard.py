# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Mock-Test für die Bindungspruefung in `_bind_via_rename_menu()`
(`test_pine_live_smoke.py`) -- reine Kontrollfluss-Logik, kein echter
Browser. Der Helfer wird von vier Live-Testdateien als Testaufbau benutzt und
wirkte bislang unabhaengig vom aktuellen Bindungszustand: bei einer bereits an
ein ECHTES Cloud-Skript gebundenen Session hat der Menuepunkt "Umbenennen..."
dieses Skript umbenannt statt ein neues anzulegen -- exakt der real
eingetretene Fall (Session an ein fremdes Skript gebunden, Zielname traegt
das Testpraefix). Dieser Test belegt, dass die Bindungspruefung VOR jedem
Klick greift und kein einziger Klick stattfindet, wenn die Session bereits
gebunden ist.

`pine_common.get_binding_state_stable()` selbst gepollt zu skripten braeuchte
bis zu 20 aufeinanderfolgende Antworten (asymmetrische Pollstrategie, s.
dortiger Docstring) -- hier stattdessen direkt gepatcht, weil dieser Test
`_bind_via_rename_menu()`s eigene Reaktion auf ein bereits fertiges
Bindungsergebnis prueft, nicht das Poll-Verhalten von
`get_binding_state_stable()` selbst."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

import test_pine_live_smoke as smoke


async def _no_sleep(_seconds: float) -> None:
    return None


def test_verweigert_bei_bereits_gebundener_session_ohne_jeden_klick(monkeypatch) -> None:
    """Der real eingetretene Fall: die Session ist an ein fremdes, bereits
    gespeichertes Cloud-Skript gebunden, das Ziel traegt einen
    `zz_test_`-Namen. `ScriptedClient` bekommt KEINE einzige Antwort
    vorbereitet -- jeder `evaluate()`-Aufruf waere ein tatsaechlicher Klick
    und liesse den Test mit einem `AssertionError` scheitern."""

    async def fake_binding_state_stable(_client, *, sleep=None):
        return {
            "ok": True,
            "bound": True,
            "script_id": "USER;echtesskript123",
            "script_name": "Echtes Nutzerskript",
            "script_title": "Echtes Nutzerskript",
        }

    monkeypatch.setattr(smoke.pine_common, "get_binding_state_stable", fake_binding_state_stable)
    client = ScriptedClient([])

    result = asyncio.run(smoke._bind_via_rename_menu(client, "zz_test_irgendwas", sleep=_no_sleep))

    assert result["ok"] is False
    assert result["reason"] == "refuses_to_rename_bound_session"
    assert result["bound_script_id"] == "USER;echtesskript123"
    assert result["bound_script_name"] == "Echtes Nutzerskript"
    assert client.expressions == []  # kein einziger Klick, kein einziges evaluate()


def test_verweigert_bei_nicht_lesbarem_bindungszustand(monkeypatch) -> None:
    """Ein Lesefehler ist ebenfalls ein Abbruch, kein stilles Weitermachen
    (im Zweifel scheitern statt raten)."""

    async def fake_binding_state_stable(_client, *, sleep=None):
        return {"ok": False, "reason": "facade_not_found"}

    monkeypatch.setattr(smoke.pine_common, "get_binding_state_stable", fake_binding_state_stable)
    client = ScriptedClient([])

    result = asyncio.run(smoke._bind_via_rename_menu(client, "zz_test_irgendwas", sleep=_no_sleep))

    assert result["ok"] is False
    assert result["reason"] == "binding_state_check_failed"
    assert client.expressions == []


def test_laesst_ungebundene_session_unveraendert_durch(monkeypatch) -> None:
    """Gegenrichtung: eine echt ungebundene Session wird von der neuen
    Pruefung nicht blockiert -- ohne diesen Beleg wuerde auch eine "verweigert
    immer"-Fehlfassung diesen Wächter bestehen. Der weitere Ablauf (Menue
    oeffnen, Umbenennen-Eintrag klicken, ...) ist bereits Gegenstand der
    bestehenden Live-Tests; hier nur so weit geskriptet, dass der Aufruf
    sauber durchlaeuft."""

    async def fake_binding_state_stable(_client, *, sleep=None):
        return {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}

    monkeypatch.setattr(smoke.pine_common, "get_binding_state_stable", fake_binding_state_stable)
    client = ScriptedClient(
        [
            {"ok": True, "count": 0},  # _MENU_ITEM_COUNT_EXPRESSION
            {"ok": True},  # _OPEN_TITLE_MENU_EXPRESSION
            {"ok": False, "reason": "rename_item_not_found"},  # _CLICK_RENAME_MENU_ITEM_EXPRESSION
        ]
    )

    result = asyncio.run(smoke._bind_via_rename_menu(client, "zz_test_irgendwas", sleep=_no_sleep))

    # Kein Abbruch durch die neue Pruefung -- der Ablauf lief bis zum
    # naechsten geskripteten Schritt weiter (hier: Menuepunkt nicht
    # gefunden, unabhaengig von der Bindungspruefung).
    assert result["ok"] is False
    assert result["reason"] == "rename_item_not_found"
