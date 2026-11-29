# free signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_binding_guard.py` ohne echten Browser.

Reiner Kontrollfluss der Sicherheitsprüfung und des Abbauwegs -- die
JS-Selektoren selbst (ob `aria-haspopup="menu"` wirklich "Neu erstellen"
trifft, ob der `warning-dialog` wirklich `dontSave-btn` trägt) sind Sache
des Live-Smoke-Tests, ein Mock kann das nicht beweisen.

**Kern dieser Datei:** die Sicherheitsprüfung entscheidet VOR jedem Klick.
`test_resolve_setzt_keinen_einzigen_klick_ab_wenn_kennung_im_inventar_steht`
und `test_resolve_loest_bindung_wenn_kennung_nicht_im_inventar_steht` sind
das geforderte Gegenpaar -- ein `verwirft immer` scheitert am zweiten, ein
`verwirft nie` am ersten (dort über `client.calls == []` geprüft, nicht nur
über den Rückgabewert)."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

import pine_binding_guard as guard


async def _no_sleep(_seconds: float) -> None:
    return None


def _patch_snapshot_ids(monkeypatch, known_ids):
    async def fake_snapshot_ids():
        return known_ids

    monkeypatch.setattr(guard, "snapshot_ids", fake_snapshot_ids)


def _fail_if_snapshot_ids_called(monkeypatch):
    async def fail(*_args, **_kwargs):
        raise AssertionError("snapshot_ids() wurde aufgerufen, obwohl die Session nicht gebunden war")

    monkeypatch.setattr(guard, "snapshot_ids", fail)


# -- Vorbedingungen: kein Klick, wenn nichts zu tun ist ----------------------


def test_resolve_meldet_editor_not_open_ohne_lesezugriff(monkeypatch) -> None:
    _fail_if_snapshot_ids_called(monkeypatch)
    client = ScriptedClient([{"ok": True, "open": False}])  # IS_OPEN_EXPRESSION

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result == {"checked": False, "resolved": False, "reason": "editor_not_open"}
    assert client.calls == []


def test_resolve_tut_nichts_wenn_ungebunden(monkeypatch) -> None:
    """`get_binding_state_stable()` akzeptiert `bound:false` erst nach dem
    VOLLEN Poll-Fenster (asymmetrisch, s. `tools/pine_common.py`) -- deshalb
    hier so oft `bound:false` vorbereitet, wie das Fenster Versuche macht."""
    _fail_if_snapshot_ids_called(monkeypatch)
    unbound = {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}
    from tools import pine_common

    responses = [{"ok": True, "open": True}] + [unbound] * (
        1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS
    )
    client = ScriptedClient(responses)

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result == {"checked": True, "resolved": False, "reason": "not_bound"}
    assert client.calls == []


def test_resolve_meldet_inventory_unreadable_und_klickt_nichts(monkeypatch) -> None:
    _patch_snapshot_ids(monkeypatch, None)
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "bound": True, "script_id": "USER;irgendwas", "script_name": None, "script_title": "x"},
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["resolved"] is False
    assert result["reason"] == "inventory_unreadable"
    assert result["script_id"] == "USER;irgendwas"
    assert client.calls == []


# -- Die Sicherheitsprüfung selbst: beide Richtungen -------------------------


def test_resolve_setzt_keinen_einzigen_klick_ab_wenn_kennung_im_inventar_steht(monkeypatch) -> None:
    """DER Kern-Nachweis: eine Bindung auf ein echtes, gespeichertes Skript
    wird NICHT aufgelöst -- weder das Titelmenü noch irgendein Dialog wird
    angefasst. Geprüft über `client.calls` (echte Mausereignisse), nicht nur
    über den Rückgabewert -- ein `verwirft immer` würde den Rückgabewert
    ebenfalls bestehen, aber hätte tatsächlich geklickt."""
    _patch_snapshot_ids(monkeypatch, {"USER;echtesskript": "Pullback_EMA_DWS"})
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;echtesskript",
                "script_name": "Pullback_EMA_DWS",
                "script_title": "Pullback_EMA_DWS",
            },
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["checked"] is True
    assert result["resolved"] is False
    assert result["reason"] == "bound_to_known_script"
    assert result["known_as"] == "Pullback_EMA_DWS"
    assert client.calls == []  # kein einziger Klick -- kein Menue, kein Dialog


