# free signals: https://194-242-56-10.sslip.io/m/gh
"""Mock-Tests für `watchlist_state_guard.py` -- reine Python-Kontrollfluss-
Logik der Live-Zustandsschutz-Fixture, ohne echten Browser: dass ein
Lesefehlschlag in `_restore_active_list()` sichtbar zurückgemeldet wird
(statt still verschluckt), und dass die Wiederherstellung des Aktiv-Zeigers
läuft, auch wenn der Fixture-Aufbau selbst mit `pytest.skip()` abbricht --
sie hängt nicht mehr am `yield`. Die JS-Selektoren selbst deckt
ausschließlich `test_watchlist_live_smoke.py` ab (Live-Voraussetzung, s.
dortiger Docstring)."""

from __future__ import annotations

import asyncio

import pytest

import watchlist_state_guard as wsg


class _FakeClient:
    """Nimmt `evaluate()`-Aufrufe entgegen -- die eigentlichen Rückgaben
    kommen über gepatchte `watchlist_read`-Bausteine, nicht über den Client
    selbst."""

    async def evaluate(self, _expression: str, **_kwargs) -> dict:
        return {"ok": True}


def _patch_dialog(monkeypatch, *, open_ok: bool = True, rows_result: dict | None = None) -> None:
    async def _open(_client, **_kwargs) -> dict:
        return {"ok": open_ok}

    async def _rows(_client, **_kwargs) -> dict:
        return rows_result

    async def _close(_client) -> None:
        return None

    monkeypatch.setattr(wsg.watchlist_read, "_open_lists_dialog", _open)
    monkeypatch.setattr(wsg.watchlist_read, "_read_dialog_rows", _rows)
    monkeypatch.setattr(wsg.watchlist_read, "_close_lists_dialog", _close)


# -- `other_lists()`: System-Eintrag zaehlt nicht als fremde Nutzerliste ----


def test_other_lists_schliesst_testliste_und_system_eintrag_aus() -> None:
    """Der System-Eintrag "Gelöschte Symbole" wächst durch jedes entfernte
    Symbol von selbst -- er gehört deshalb NICHT zur Bezugsgröße des
    Unversehrtheits-Vergleichs, sonst würde jeder Test, der ein neues Symbol
    entfernt, eine echte fremde Liste fälschlich verdächtigen."""
    rows = [
        {"id": "krypto", "title": "Krypto USDT", "symbols": 210, "active": True},
        {"id": "tl", "title": wsg.TEST_WATCHLIST_NAME, "symbols": 5, "active": False},
        {"id": "deleted_symbols_list_id", "title": "Gelöschte Symbole", "symbols": 12, "active": False},
    ]

    result = wsg.other_lists(rows)

    assert result == [{"id": "krypto", "title": "Krypto USDT", "symbols": 210, "active": True}]


# -- `_restore_active_list`: Fehlschlag jetzt sichtbar statt stillem Absprung --


def test_restore_active_list_reports_read_failure_visibly(monkeypatch) -> None:
    """Ein Lesefehlschlag lieferte früher `None` zurück -- nicht von einem
    Erfolg unterscheidbar. Jetzt liefert er ein Dict mit `ok: False` und
    Grund, den der Aufrufer auswerten kann."""
    _patch_dialog(monkeypatch, open_ok=True, rows_result={"ok": False, "reason": "simulated"})
    result = asyncio.run(wsg._restore_active_list(_FakeClient(), "some_id"))
    assert result == {
        "ok": False,
        "reason": "rows_unreadable",
        "detail": {"ok": False, "reason": "simulated"},
    }


def test_restore_active_list_reports_dialog_open_failure_visibly(monkeypatch) -> None:
    _patch_dialog(monkeypatch, open_ok=False)
    result = asyncio.run(wsg._restore_active_list(_FakeClient(), "some_id"))
    assert result["ok"] is False
    assert result["reason"] == "dialog_open_failed"


def test_restore_active_list_noop_ok_when_already_active(monkeypatch) -> None:
    """War die Zielliste schon aktiv, wird gar nicht geklickt -- eigener
    Grund `already_active`, nicht derselbe wie nach einem wirksamen Klick
    (`restored`): der Grund ist die einzige Spur, die im Fehlerfall bleibt."""
    rows = [{"id": "abc", "title": "Krypto USDT", "symbols": 1, "active": True}]
    _patch_dialog(monkeypatch, open_ok=True, rows_result={"ok": True, "rows": rows})
    clicked: dict = {}

    class _NoClickClient(_FakeClient):
        async def evaluate(self, expression: str, **_kwargs) -> dict:
            clicked["expression"] = expression
            return {"ok": True}

    result = asyncio.run(wsg._restore_active_list(_NoClickClient(), "abc"))
    assert result == {"ok": True, "reason": "already_active"}
    assert clicked == {}  # kein Klick ausgeloest


