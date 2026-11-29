# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`pine_create_editor_template` (Titelmenue "Neu erstellen") ohne echten Browser.

Reiner Kontrollfluss: welche Schritte in welcher Reihenfolge laufen, welche
Abbruchgruende welche Ergebnisse liefern. Die JS-Selektoren selbst (ob
`aria-haspopup="menu"` wirklich nur "Neu erstellen" trifft, ob die
Untermenue-Eintraege tatsaechlich `aria-keyshortcuts` tragen, ob ein
synthetisches `.click()` wirklich folgenlos bleibt) sind Sache des
Live-Smoke-Tests -- ein Mock kann das nicht beweisen.

`pine_common`-Bausteine mit eigener interner Poll-Logik
(`get_binding_state_stable`, `get_source`, `is_unsaved_changes_dialog_open`,
`cancel_unsaved_changes_dialog`, `ensure_editor_open`) werden hier direkt
gepatcht statt ueber `ScriptedClient` nachgebaut -- deren eigenes
Poll-Verhalten ist bereits an anderer Stelle abgedeckt; dieser Test prueft
nur, wie `pine_create_editor_template` auf ein bereits feststehendes Ergebnis reagiert."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_new


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_new, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


def _patch_common_defaults(monkeypatch) -> None:
    """Bequeme Ausgangslage fuer die meisten Tests: Editor offen, kein
    Dialog offen, Session ungebunden, Quelltext aendert sich beim Klick."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_is_unsaved_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    async def fake_cancel_dialog(_client):
        return {"ok": True, "closed": "clicked", "dialog_type": None}

    binding_calls = iter(
        [
            {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None},
            {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None},
        ]
    )

    async def fake_get_binding_state_stable(_client, *, sleep=None):
        return next(binding_calls)

    source_calls = iter(
        [
            {"ok": True, "source": "//@version=6\nindicator(1)\n"},  # before_source
            {"ok": True, "source": "// Mozilla Public License 2.0\n// © testuser\nindicator(2)\n"},  # nach Klick
        ]
    )

    async def fake_get_source(_client):
        return next(source_calls)

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_is_unsaved_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "cancel_unsaved_changes_dialog", fake_cancel_dialog)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_get_binding_state_stable)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source)


# -- Parameter-Validierung ----------------------------------------------------


def test_new_lehnt_unbekannten_typ_ab() -> None:
    result = asyncio.run(pine_new.pine_create_editor_template({"script_type": "unsinn"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_new_default_ist_indicator(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch)
    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},  # SAVE_STATE_EXPRESSION
            {"ok": True, "count": 1},  # MENU_ITEM_COUNT_EXPRESSION (schon offen)
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},  # TRIGGER_RECT_EXPRESSION
            {"ok": True, "x": 200, "y": 60},  # Untermenue-Eintrag lokalisiert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["script_type"] == "indicator"


# -- Erfolgspfad: Menue geschlossen, Session ungebunden -----------------------


def test_new_erfolgreich_menue_muss_erst_geoeffnet_werden(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch)
    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},  # SAVE_STATE_EXPRESSION
            {"ok": True, "count": 0},  # MENU_ITEM_COUNT_EXPRESSION -- noch zu
            {"ok": True},  # OPEN_TITLE_MENU_EXPRESSION
            {"ok": True, "count": 6},  # MENU_ITEM_COUNT_EXPRESSION -- jetzt offen
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},  # TRIGGER_RECT_EXPRESSION
            {"ok": True, "x": 200, "y": 60},  # Untermenue-Eintrag lokalisiert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({"script_type": "strategy"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["script_type"] == "strategy"
    assert result["data"]["cloud_script_created"] is False
    assert "© testuser" in result["data"]["source"]
    assert result["side_effects"] == ["pine_editor_inhalt_ersetzt", "pine_editor_session_entbunden"]

    # Echter Mauskontakt fuer Hover UND Klick -- kein synthetisches .click().
    mouse_events = [call for call in client.calls if call[0] == "Input.dispatchMouseEvent"]
    assert len(mouse_events) >= 4  # 1x Hover-Move + 3x Klick (move/press/release)

    # SCRIPT_TYPE wandert tatsaechlich in den ausgewerteten Ausdruck.
    assert any('"strategy"' in expr for expr in client.expressions)


# -- Ungespeicherte Aenderungen: nie die Rueckfrage beantworten ---------------


def test_new_bricht_bei_bereits_offenem_dialog_ab(monkeypatch) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": True, "dialog_type": "warning-dialog"}

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)

    client = ScriptedClient([])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_already_open"
    assert client.calls == []  # kein einziger Klick


def test_new_bricht_bei_gebundener_session_mit_ungespeicherten_aenderungen_ab(monkeypatch) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    async def fake_binding(_client, *, sleep=None):
        return {
            "ok": True,
            "bound": True,
            "script_id": "USER;abc",
            "script_name": "Echtes Skript",
            "script_title": "Echtes Skript",
        }

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": True, "dialog_open": False},  # SAVE_STATE_EXPRESSION
            # classify_binding_target: die gebundene ID STEHT in der
            # Bibliothek -- echtes Cloud-Skript, Abbruch bleibt richtig.
            {"ok": True, "scripts": [{"id": "USER;abc", "code_name": "Echtes Skript"}]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_in_editor"
    assert result["data"]["bound_script_name"] == "Echtes Skript"
    assert result["data"]["binding_target"] == "saved"
    assert client.calls == []  # kein einziger Klick -- die Rueckfrage wird nie riskiert


def test_new_verwirft_ungebundenen_entwurf_mit_nicht_speichern(monkeypatch) -> None:
    """Gegenrichtung zum vorigen Test: die Session ist UNGEBUNDEN, kein
    Cloud-Skript kann ueberschrieben werden. Traegt der Editor trotzdem einen
    ungespeicherten Entwurf, beantwortet `pine_create_editor_template` TradingViews Rueckfrage
    MIT 'Nicht speichern' -- der Entwurf wird verworfen, kommt aber in
    `data.discarded_draft` zurueck, damit nichts unbemerkt verschwindet."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_binding_unbound(_client, *, sleep=None):
        return {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}

    dialog_calls = iter(
        [
            {"ok": True, "present": False, "dialog_type": None},  # Vorabpruefung (pre_existing_dialog)
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},  # nach dem Klick
            {"ok": True, "present": False, "dialog_type": None},  # nach dem Verwerfen
        ]
    )

    async def fake_dialog_open_sequenced(_client):
        return next(dialog_calls)

    source_calls = iter(
        [
            {"ok": True, "source": "// verworfener Entwurf\nindicator(1)\n"},  # before_source
            {"ok": True, "source": "// Mozilla Public License 2.0\nindicator(2)\n"},  # nach Verwerfen+Neu-Anlegen
        ]
    )

    async def fake_get_source(_client):
        return next(source_calls)

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_unbound)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open_sequenced)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": True, "dialog_open": False},  # SAVE_STATE_EXPRESSION -- ungespeicherter Entwurf
            {"ok": True, "count": 1},  # MENU_ITEM_COUNT_EXPRESSION
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},  # TRIGGER_RECT_EXPRESSION
            {"ok": True, "x": 200, "y": 60},  # Untermenue-Eintrag lokalisiert
            {"ok": True, "clicked": "dontSave"},  # DISCARD_UNSAVED_DIALOG_EXPRESSION
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({"script_type": "indicator"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["discarded_draft"] == "// verworfener Entwurf\nindicator(1)\n"
    assert "Mozilla" in result["data"]["source"]


def test_new_geht_trotz_gebundener_session_weiter_wenn_nichts_ungespeichert_ist(monkeypatch) -> None:
    """Gegenrichtung: eine gebundene, aber SAUBERE Session (nichts seit dem
    letzten Speichern geaendert) blockiert `pine_create_editor_template` nicht -- nur die
    Kombination aus 'gebunden' UND 'ungespeichert' loest TradingViews eigene
    Rueckfrage aus."""
    _patch_common_defaults(monkeypatch)

    binding_calls = iter(
        [
            {  # Vorabpruefung: gebunden, aber sauber -- kein Abbruch.
                "ok": True,
                "bound": True,
                "script_id": "USER;abc",
                "script_name": "zz_test_a",
                "script_title": "zz_test_a",
            },
            {  # Nach dem Klick: die Menueauswahl hat die Bindung geloest.
                "ok": True,
                "bound": False,
                "script_id": None,
                "script_name": None,
                "script_title": None,
            },
        ]
    )

    async def fake_binding_bound_clean(_client, *, sleep=None):
        return next(binding_calls)

    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_bound_clean)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},  # SAVE_STATE_EXPRESSION -- sauber
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({"script_type": "library"}, sleep=_no_sleep))

    assert result["ok"] is True, result


