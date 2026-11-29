"""Mock-Tests für `pine_scripts_state_guard.py` -- reine Python-
Kontrollfluss-Logik der Kontostands-Aufräumung, ohne echten Browser. Deckt
vor allem den Fall ab, der zuvor still grün durchlief: ein nicht lesbarer
Ausgangszustand (`before_ids is None`) darf niemals als "vorher == nachher"
durchgehen, sondern muss sichtbar scheitern. Daneben die eigentliche
Diff-Logik (neu UND `zz_test_`-Präfix wird entfernt, alles andere bleibt
unangetastet). Der echte Löschweg (Ctrl+O-Dialog, echter Mausklick) und die
JS-Selektoren selbst bleiben Sache der Live-Smoke-Tests -- Live-
Voraussetzung, hier nur gepatcht."""

from __future__ import annotations

import asyncio

import pytest

import pine_scripts_state_guard as guard


def _scripts_result(entries: dict[str, str]) -> dict:
    return {
        "ok": True,
        "data": {
            "scripts": [{"id": sid, "editor_name": name} for sid, name in entries.items()],
            "count": len(entries),
        },
    }


def _patch_list_sequence(monkeypatch, results: list[dict]) -> None:
    """Liefert die übergebenen `pine_list_scripts`-Ergebnisse der Reihe nach
    für aufeinanderfolgende Aufrufe -- Zwischen- und Nachher-Lesung
    innerhalb desselben Cleanup-Laufs."""
    calls = iter(results)

    async def fake_list_scripts(_overrides):
        return next(calls)

    monkeypatch.setattr(guard.pine_scripts, "pine_list_scripts", fake_list_scripts)


# -- fehlender Ausgangszustand ist ein sichtbarer Fehlschlag, kein stilles Grün --


def test_cleanup_new_test_scripts_now_wirft_ohne_lesbaren_ausgangszustand() -> None:
    """Vorher: `before_ids=None` lieferte `before_count=after_count=None`
    zurück -- ein Vergleich, der immer "passt" meldet, ohne dass irgendetwas
    geprüft wurde. Jetzt wirft der Aufruf sofort, ohne jeden
    Verbindungsversuch."""
    with pytest.raises(AssertionError):
        guard.cleanup_new_test_scripts_now(None)


def test_cleanup_new_test_scripts_wirft_ohne_lesbaren_ausgangszustand() -> None:
    async def scenario() -> None:
        await guard.cleanup_new_test_scripts(None, None)

    with pytest.raises(AssertionError):
        asyncio.run(scenario())


def test_snapshot_ids_liefert_none_bei_lesefehlschlag(monkeypatch) -> None:
    async def fake_list_scripts(_overrides):
        return {"ok": False}

    monkeypatch.setattr(guard.pine_scripts, "pine_list_scripts", fake_list_scripts)

    result = asyncio.run(guard.snapshot_ids())
    assert result is None


# -- Diff-Logik: nur neu UND `zz_test_`-Präfix wird entfernt --------------------


def test_cleanup_entfernt_nur_neue_zz_test_skripte_und_laesst_rest_unangetastet(monkeypatch) -> None:
    before_ids = {"id-a": "zz_test_alt", "id-b": "bestandsskript"}
    current = {
        "id-a": "zz_test_alt",
        "id-b": "bestandsskript",
        "id-neu": "zz_test_neu",
        "id-fremd": "fremdes_neues_skript",
    }
    after_delete = {"id-a": "zz_test_alt", "id-b": "bestandsskript"}

    _patch_list_sequence(monkeypatch, [_scripts_result(current), _scripts_result(after_delete)])

    deleted_names: list[str] = []

    async def fake_delete(_client, exact_name: str, *, before_ids) -> dict:
        deleted_names.append(exact_name)
        return {"ok": True}

    async def fake_cancel(_client) -> dict:
        return {"ok": True}

    monkeypatch.setattr(guard, "_delete_test_script_by_exact_name", fake_delete)
    monkeypatch.setattr(guard.pine_common, "cancel_unsaved_changes_dialog", fake_cancel)

    result = asyncio.run(guard.cleanup_new_test_scripts(object(), before_ids))

    # Nur das neue, `zz_test_`-präfigierte Skript wurde angefasst -- weder
    # der Bestand noch ein fremdes, ebenfalls neues Skript ohne Präfix.
    assert deleted_names == ["zz_test_neu"]
    assert result["removed"] == ["zz_test_neu"]
    assert result["left_over"] == ["id-fremd"]
    assert result["before_count"] == 2
    assert result["after_count"] == 2
    assert result["skipped"] is False


# -- Identitaetspruefung: der Loeschweg entscheidet ueber die ID, nicht den Namen
# (30.07.2026: auf diesem Weg verschwand ein Skript des Nutzers ohne
# Testpraefix -- geprueft wurden bis dahin nur Namen, und Namen sind kein Ausweis.)


