# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`pine_bind` -- Bindungswechsel ueber TradingViews Oeffnen-Dialog.

Geprueft wird hier die reine Python-Ablauflogik gegen gespeicherte
CDP-Antworten (Testebene 1, s. Testkonvention). Ob die Selektoren im echten
Oeffnen-Dialog greifen und ob die Auswahl den Bindungszeiger tatsaechlich
umstellt, kann nur der Live-Smoke belegen
(`tests/test_pine_bind_live_smoke.py`) -- ein Mock-Test darf das nicht
behaupten.

**Kernminen dieses Tools:**

- Vor dem einzigen echten Mausklick (Zeilenauswahl) darf KEIN
  "Ungespeicherte Aenderungen"-Dialog offenstehen -- sein Vorgabe-Knopf
  schreibt in die Cloud.
- Traegt der Editor ungespeicherte Aenderungen, wird gar nicht erst geklickt:
  die Auswahl wuerde TradingViews Rueckfrage ausloesen, die dieses Tool weder
  mit "Speichern" (ueberschreibt) noch mit "Nicht speichern" (verwirft)
  beantworten darf.
- Mehrere gleichnamige Skripte -> Abbruch statt Auswahl der ersten Zeile: die
  falsche Zeile waere das falsche SCHREIBZIEL des naechsten `pine_save`.
- Zeigt der Bindungszeiger nach dem Klick nicht auf das Ziel, wird das als
  Fehlschlag gemeldet -- keine behauptete Bindung, auf die sich `pine_save`
  verlassen wuerde.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_bind

_EDITOR_OPEN = {"ok": True, "open": True}
_NO_DIALOG = {"ok": True, "present": False, "dialog_type": None}
_SAVED_STATE = {"ok": True, "title": "zz_test_a", "unsaved": False, "dialog_open": False}
_BINDING_A = {"ok": True, "bound": True, "script_id": "USER;aaa", "script_name": "zz_test_a", "script_title": "zz_test_a"}
_BINDING_B = {"ok": True, "bound": True, "script_id": "USER;bbb", "script_name": "zz_test_b", "script_title": "zz_test_b"}
_MENU_OPEN = {"ok": True, "clicked": True}
_ITEM_CLICKED = {"ok": True, "clicked": True}
_DIALOG_READY = {"ok": True, "present": True, "has_search": True}
_TYPED = {"ok": True, "typed": True}
_ROW = {"ok": True, "matches": 1, "rows": 3, "x": 400.0, "y": 250.0}
_DIALOG_CLOSED = {"ok": True, "closed": "clicked"}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_bind, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


def _patch_binding(monkeypatch, *, bound_name: str | None, ok: bool = True) -> None:
    """Setzt den Zustand, den `bind_to_target()` VOR der unsaved-Pruefung
    liest. Er entscheidet ueber den ganzen Ablauf: an einem GEBUNDENEN
    Skript bricht ein ungespeicherter Stand ab, bei UNGEBUNDENER Session
    wird der Entwurf verworfen. Gepatcht statt in die Antwortliste gelegt --
    `get_binding_state_stable()` hat eigene Wiederholungsmechanik, deren
    Lesungszahl kein Test dieser Datei nachbilden soll."""

    async def fake_stable(_client, *, sleep=None):
        return {
            "ok": ok,
            "bound": bound_name is not None,
            "script_id": "USER;aaa" if bound_name else None,
            "script_name": bound_name,
            "script_title": bound_name,
        }

    monkeypatch.setattr(pine_bind.pine_common, "get_binding_state_stable", fake_stable)


def _run(client, monkeypatch, name: str = "zz_test_b", bound_name: str | None = "zz_test_a") -> dict:
    _patch_resolver(monkeypatch, client)
    _patch_binding(monkeypatch, bound_name=bound_name)
    return asyncio.run(pine_bind.pine_bind({"name": name}, sleep=_no_sleep))


# -- Grundvalidierung ---------------------------------------------------------