def test_restore_active_list_reports_target_missing(monkeypatch) -> None:
    rows = [{"id": "abc", "title": "Krypto USDT", "symbols": 1, "active": True}]
    _patch_dialog(monkeypatch, open_ok=True, rows_result={"ok": True, "rows": rows})
    result = asyncio.run(wsg._restore_active_list(_FakeClient(), "not_there"))
    assert result == {"ok": False, "reason": "target_missing", "detail": "not_there"}


def test_restore_active_list_no_target_is_ok_noop() -> None:
    result = asyncio.run(wsg._restore_active_list(_FakeClient(), None))
    assert result == {"ok": True, "reason": "no_target"}


def test_restore_active_list_reports_restored_when_readback_confirms_effect(monkeypatch) -> None:
    """Ein `ok: true` vom Zeilenklick allein reicht nicht als Nachweis --
    die Funktion liest danach den Kopfzeilen-Titel zurück und wertet DEN
    aus. Hier: erst nach zwei Polls zeigt der Titel den Zielnamen, das
    simulierte Verzögerungspolster. Sleep injizierbar, kein echtes
    `asyncio.sleep`."""
    rows = [
        {"id": "abc", "title": "Krypto USDT", "symbols": 1, "active": False},
        {"id": "xyz", "title": "Testliste", "symbols": 0, "active": True},
    ]
    _patch_dialog(monkeypatch, open_ok=True, rows_result={"ok": True, "rows": rows})
    clicked: dict = {}
    read_calls = {"n": 0}

    class _ClickClient(_FakeClient):
        async def evaluate(self, expression: str, **_kwargs) -> dict:
            clicked["expression"] = expression
            return {"ok": True}

    async def _delayed_name(_client) -> str:
        read_calls["n"] += 1
        return "Testliste" if read_calls["n"] < 3 else "Krypto USDT"

    sleeps: list[float] = []

    async def _recording_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(wsg.watchlist_read, "_read_active_list_name", _delayed_name)

    result = asyncio.run(wsg._restore_active_list(_ClickClient(), "abc", sleep=_recording_sleep))
    assert result == {"ok": True, "reason": "restored"}
    assert "expression" in clicked
    assert read_calls["n"] == 3
    assert sleeps == [wsg.ACTIVE_LIST_VERIFY_INTERVAL, wsg.ACTIVE_LIST_VERIFY_INTERVAL]


def test_restore_active_list_reports_click_without_effect(monkeypatch) -> None:
    """Zweite Richtung, ohne die der Nachweis wertlos wäre: der Klick meldet
    `ok: true`, der Kopfzeilen-Titel zeigt aber über das gesamte Poll-Fenster
    weiter die falsche Liste -- `ok: False` mit `click_without_effect`,
    nicht `ok: True`."""
    rows = [
        {"id": "abc", "title": "Krypto USDT", "symbols": 1, "active": False},
        {"id": "xyz", "title": "Testliste", "symbols": 0, "active": True},
    ]
    _patch_dialog(monkeypatch, open_ok=True, rows_result={"ok": True, "rows": rows})

    class _ClickClient(_FakeClient):
        async def evaluate(self, _expression: str, **_kwargs) -> dict:
            return {"ok": True}

    async def _stuck_name(_client) -> str:
        return "Testliste"  # bleibt die falsche Liste, ueber alle Polls hinweg

    sleeps: list[float] = []

    async def _recording_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(wsg.watchlist_read, "_read_active_list_name", _stuck_name)

    result = asyncio.run(wsg._restore_active_list(_ClickClient(), "abc", sleep=_recording_sleep))
    assert result == {
        "ok": False,
        "reason": "click_without_effect",
        "detail": {"expected": "Krypto USDT", "observed": "Testliste"},
    }
    assert len(sleeps) == wsg.ACTIVE_LIST_VERIFY_ATTEMPTS - 1


# -- Fixture: Wiederherstellung hängt nicht mehr am `yield` ------------------