# -- Sicherheitsnetz: Rueckfrage erscheint doch waehrend des Wartens ----------


def test_new_bricht_ab_wenn_rueckfrage_beim_warten_doch_erscheint(monkeypatch) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open_clean(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    async def fake_binding_unbound(_client, *, sleep=None):
        return {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}

    dialog_calls = iter(
        [
            {"ok": True, "present": False, "dialog_type": None},  # Vorabpruefung
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},  # waehrend des Wartens
        ]
    )

    async def fake_dialog_open_sequenced(_client):
        return next(dialog_calls)

    cancel_calls: list[str] = []

    async def fake_cancel(_client):
        cancel_calls.append("cancelled")
        return {"ok": True}

    async def fake_get_source(_client):
        return {"ok": True, "source": "//@version=6\nindicator(1)\n"}

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open_sequenced)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_unbound)
    monkeypatch.setattr(pine_new.pine_common, "cancel_unsaved_changes_dialog", fake_cancel)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},  # SAVE_STATE_EXPRESSION
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_appeared"
    assert cancel_calls == ["cancelled"]  # abgebrochen, NIE bestaetigt


# -- Ehrliche Fehlschlaege statt geratener Erfolge ----------------------------


def test_new_meldet_fehlschlag_wenn_trigger_nicht_gefunden(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch)
    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},
            {"ok": True, "count": 1},
            {"ok": False, "reason": "trigger_not_found"},  # TRIGGER_RECT_EXPRESSION
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "new_menu_trigger_not_found"