def test_bind_lehnt_fehlenden_namen_ab() -> None:
    result = asyncio.run(pine_bind.pine_bind({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Kernmine: kein Klick bei bereits offenem Speichern-Dialog -----------------


def test_bind_bricht_ab_wenn_speichern_dialog_bereits_offen(monkeypatch) -> None:
    client = ScriptedClient([_EDITOR_OPEN, {"ok": True, "present": True, "dialog_type": "warning-dialog"}])

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_already_open"
    assert result["data"]["dialog_type"] == "warning-dialog"
    assert client.calls == []  # kein Mausklick


def test_bind_bricht_ab_wenn_dialog_pruefung_scheitert(monkeypatch) -> None:
    client = ScriptedClient([_EDITOR_OPEN, {"ok": False, "reason": "exception", "error": "boom"}])

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_dialog_check_failed"
    assert client.calls == []


# -- Kernmine: ungespeicherte Aenderungen -> Abbruch, kein Dialog-Beantworten ------


def test_bind_bricht_bei_ungespeicherten_aenderungen_ab(monkeypatch) -> None:
    """Der Auswahl-Klick wuerde den `warning-dialog` ausloesen, dessen
    beide Antworten (speichern/verwerfen) dieses Tool nicht geben darf. Also
    gar nicht erst oeffnen."""
    client = ScriptedClient([_EDITOR_OPEN, _NO_DIALOG, {"ok": True, "title": "x", "unsaved": True, "dialog_open": False}])

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_in_editor"
    assert result["warnings"], result
    assert client.calls == []
    # Das Titel-Menue wurde nicht einmal geoeffnet.
    assert pine_bind.MENU_OPEN_EXPRESSION not in client.expressions


def test_bind_bricht_ab_wenn_speicherzustand_unbekannt(monkeypatch) -> None:
    client = ScriptedClient([_EDITOR_OPEN, _NO_DIALOG, {"ok": True, "title": None, "unsaved": None, "dialog_open": False}])

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_state_unknown"
    assert client.calls == []


def test_bind_bricht_ab_wenn_editor_zustand_nicht_lesbar(monkeypatch) -> None:
    client = ScriptedClient([_EDITOR_OPEN, _NO_DIALOG, {"ok": False, "reason": "exception", "error": "boom"}])

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "editor_state_check_failed"
    assert client.calls == []


# -- Erfolgspfad --------------------------------------------------------------


def test_bind_meldet_bindungswechsel(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            _SAVED_STATE,
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            _ROW,
            _NO_DIALOG,  # Sicherheitsnetz nach dem Klick
            _BINDING_B,  # Bindung steht auf dem Ziel
            _DIALOG_CLOSED,
        ]
    )

    result = _run(client, monkeypatch)

    assert result["ok"] is True, result
    assert result["status"] == "bound"
    assert result["data"]["script_id"] == "USER;bbb"
    assert result["data"]["previous_script_name"] == "zz_test_a"
    assert "pine_editor_session_gebunden" in result["side_effects"]
    # Genau EIN echter Mausklick (mouseMoved/Pressed/Released) -- auf die Zeile.
    assert [method for method, _params in client.calls] == [
        "Input.dispatchMouseEvent",
        "Input.dispatchMouseEvent",
        "Input.dispatchMouseEvent",
    ]
    assert client.calls[1][1]["x"] == 400.0 and client.calls[1][1]["y"] == 250.0
    # Der Dialog bleibt nicht offen stehen.
    assert client.expressions[-1] == pine_bind.DIALOG_CLOSE_EXPRESSION


def test_bind_akzeptiert_den_editor_namen_case_insensitiv(monkeypatch) -> None:
    """Der Editor-Name traegt den Treffer, Gross-/Kleinschreibung egal."""
    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            _SAVED_STATE,
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            _ROW,
            _NO_DIALOG,
            {"ok": True, "bound": True, "script_id": "USER;bbb", "script_name": "ZZ_Test_B", "script_title": "egal"},
            _DIALOG_CLOSED,
        ]
    )

    result = _run(client, monkeypatch)

    assert result["ok"] is True, result
    assert result["status"] == "bound"