def test_fixture_skips_without_teardown_when_inventory_unreadable(monkeypatch) -> None:
    """Bricht der Aufbau ab, weil das Vorher-Inventar gar nicht lesbar ist,
    gibt es keinen bekannten Zielzustand -- unverändert gegenüber vorher:
    kein Teardown-Versuch, da nichts zum Wiederherstellen bekannt ist."""

    async def _fake_snapshot_cycle():
        return None

    calls: list = []

    async def _fake_teardown_cycle(*args, **kwargs):
        calls.append((args, kwargs))
        return {"after_rows": [], "restore": {"ok": True, "reason": "no_target"}}

    monkeypatch.setattr(wsg, "_snapshot_cycle", _fake_snapshot_cycle)
    monkeypatch.setattr(wsg, "_teardown_cycle", _fake_teardown_cycle)

    gen = wsg.protected_test_watchlist.__wrapped__()
    with pytest.raises(pytest.skip.Exception):
        next(gen)
    assert calls == []


def test_fixture_attempts_restore_even_when_build_skips_on_preexisting_test_list(monkeypatch) -> None:
    """Bricht der Aufbau ab, weil `zz_test_watchlist` schon VOR diesem
    Testlauf im Inventar stand, läuft die Wiederherstellung des Aktiv-
    Zeigers trotzdem -- sie hängt nicht mehr daran, dass der Aufbau bis zum
    `yield` durchkommt. `remove_test_list` bleibt dabei `False`: die
    vorgefundene Testliste wird bewusst nicht automatisch angefasst."""
    before_rows = [
        {"id": "krypto", "title": "Krypto USDT", "symbols": 210, "active": True},
        {"id": "tl", "title": wsg.TEST_WATCHLIST_NAME, "symbols": 0, "active": False},
    ]

    async def _fake_snapshot_cycle():
        return before_rows

    calls: list = []

    async def _fake_teardown_cycle(target_active_id, *, remove_test_list):
        calls.append({"target_active_id": target_active_id, "remove_test_list": remove_test_list})
        return {"after_rows": before_rows, "restore": {"ok": True, "reason": "restored"}}

    monkeypatch.setattr(wsg, "_snapshot_cycle", _fake_snapshot_cycle)
    monkeypatch.setattr(wsg, "_teardown_cycle", _fake_teardown_cycle)

    gen = wsg.protected_test_watchlist.__wrapped__()
    with pytest.raises(pytest.skip.Exception):
        next(gen)

    assert len(calls) == 1
    assert calls[0] == {"target_active_id": "krypto", "remove_test_list": False}


def test_fixture_normal_run_calls_teardown_with_removal_enabled(monkeypatch) -> None:
    """Gegenprobe: ein Lauf, der nicht abbricht, ruft den Teardown-Zyklus
    genau einmal auf, mit `remove_test_list=True` (unverändertes Verhalten
    für den Normalfall)."""
    before_rows = [{"id": "krypto", "title": "Krypto USDT", "symbols": 210, "active": True}]

    async def _fake_snapshot_cycle():
        return before_rows

    calls: list = []

    async def _fake_teardown_cycle(target_active_id, *, remove_test_list):
        calls.append({"target_active_id": target_active_id, "remove_test_list": remove_test_list})
        return {"after_rows": before_rows, "restore": {"ok": True, "reason": "restored"}}

    monkeypatch.setattr(wsg, "_snapshot_cycle", _fake_snapshot_cycle)
    monkeypatch.setattr(wsg, "_teardown_cycle", _fake_teardown_cycle)

    gen = wsg.protected_test_watchlist.__wrapped__()
    yielded = next(gen)
    assert yielded == before_rows
    with pytest.raises(StopIteration):
        next(gen)  # treibt das finally an -- Testkörper endete normal, ohne Ausnahme

    assert len(calls) == 1
    assert calls[0] == {"target_active_id": "krypto", "remove_test_list": True}


def test_fixture_raises_when_active_list_restore_failed(monkeypatch) -> None:
    """Meldet `_restore_active_list` einen Fehlschlag, lässt die Fixture das
    NICHT still durchgehen -- statt sich allein auf den nachgelagerten
    Fremd-Listen-Vergleich zu verlassen."""
    before_rows = [{"id": "krypto", "title": "Krypto USDT", "symbols": 210, "active": True}]

    async def _fake_snapshot_cycle():
        return before_rows

    async def _fake_teardown_cycle(_target_active_id, *, remove_test_list):
        return {"after_rows": before_rows, "restore": {"ok": False, "reason": "rows_unreadable"}}

    monkeypatch.setattr(wsg, "_snapshot_cycle", _fake_snapshot_cycle)
    monkeypatch.setattr(wsg, "_teardown_cycle", _fake_teardown_cycle)

    gen = wsg.protected_test_watchlist.__wrapped__()
    next(gen)
    with pytest.raises(AssertionError, match="NICHT wiederhergestellt"):
        next(gen)