def test_new_erfolgreich_wenn_zweiter_durchgang_zeichengleiches_template_liefert(monkeypatch) -> None:
    """Regressionstest fuer eine Kette aus zwei `pine_create_editor_template`-Aufrufen
    hintereinander (z.B. neues Skript anlegen, speichern, direkt danach
    wieder neues Skript anlegen, erneut speichern): TradingViews 'Neu
    erstellen' setzt JEDES Mal dasselbe Template -- ruft man `pine_create_editor_template`
    zweimal mit demselben `script_type` auf, ist der Editor-Text beim
    zweiten Mal zeichengleich zum ersten. Ein Textvergleich als alleiniges
    Erfolgskriterium wuerde das faelschlich als Fehlschlag melden, obwohl
    der Klick gewirkt hat -- die WIRKUNG (ungebundene Session) ist der
    massgebliche Nachweis, nie der Nebeneffekt (Textaenderung). Live
    reproduziert (31.07.2026): genau dieser Fall liess einen Live-Test mit
    zwei aufeinanderfolgenden `pine_create_editor_template`-Durchgaengen in
    `test_pine_live_smoke.py` mit `new_menu_click_had_no_effect`
    scheitern -- gegen den unkorrigierten Code ist DIESER Test rot
    (`ok: False`, `status: new_menu_click_had_no_effect`), erst die
    Korrektur (Erfolg an `binding_after` statt am Textvergleich) macht ihn
    gruen."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    async def fake_binding(_client, *, sleep=None):
        return {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}

    async def fake_get_source_unchanged(_client):
        # Zeichengleich zu before_source -- dasselbe Template wie beim
        # vorherigen Durchgang, KEIN Lesefehler.
        return {"ok": True, "source": "// immer gleich\n"}

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source_unchanged)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["source"] == "// immer gleich\n"


def test_new_meldet_fehlschlag_wenn_lesen_nach_klick_scheitert(monkeypatch) -> None:
    """Kann der Editor-Inhalt nach dem Klick gar nicht gelesen werden
    (`get_source` meldet `ok:false`), bleibt `new_menu_click_had_no_effect`
    der richtige Fehlschlag -- unabhaengig vom Bindungszustand, den dieser
    Fall gar nicht erst erreicht."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    source_calls = iter(
        [
            {"ok": True, "source": "// vor dem Klick\n"},  # before_source -- liest noch erfolgreich
            {"ok": False, "reason": "editor_not_found"},  # nach dem Klick -- Lesefehler
        ]
    )

    async def fake_get_source_broken(_client):
        try:
            return next(source_calls)
        except StopIteration:
            return {"ok": False, "reason": "editor_not_found"}

    async def fake_binding_unbound(_client, *, sleep=None):
        return {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None}

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_unbound)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source_broken)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "new_menu_click_had_no_effect"


def test_new_meldet_fehlschlag_wenn_session_nach_klick_noch_gebunden_ist(monkeypatch) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    binding_calls = iter(
        [
            {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None},  # Vorabpruefung
            {"ok": True, "bound": True, "script_id": "USER;xyz", "script_name": "irgendwas", "script_title": "irgendwas"},
        ]
    )

    async def fake_binding_sequenced(_client, *, sleep=None):
        return next(binding_calls)

    source_calls = iter(
        [
            {"ok": True, "source": "alt"},
            {"ok": True, "source": "neu"},
        ]
    )

    async def fake_get_source(_client):
        return next(source_calls)

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_sequenced)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": False, "dialog_open": False},
            {"ok": True, "count": 1},
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},
            {"ok": True, "x": 200, "y": 60},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "session_still_bound_after_new"