def test_bind_akzeptiert_KEINEN_treffer_der_nur_ueber_den_titel_ginge(monkeypatch) -> None:
    """Frueher genuegte ein Treffer auf `script_title`. Das war
    hier von vornherein wirkungslos -- der Oeffnen-Dialog listet nur
    Editor-Namen, ein Code-Name erreicht diese Nachpruefung nie -- und
    `script_title` traegt den Code-Namen ohnehin nicht verlaesslich
    (live gemessen 02.08.2026). Passt der Editor-Name nicht, ist die
    Bindung nicht bestaetigt: lieber ein gemeldeter Fehlschlag als eine
    behauptete Bindung, auf die sich pine_save als Schreibziel verlaesst."""
    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            _SAVED_STATE,
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            _ROW,
            _NO_DIALOG,
        ]
        # Der Bindungszeiger meldet dauerhaft einen anderen Editor-Namen; nur
        # `script_title` passt. Der Poll schoepft sein Fenster aus.
        + [
            {"ok": True, "bound": True, "script_id": "USER;bbb", "script_name": "andere-id", "script_title": "ZZ_Test_B"}
        ]
        * (2 * pine_bind.BIND_POLL_ATTEMPTS)
        + [_DIALOG_CLOSED]
    )

    result = _run(client, monkeypatch)

    assert result["ok"] is False, result
    assert result["status"] == "binding_not_changed"


# -- Kernmine: mehrdeutiger Name -> kein Klick --------------------------------


def test_bind_bricht_bei_mehreren_gleichnamigen_skripten_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            _SAVED_STATE,
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            {"ok": True, "matches": 2, "rows": 4, "x": 400.0, "y": 250.0},
            _DIALOG_CLOSED,
        ]
    )

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "ambiguous_script_name"
    assert result["data"]["matches"] == 2
    assert client.calls == []  # nichts ausgewaehlt
    assert client.expressions[-1] == pine_bind.DIALOG_CLOSE_EXPRESSION


def test_bind_meldet_unbekanntes_skript_und_schliesst_den_dialog(monkeypatch) -> None:
    responses = [_EDITOR_OPEN, _NO_DIALOG, _SAVED_STATE, _MENU_OPEN, _ITEM_CLICKED, _DIALOG_READY]
    for _ in range(pine_bind.ROW_POLL_ATTEMPTS):
        responses.append(_TYPED)
        responses.append({"ok": False, "reason": "exact_row_not_found", "matches": 0, "rows": 5})
    responses.append(_DIALOG_CLOSED)
    client = ScriptedClient(responses)

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "script_not_found"
    assert result["data"]["rows_seen"] == 5
    assert client.calls == []
    assert client.expressions[-1] == pine_bind.DIALOG_CLOSE_EXPRESSION


def test_bind_meldet_ausbleibenden_oeffnen_dialog(monkeypatch) -> None:
    responses = [_EDITOR_OPEN, _NO_DIALOG, _SAVED_STATE, _MENU_OPEN, _ITEM_CLICKED]
    responses += [{"ok": True, "present": False, "has_search": False} for _ in range(pine_bind.DIALOG_POLL_ATTEMPTS)]
    responses.append(_DIALOG_CLOSED)
    client = ScriptedClient(responses)

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "open_dialog_not_available"
    assert client.calls == []


def test_bind_meldet_fehlenden_menuepunkt(monkeypatch) -> None:
    responses = [_EDITOR_OPEN, _NO_DIALOG, _SAVED_STATE, _MENU_OPEN]
    responses += [{"ok": False, "reason": "open_item_not_found"} for _ in range(pine_bind.MENU_POLL_ATTEMPTS)]
    client = ScriptedClient(responses)

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "open_item_not_found"
    assert client.calls == []


# -- Kernminen nach dem Klick -------------------------------------------------


