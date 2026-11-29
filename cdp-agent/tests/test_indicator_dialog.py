# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tools/indicator_dialog.py` -- Herkunfts-Klassifikation und Stabilitaets-
Poller ohne echten Browser. Ob die injizierten JS-Bausteine in
der echten Seite greifen, beweist erst `test_indicator_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import indicator_dialog as dialog


# -- classify_source ------------------------------------------------------------


def test_classify_source_erkennt_alle_gemessenen_praefixe() -> None:
    assert dialog.classify_source("STD;RSI") == "built_in"
    assert dialog.classify_source("PUB;88889999aaaabbbbccccddddeeeeffff") == "community"
    assert dialog.classify_source("USER;00001111222233334444555566667777") == "saved_script"
    assert dialog.classify_source("Volume@tv-basicstudies") == "built_in"
    assert dialog.classify_source("etwas_unbekanntes") == "unknown"
    assert dialog.classify_source(None) == "unknown"
    assert dialog.classify_source("") == "unknown"


# -- search_dialog: Stabilitaets-Poller ------------------------------------------


def test_search_dialog_bestaetigt_kandidaten_und_liefert_treffer(monkeypatch) -> None:
    two_hits = {"ok": True, "count": 2, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}, {"id": "PUB;abc", "title": "RSI Candles"}]}
    client = ScriptedClient(
        [
            {"ok": True},  # type_query
            two_hits,  # Runde 1
            two_hits,  # Runde 2 -- 2x stabil, gilt als Kandidat
            two_hits,  # Bestaetigungs-Lesung nach SEARCH_CONFIRM_DELAY -- deckungsgleich
        ]
    )
    sleep = RecordingSleep()

    result = asyncio.run(dialog.search_dialog(client, "RSI", sleep=sleep))

    assert result["ok"] is True
    assert result["count"] == 2
    assert len(result["items"]) == 2
    # Eine Pause zwischen Runde 1/2, eine weitere fuer die Bestaetigung.
    assert sleep.calls == [dialog.SEARCH_POLL_INTERVAL, dialog.SEARCH_CONFIRM_DELAY]


def test_search_dialog_meldet_typfehlschlag_erst_nach_retries(monkeypatch) -> None:
    """Ein einzelner Tipp-Fehlschlag gibt nicht sofort auf (gemessen: React
    kann das Suchfeld unter Last erst kurz nach dem 'clicked'-Rueckwert
    mounten) -- erst nach `TYPE_RETRY_ATTEMPTS` erfolglosen Versuchen wird
    aufgegeben."""
    client = ScriptedClient([{"ok": False, "reason": "dialog_not_open"}] * dialog.TYPE_RETRY_ATTEMPTS)
    sleep = RecordingSleep()

    result = asyncio.run(dialog.search_dialog(client, "RSI", sleep=sleep))

    assert result == {"ok": False, "reason": "dialog_not_open"}
    assert len(client.expressions) == dialog.TYPE_RETRY_ATTEMPTS
    assert len(sleep.calls) == dialog.TYPE_RETRY_ATTEMPTS - 1


def test_search_dialog_uebersteht_einen_einzelnen_verfruehten_tippfehlschlag(monkeypatch) -> None:
    """Der zweite Versuch klappt -- kein Fehlschlag, ganz normales Ergebnis."""
    hit = {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]}
    client = ScriptedClient(
        [
            {"ok": False, "reason": "search_input_not_found"},  # 1. Tipp-Versuch: Rennen verloren
            {"ok": True},  # 2. Tipp-Versuch: klappt
            hit,
            hit,
            hit,  # Bestaetigung
        ]
    )
    sleep = RecordingSleep()

    result = asyncio.run(dialog.search_dialog(client, "RSI", sleep=sleep))

    assert result["ok"] is True
    assert result["count"] == 1
    assert len(client.expressions) == 5  # 2 Tipp-Versuche + 2 Reads + 1 Bestaetigung


def test_search_dialog_verwirft_verfruehten_kandidaten_nach_bestaetigungskorrektur() -> None:
    """Gemessen (22.07.2026): TradingViews Community-Suche kann einen bereits
    2x stabilen Zwischenstand (hier 7 Treffer, nur die eingebauten/lokalen)
    nach der Bestaetigungspause noch auf den vollstaendigen Satz (32) korrigieren
    -- der Poller darf den verfruehten Kandidaten NICHT zurueckgeben."""
    partial = {"ok": True, "count": 7, "items": []}
    full = {"ok": True, "count": 32, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]}
    client = ScriptedClient(
        [
            {"ok": True},  # type_query
            partial,  # Runde 1
            partial,  # Runde 2 -- 2x stabil bei 7, gilt als Kandidat
            full,  # Bestaetigung weicht ab -- echte Korrektur
            full,  # naechste Runde: 1x bei 32 (stable_count auf 1 zurueckgesetzt)
            full,  # 2x stabil bei 32 -- neuer Kandidat
            full,  # Bestaetigung deckt sich diesmal
        ]
    )
    sleep = RecordingSleep()

    result = asyncio.run(dialog.search_dialog(client, "RSI", sleep=sleep))

    assert result["ok"] is True
    assert result["count"] == 32  # nicht der verfruehte Zwischenstand 7


def test_search_dialog_leeres_ergebnis_ist_stabil_kein_fehler() -> None:
    client = ScriptedClient(
        [
            {"ok": True},
            {"ok": True, "count": 0, "items": []},
            {"ok": True, "count": 0, "items": []},
            {"ok": True, "count": 0, "items": []},
        ]
    )
    result = asyncio.run(dialog.search_dialog(client, "zzzznopexyz", sleep=RecordingSleep()))

    assert result["ok"] is True
    assert result["count"] == 0
    assert result["items"] == []


def test_search_dialog_gibt_bei_dauerhaft_geschlossenem_dialog_letzten_snapshot_zurueck() -> None:
    """Der Dialog verschwindet waehrend der Suche (z. B. extern geschlossen) --
    kein einziger Read meldet ok:True, der Poller muss dennoch terminieren
    (kein Endlos-Warten) und den letzten Fehlschnappschuss liefern."""
    rounds = max(1, int(dialog.SEARCH_POLL_TIMEOUT / dialog.SEARCH_POLL_INTERVAL) + 1)
    responses = [{"ok": True}] + [{"ok": False, "reason": "dialog_not_open"}] * rounds
    client = ScriptedClient(responses)
    sleep = RecordingSleep()

    result = asyncio.run(dialog.search_dialog(client, "RSI", sleep=sleep))

    assert result == {"ok": False, "reason": "dialog_not_open"}
    assert len(sleep.calls) == rounds - 1


# -- close_dialog: echter Escape-Tastendruck ueber die CDP-Input-Domain ---------


def test_close_dialog_sendet_echten_escape_tastendruck_und_bestaetigt_schliessen() -> None:
    """Kein synthetisches KeyboardEvent (gemessen wirkungslos) -- `close_dialog`
    muss ueber `client.call()` gehen (`cdp.keyboard.press_escape`), nicht ueber
    `client.evaluate()` mit einem dispatchten Event."""
    client = ScriptedClient([{"ok": False, "reason": "dialog_not_open"}])

    result = asyncio.run(dialog.close_dialog(client))

    assert result == {"ok": True, "closed": True}
    assert client.calls == [
        ("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27, "nativeVirtualKeyCode": 27}),
        ("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27, "nativeVirtualKeyCode": 27}),
    ]


def test_close_dialog_meldet_noch_offen_wenn_dialog_bestehen_bleibt() -> None:
    client = ScriptedClient([{"ok": True, "count": 0, "items": []}])

    result = asyncio.run(dialog.close_dialog(client))

    assert result == {"ok": True, "closed": False}


def test_close_dialog_wirft_nie_auch_wenn_call_fehlschlaegt() -> None:
    class ExplodingCallClient(ScriptedClient):
        async def call(self, method, params=None, **kwargs):  # noqa: D401
            raise RuntimeError("Input-Domain nicht erreichbar")

    client = ExplodingCallClient([{"ok": False, "reason": "dialog_not_open"}])

    result = asyncio.run(dialog.close_dialog(client))

    assert result == {"ok": True, "closed": True}