# --- Bindung an einen ENTWURF: der Notausgang aus der Sackgasse -------------
#
# Ein nie gespeicherter Entwurf traegt bereits eine `script_id` und meldet
# `bound: true`. Frueher fiel er damit unter den Abbruch oben -- und weil
# `pine_save` ihn seinerseits mit `bound_to_different_script` abwies, fuehrte
# aus dem Zustand kein Werkzeugweg heraus. Die drei Tests trennen die Lagen.


def test_new_verwirft_entwurf_auch_wenn_die_session_daran_gebunden_ist(monkeypatch) -> None:
    """Die gebundene ID steht NICHT in der Bibliothek -- es gibt kein
    Cloud-Skript, das 'Nicht speichern' beschaedigen koennte. Also derselbe
    Weg wie bei einer ungebundenen Session: verwerfen, Entwurfstext
    zurueckgeben."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    # Erst gebunden an den Entwurf, nach "Neu erstellen" entbunden -- die
    # zweite Lesung ist die Nachpruefung des Tools.
    binding_calls = iter(
        [
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;entwurf",
                "script_name": "Alter Kopfname",
                "script_title": "Alter Kopfname",
            },
            {"ok": True, "bound": False, "script_id": None, "script_name": None, "script_title": None},
        ]
    )

    async def fake_binding_bound_to_draft(_client, *, sleep=None):
        return next(binding_calls)

    dialog_calls = iter(
        [
            {"ok": True, "present": False, "dialog_type": None},
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},
            {"ok": True, "present": False, "dialog_type": None},
        ]
    )

    async def fake_dialog_open_sequenced(_client):
        return next(dialog_calls)

    source_calls = iter(
        [
            {"ok": True, "source": "// gebundener Entwurf\nindicator(1)\n"},
            {"ok": True, "source": "// Mozilla Public License 2.0\nindicator(2)\n"},
        ]
    )

    async def fake_get_source(_client):
        return next(source_calls)

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding_bound_to_draft)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open_sequenced)
    monkeypatch.setattr(pine_new.pine_common, "get_source", fake_get_source)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": True, "dialog_open": False},  # SAVE_STATE_EXPRESSION
            # classify_binding_target: Bibliothek kennt die ID NICHT -> "draft"
            {"ok": True, "scripts": [{"id": "USER;fremd", "code_name": "Fremdes"}]},
            {"ok": True, "count": 1},  # MENU_ITEM_COUNT_EXPRESSION
            {"ok": True, "x": 100, "y": 50, "aria_controls": "sub1"},  # TRIGGER_RECT
            {"ok": True, "x": 200, "y": 60},  # Untermenue-Eintrag
            {"ok": True, "clicked": "dontSave"},  # DISCARD_UNSAVED_DIALOG
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({"script_type": "indicator"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["discarded_draft"] == "// gebundener Entwurf\nindicator(1)\n"


def test_new_bricht_weiter_ab_wenn_die_skriptliste_nicht_lesbar_ist(monkeypatch) -> None:
    """Laesst sich nicht feststellen, ob hinter der Bindung ein gespeichertes
    Skript steht, gilt die STRENGERE Lesart -- sonst oeffnet ein
    fehlgeschlagener Lesezugriff das Schutzgitter."""

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    async def fake_dialog_open(_client):
        return {"ok": True, "present": False, "dialog_type": None}

    async def fake_binding(_client, *, sleep=None):
        return {
            "ok": True,
            "bound": True,
            "script_id": "USER;unbekannt",
            "script_name": "Vielleicht Echtes",
            "script_title": "Vielleicht Echtes",
        }

    monkeypatch.setattr(pine_new.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_new.pine_common, "is_unsaved_changes_dialog_open", fake_dialog_open)
    monkeypatch.setattr(pine_new.pine_common, "get_binding_state_stable", fake_binding)

    client = ScriptedClient(
        [
            {"ok": True, "unsaved": True, "dialog_open": False},
            {"ok": False, "error": "facade_not_found"},  # classify_binding_target -> "unknown"
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_new.pine_create_editor_template({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_in_editor"
    assert result["data"]["binding_target"] == "unknown"
    assert any("NICHT feststellen" in w for w in result["warnings"]), result["warnings"]
    assert client.calls == []