def _patch_inventory(monkeypatch, entries: dict[str, str]) -> None:
    async def fake_list_scripts(_overrides):
        return _scripts_result(entries)

    monkeypatch.setattr(guard.pine_scripts, "pine_list_scripts", fake_list_scripts)


def test_loeschweg_verweigert_ein_skript_das_den_lauf_schon_vorfand(monkeypatch) -> None:
    """DER real gemessene Fall: das Ziel traegt einen Testpraefix-Namen, ist
    aber dasselbe Objekt, das der Lauf vorgefunden hat (gleiche ID) -- ein
    umbenanntes Nutzerskript. Die Namenspruefungen sagen zu allem Ja, die
    Identitaetspruefung nicht."""
    before_ids = {"id-nutzer": "EMA Ribbon DWS"}
    # Dasselbe Objekt, inzwischen unter einem Testnamen.
    _patch_inventory(monkeypatch, {"id-nutzer": "zz_test_postdelete_abcd"})

    result = asyncio.run(
        guard._resolve_deletable_target("zz_test_postdelete_abcd", before_ids)
    )

    assert result["ok"] is False
    assert result["reason"] == "target_existed_before_run"
    assert result["known_as"] == "EMA Ribbon DWS"


def test_loeschweg_setzt_bei_verweigerung_keinen_einzigen_klick_ab(monkeypatch) -> None:
    """Die Verweigerung greift VOR dem ersten Klick -- weder der Editor wird
    geoeffnet noch ein Dialog angefasst."""
    before_ids = {"id-nutzer": "EMA Ribbon DWS"}
    _patch_inventory(monkeypatch, {"id-nutzer": "zz_test_postdelete_abcd"})

    async def fail_if_called(_client):
        raise AssertionError("Editor wurde trotz Verweigerung geoeffnet")

    monkeypatch.setattr(guard.pine_common, "ensure_editor_open", fail_if_called)

    result = asyncio.run(
        guard._delete_test_script_by_exact_name(
            object(), "zz_test_postdelete_abcd", before_ids=before_ids
        )
    )

    assert result["ok"] is False
    assert result["reason"] == "target_existed_before_run"


def test_loeschweg_verweigert_ein_ziel_ohne_testpraefix(monkeypatch) -> None:
    before_ids = {"id-alt": "bestandsskript"}
    _patch_inventory(monkeypatch, {"id-alt": "bestandsskript", "id-neu": "fremdes_neues_skript"})

    result = asyncio.run(guard._resolve_deletable_target("fremdes_neues_skript", before_ids))

    assert result["ok"] is False
    assert result["reason"] == "target_without_test_prefix"


def test_loeschweg_verweigert_bei_mehrdeutigem_namen(monkeypatch) -> None:
    """Zwei Skripte gleichen Namens sind kein Grund zu raten."""
    before_ids: dict[str, str] = {}
    _patch_inventory(monkeypatch, {"id-1": "zz_test_doppelt", "id-2": "zz_test_doppelt"})

    result = asyncio.run(guard._resolve_deletable_target("zz_test_doppelt", before_ids))

    assert result["ok"] is False
    assert result["reason"] == "target_name_ambiguous"
    assert result["ids"] == ["id-1", "id-2"]


def test_loeschweg_laesst_ein_wirklich_neues_testskript_durch(monkeypatch) -> None:
    """Gegenrichtung: der Waechter blockiert nicht alles -- was dieser Lauf
    selbst angelegt hat, ist loeschbar. Ohne diesen Beleg wuerde auch ein
    'verweigert immer' den Nachweis oben bestehen."""
    before_ids = {"id-alt": "bestandsskript"}
    _patch_inventory(monkeypatch, {"id-alt": "bestandsskript", "id-neu": "zz_test_frisch"})

    result = asyncio.run(guard._resolve_deletable_target("zz_test_frisch", before_ids))

    assert result == {"ok": True, "id": "id-neu"}


def test_loeschweg_ohne_vorher_menge_loescht_nichts(monkeypatch) -> None:
    """Kein stiller Default: ohne Vorher-Menge gibt es keinen Begriff von
    'hat dieser Lauf angelegt' -- also wird nicht geloescht."""
    async def fail_if_called(_client):
        raise AssertionError("Editor wurde ohne Vorher-Menge geoeffnet")

    monkeypatch.setattr(guard.pine_common, "ensure_editor_open", fail_if_called)

    async def scenario() -> dict:
        return await guard._delete_test_script_by_exact_name(
            object(), "zz_test_irgendwas", before_ids=None
        )

    with pytest.raises(AssertionError):
        asyncio.run(scenario())