def test_bind_bricht_ab_wenn_speichern_dialog_nach_dem_klick_erscheint(monkeypatch) -> None:
    """Sicherheitsnetz zur Vorabpruefung: erscheint die Rueckfrage doch, wird
    sie ueber Abbrechen geschlossen -- nie ueber Speichern/Nicht speichern --
    und der Aufruf gilt als Fehlschlag."""
    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            _SAVED_STATE,
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            _ROW,
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},
            {"ok": True, "closed": "clicked", "dialog_type": "warning-dialog"},  # cancel
            _DIALOG_CLOSED,
        ]
    )

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_appeared"
    assert result["data"]["dialog_type"] == "warning-dialog"
    from tools import pine_common

    assert pine_common.UNSAVED_DIALOG_CANCEL_EXPRESSION in client.expressions


def test_bind_behauptet_keine_bindung_die_nicht_steht(monkeypatch) -> None:
    responses = [_EDITOR_OPEN, _NO_DIALOG, _SAVED_STATE, _MENU_OPEN, _ITEM_CLICKED, _DIALOG_READY, _TYPED, _ROW]
    for _ in range(pine_bind.BIND_POLL_ATTEMPTS):
        responses.append(_NO_DIALOG)
        responses.append(_BINDING_A)  # Zeiger bleibt auf dem alten Skript
    responses.append(_DIALOG_CLOSED)
    client = ScriptedClient(responses)

    result = _run(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "binding_not_changed"
    assert result["data"]["bound_script_name"] == "zz_test_a"
    assert result["warnings"], result


# -- Ungebundener Entwurf: verwerfen statt verweigern --------------------------


def test_bind_verwirft_ungebundenen_entwurf_und_bindet(monkeypatch) -> None:
    """Der Normalfall nach dem Laden von TradingView: die Session haengt an
    keinem Cloud-Skript, traegt aber einen ungespeicherten Entwurf. Frueher
    verweigerte pine_bind hier pauschal -- und war damit im Regelfall
    unbenutzbar. Jetzt wird der Entwurf verworfen: es gibt kein Cloud-Skript,
    das 'Speichern' ueberschreiben koennte."""

    async def fake_get_source(_client):
        return {"ok": True, "source": "// verworfener entwurf\n"}

    monkeypatch.setattr(pine_bind.pine_common, "get_source", fake_get_source)

    client = ScriptedClient(
        [
            _EDITOR_OPEN,
            _NO_DIALOG,
            {"ok": True, "title": "Unbenanntes Skript", "unsaved": True, "dialog_open": False},
            _MENU_OPEN,
            _ITEM_CLICKED,
            _DIALOG_READY,
            _TYPED,
            _ROW,
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},  # Rueckfrage
            {"ok": True, "clicked": "dontSave"},  # 'Nicht speichern'
            _NO_DIALOG,  # Rueckfrage weg
            _BINDING_B,
            _DIALOG_CLOSED,
        ]
    )

    result = _run(client, monkeypatch, bound_name=None)

    assert result["ok"] is True, result
    assert result["status"] == "bound"
    assert result["data"]["discarded_draft"] == "// verworfener entwurf\n"
    assert pine_bind.DISCARD_UNSAVED_DIALOG_EXPRESSION in client.expressions


def test_bind_verwirft_bei_GEBUNDENER_session_nichts(monkeypatch) -> None:
    """Die Gegenprobe zum Test darueber -- gleiche Ausgangslage, nur mit
    Bindung. Hier wuerde 'Nicht speichern' Nutzerarbeit an einem echten
    Cloud-Skript vernichten, also bleibt es beim Abbruch ohne jeden Klick.
    Ohne diese Gegenprobe wuerde ein 'verwirft immer' denselben Nachweis
    bestehen."""
    client = ScriptedClient(
        [_EDITOR_OPEN, _NO_DIALOG, {"ok": True, "title": "zz_test_a", "unsaved": True, "dialog_open": False}]
    )

    result = _run(client, monkeypatch, bound_name="zz_test_a")

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_in_editor"
    assert result["data"]["bound_script_name"] == "zz_test_a"
    assert client.calls == []
    assert pine_bind.DISCARD_UNSAVED_DIALOG_EXPRESSION not in client.expressions