def test_resolve_loest_bindung_wenn_kennung_nicht_im_inventar_steht(monkeypatch) -> None:
    """Gegenrichtung: eine Kennung ausserhalb von `pine_list_scripts` (der
    anonyme Entwurfs-Slot) wird aufgelöst -- ueber Menue, echten Mauskontakt
    und den erscheinenden `warning-dialog` ('Nicht speichern')."""
    _patch_snapshot_ids(monkeypatch, {"USER;echtesskript": "Pullback_EMA_DWS"})
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # IS_OPEN_EXPRESSION
            {"ok": True, "bound": True, "script_id": "USER;anonym", "script_name": None, "script_title": "x"},
            {"ok": True, "count": 1},  # MENU_ITEM_COUNT_EXPRESSION -- Menue schon offen
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},  # TRIGGER_RECT_EXPRESSION
            {"ok": True, "x": 200, "y": 60},  # Untermenue-Eintrag lokalisiert
            {"ok": True, "bound": True, "script_id": "USER;anonym"},  # Poll 1: noch gebunden
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},  # Dialog erschienen
            {"ok": True, "clicked": "dontSave"},  # DISCARD_UNSAVED_DIALOG_EXPRESSION
            {"ok": True, "bound": False, "script_id": None},  # Poll 2: geloest
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["checked"] is True
    assert result["resolved"] is True
    assert result["dialog_handled"] is True
    assert result["script_id"] == "USER;anonym"

    # Echter Mauskontakt: 1x Hover-Move (Titelmenue-Untermenue) + 3x Klick
    # (move/press/release) auf den Untermenue-Eintrag.
    mouse_events = [call for call in client.calls if call[0] == "Input.dispatchMouseEvent"]
    assert len(mouse_events) == 4


def test_resolve_loest_bindung_auch_ohne_erscheinenden_dialog(monkeypatch) -> None:
    """Gemessene Streuung: der `warning-dialog` erscheint nicht bei jedem
    Durchgang -- die Bindung kann sich auch direkt loesen. Beide Wege muessen
    zum selben Ergebnis fuehren; hier wird NIE ein Dialog gemeldet."""
    _patch_snapshot_ids(monkeypatch, {})
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "bound": True, "script_id": "USER;anonym", "script_name": None, "script_title": "x"},
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
            {"ok": True, "bound": False, "script_id": None},  # Poll 1: direkt geloest, kein Dialog
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["resolved"] is True
    assert result["dialog_handled"] is False


def test_resolve_oeffnet_das_titelmenue_wenn_es_noch_zu_ist(monkeypatch) -> None:
    _patch_snapshot_ids(monkeypatch, {})
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "bound": True, "script_id": "USER;anonym", "script_name": None, "script_title": "x"},
            {"ok": True, "count": 0},  # MENU_ITEM_COUNT_EXPRESSION -- noch zu
            {"ok": True},  # OPEN_TITLE_MENU_EXPRESSION
            {"ok": True, "count": 6},  # MENU_ITEM_COUNT_EXPRESSION -- jetzt offen
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
            {"ok": True, "bound": False, "script_id": None},
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["resolved"] is True


def test_resolve_bricht_bei_unerwartetem_dialogtyp_ab_und_beantwortet_ihn_nie(monkeypatch) -> None:
    """Sicherheitsnetz: erscheint ein anderer Dialogtyp als der erwartete
    `warning-dialog` (z. B. ein `confirm-dialog`, der 'Nicht speichern' gar
    nicht kennt), wird NICHTS bestaetigt -- nur sicher geschlossen."""
    _patch_snapshot_ids(monkeypatch, {})
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "bound": True, "script_id": "USER;anonym", "script_name": None, "script_title": "x"},
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
            {"ok": True, "bound": True, "script_id": "USER;anonym"},  # Poll 1: noch gebunden
            {"ok": True, "present": True, "dialog_type": "confirm-dialog"},  # unerwarteter Typ
            {"ok": True, "closed": "clicked", "dialog_type": "confirm-dialog"},  # UNSAVED_DIALOG_CANCEL_EXPRESSION
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["resolved"] is False
    assert result["reason"] == "unexpected_dialog"
    assert result["dialog_type"] == "confirm-dialog"


def test_resolve_meldet_binding_state_check_failed_ohne_klick(monkeypatch) -> None:
    _fail_if_snapshot_ids_called(monkeypatch)
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": False, "reason": "facade_not_found"},
        ]
    )

    result = asyncio.run(guard.resolve_pine_anonymous_binding(client, sleep=_no_sleep))

    assert result["resolved"] is False
    assert result["reason"] == "binding_state_check_failed"
    assert client.calls == []


# -- Best-effort-Wrapper und Warnung ------------------------------------------


def test_safe_resolve_wirft_nie(monkeypatch) -> None:
    async def boom(_client, *, sleep=None):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(guard, "resolve_pine_anonymous_binding", boom)

    result = asyncio.run(guard.safe_resolve_pine_anonymous_binding(object()))

    assert result["resolved"] is False
    assert result["reason"] == "exception"
    assert "kaputt" in result["error"]


def test_warn_if_unresolved_warnt_nur_bei_echtem_fehlschlag(recwarn) -> None:
    guard.warn_if_unresolved({"checked": False, "resolved": False, "reason": "editor_not_open"})
    guard.warn_if_unresolved({"checked": True, "resolved": False, "reason": "not_bound"})
    guard.warn_if_unresolved({"checked": True, "resolved": False, "reason": "bound_to_known_script"})
    guard.warn_if_unresolved({"checked": True, "resolved": True, "dialog_handled": False})
    assert len(recwarn) == 0

    guard.warn_if_unresolved(
        {"checked": True, "resolved": False, "reason": "binding_still_present_after_wait", "script_id": "USER;x"}
    )
    assert len(recwarn) == 1
    assert "USER;x" in str(recwarn[0].message)
