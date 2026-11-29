# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_new` -- Parameterprüfung, Inventar-ID-Diff (Vorbild
`layout_new._find_created_layout`) und Kontraktform, ohne echten Browser.
Ob die injizierten JS-Bausteine in der echten Seite greifen, beweist erst
`test_watchlist_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient
from watchlist_menu_fixture import watchlist_menu_listing

from tools import watchlist_manage
from tools.contract import has_contract_fields

PANEL_ALREADY_OPEN = {"ok": True, "open": True, "active_page": "watchlist"}
MENU_OPENED = {"ok": True}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(watchlist_manage, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client hätte nie aufgerufen werden dürfen")

    monkeypatch.setattr(watchlist_manage, "resolve_chart_client", fail_if_called)


def test_new_verlangt_name(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(watchlist_manage.watchlist_new({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_new_legt_liste_an_und_liest_über_das_inventar_zurück(monkeypatch) -> None:
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            # 1. Inventar VOR dem Anlegen (Menü öffnen, "Liste öffnen" klicken, Zeilen lesen)
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},  # "Liste öffnen" geklickt
            {"ok": True, "rows": [{"id": "1", "title": "Krypto USDT", "symbols": 210, "active": True}]},
            # Dialog schließen -> Escape, kein evaluate()
            # Menü öffnen für "Neue Liste erstellen"
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},  # "Neue Liste erstellen" geklickt
            {"ok": True},  # Name getippt
            # 2. Inventar NACH dem Anlegen (Verifikationsrunde) -- eigener
            # `_open_lists_dialog()`-Aufruf, stellt die Panel-Vorbedingung
            # erneut fest (immer noch offen)
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),  # Menüeinträge gelesen
            {"ok": True},
            {
                "ok": True,
                "rows": [
                    {"id": "1", "title": "Krypto USDT", "symbols": 210, "active": False},
                    {"id": "2", "title": "zz_test_watchlist", "symbols": 0, "active": True},
                ],
            },
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_manage.watchlist_new({"name": "zz_test_watchlist"}, sleep=sleep))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["name"] == "zz_test_watchlist"
    assert result["data"]["list_id"] == "2"
    assert result["side_effects"] == ["watchlist_angelegt"]


def test_new_bereits_vergebener_name_bricht_ab_ohne_etwas_anzulegen(monkeypatch) -> None:
    """Befund vom 21.08.2026: der bereits gelesene Bestand
    entscheidet, BEVOR das Menue geoeffnet wird.

    Vorher lief das Anlegen auch bei vergebenem Namen durch, und `existing`
    diente nur als nachtraegliche Erklaerung, falls die Verifikation nichts
    Neues fand. Live entstanden dadurch zwei gleichnamige Listen (IDs
    111111111 und 111111112), beide mit ok:true -- entgegen der ausdruecklichen
    Zusage der Tool-Beschreibung. Gleichnamige Listen machen anschliessend
    jedes namensadressierte Tool der Gruppe mehrdeutig.

    Nachgewiesen ueber die Anzahl der `evaluate()`-Aufrufe: nach dem Lesen des
    Bestands folgt KEIN weiterer -- kein Menue, kein Tippen, kein Enter."""
    existing_row = {"id": "1", "title": "Forex", "symbols": 43, "active": False}
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),  # Menueeintraege gelesen
            {"ok": True},  # "Liste oeffnen" geklickt
            {"ok": True, "rows": [existing_row]},  # Bestand: der Name ist vergeben
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(watchlist_manage.watchlist_new({"name": "Forex"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "name_already_exists"
    assert result["data"]["existing_id"] == "1"
    assert result["warnings"], "der Abbruchgrund muss benannt sein"
    assert result["side_effects"] == []
    # Genau die fuenf Antworten oben -- danach ist Schluss. Waere das Anlegen
    # weitergelaufen, stuenden hier die Menue- und Tipp-Aufrufe.
    assert len(client.expressions) == 5, client.expressions
    # Escape schliesst den Bestandsdialog wieder -- das gehoert zum Lesen.
    # Ein ENTER gaebe es nur beim Bestaetigen des neuen Namens; genau das
    # darf hier nicht passieren.
    tasten = [name for name, _args in client.calls if name == "Input.dispatchKeyEvent"]
    assert all("Escape" in str(args) for _n, args in client.calls), client.calls
    assert tasten, "der Bestandsdialog muss wieder geschlossen werden"


def test_new_gross_kleinschreibung_zaehlt_als_vergeben(monkeypatch) -> None:
    """Die Duplikatspruefung laeuft ueber `_find_row_by_name`, das ohne
    Ruecksicht auf Gross-/Kleinschreibung vergleicht -- sonst waeren 'Forex'
    und 'forex' zwei Listen, die im Alltag niemand auseinanderhaelt."""
    client = ScriptedClient(
        [
            PANEL_ALREADY_OPEN,
            MENU_OPENED,
            watchlist_menu_listing(),
            {"ok": True},
            {"ok": True, "rows": [{"id": "1", "title": "Forex", "symbols": 43, "active": False}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(watchlist_manage.watchlist_new({"name": "fOrEx"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "name_already_exists"
