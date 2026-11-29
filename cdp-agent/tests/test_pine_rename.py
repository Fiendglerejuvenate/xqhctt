# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`pine_rename_editor_name` ohne echten Browser.

Reiner Kontrollfluss: welche Pruefung in welcher Reihenfolge greift, welche
Abbruchgruende welche Ergebnisse liefern. `pine_common`- und
`pine_bind`-Bausteine mit eigener interner Mechanik (`get_binding_state_stable`,
`get_source`, `set_source`, `ensure_editor_open`, `close_editor`,
`bind_to_target`) werden direkt gepatcht -- deren Verhalten ist an anderer
Stelle abgedeckt; dieser Test prueft nur, wie `pine_rename_editor_name` auf ein bereits
feststehendes Ergebnis reagiert. `pine_save.complete_naming_dialog()` wird
ebenfalls gepatcht -- derselbe, bereits an anderer Stelle getestete Baustein,
kein Nachbau seiner eigenen Tipp-/Bestaetigen-Logik hier."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_rename, pine_save

TARGET_ID = "USER;target123"
OTHER_ID = "USER;other999"

# Der ECHTE Icon-Vektorpfad des "Umbenennen..."-Eintrags, am 31.07.2026 aus
# dem laufenden Titelmenue ausgelesen (in de_DE und en identisch). Nicht
# nachgebaut: seine SHA1-Kurzsignatur MUSS `RENAME_ICON_SIGNATURE` ergeben,
# sonst prueft dieser Test an der Produktionskonstante vorbei.
RENAME_ICON_PATH = (
    "M16.73 6.56a2.5 2.5 0 0 1 3.54 0l1.17 1.17a2.5 2.5 0 0 1 0 3.54l-.59.58-9 9-1 1-.14.15H6v-4.7l.15-.15 1-1 9-9 "
    ".58-.59Zm2.83.7a1.5 1.5 0 0 0-2.12 0l-.23.24 3.29 3.3.23-.24a1.5 1.5 0 0 0 0-2.12l-1.17-1.17Zm.23 4.24L16.5 "
    "8.2l-8.3 8.3 3.3 3.3 8.3-8.3Zm-9 9L7.5 17.2l-.5.5V21h3.3l.5-.5Z"
)


def _menu_entries(rename_disabled: bool = False, rename_count: int = 1) -> dict:
    """Antwort von `pine_title_menu_items` -- die Nachbareintraege tragen
    bewusst andere Icon-Pfade, damit ein Treffer etwas bedeutet."""
    entries = [
        {"index": 0, "icon_path": "M0 0h1", "qa_id": None, "key_shortcuts": "Ctrl+S", "has_popup": None, "disabled": False, "x": 100.0, "y": 100.0},
        {"index": 1, "icon_path": "M0 0h2", "qa_id": None, "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 130.0},
    ]
    for i in range(rename_count):
        entries.append(
            {
                "index": 2 + i,
                "icon_path": RENAME_ICON_PATH,
                "qa_id": None,
                "key_shortcuts": None,
                "has_popup": None,
                "disabled": rename_disabled,
                "x": 100.0,
                "y": 160.0 + 30 * i,
            }
        )
    entries.append(
        {"index": 2 + rename_count, "icon_path": "M0 0h3", "qa_id": "move-to-bottom", "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 230.0}
    )
    return {"ok": True, "entries": entries}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_rename, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


def _scripts(target_name: str, other_name: str = "bestandsskript_x") -> list[dict]:
    # Feldnamen der Liste sind `editor_name`/`code_name` (vorher
    # `name`/`title`) -- s. cdp/js/pine_scripts_list.js.
    return [
        {"id": TARGET_ID, "editor_name": target_name, "code_name": target_name, "version": "1.0", "modified": 1},
        {"id": OTHER_ID, "editor_name": other_name, "code_name": other_name, "version": "5.0", "modified": 2},
    ]


def _patch_common_defaults(
    monkeypatch,
    *,
    bound_name: str | None,
    source: str = '//@version=6\nstrategy("zz_test_alt_1234", overlay=true)\nplot(close)\n',
    close_calls: list[str] | None = None,
    set_source_calls: list[str] | None = None,
) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    binding_value = {
        "ok": True,
        "bound": bound_name is not None,
        "script_id": TARGET_ID if bound_name else None,
        "script_name": bound_name,
        "script_title": bound_name,
    }

    async def fake_get_binding_state_stable(_client, *, sleep=None):
        return dict(binding_value)

    async def fake_get_source(_client):
        return {"ok": True, "source": source}

    async def fake_set_source(_client, new_source):
        if set_source_calls is not None:
            set_source_calls.append(new_source)
        return {"ok": True, "source": new_source}

    async def fake_close_editor(_client):
        if close_calls is not None:
            close_calls.append("closed")
        return {"ok": True}

    monkeypatch.setattr(pine_rename.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_rename.pine_common, "get_binding_state_stable", fake_get_binding_state_stable)
    monkeypatch.setattr(pine_rename.pine_common, "get_source", fake_get_source)
    monkeypatch.setattr(pine_rename.pine_common, "set_source", fake_set_source)
    monkeypatch.setattr(pine_rename.pine_common, "close_editor", fake_close_editor)


# -- Parameter-Validierung ----------------------------------------------------


def test_rename_lehnt_fehlendes_target_ab() -> None:
    result = asyncio.run(pine_rename.pine_rename_editor_name({"new_name": "x"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_rename_lehnt_fehlenden_new_name_ab() -> None:
    result = asyncio.run(pine_rename.pine_rename_editor_name({"target": "x"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Verweigerungsfall 1: Ziel existiert nicht in der Bibliothek --------------


def test_rename_lehnt_unbekanntes_ziel_ab(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "scripts": _scripts("irgendwas")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_rename.pine_rename_editor_name({"target": "zz_test_gibt_es_nicht", "new_name": "x"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "target_not_found"


# -- Verweigerungsfall 2 (Auftrag): Namenskollision, kein Klick ---------------


def test_rename_verweigert_namenskollision_ohne_jeden_klick(monkeypatch) -> None:
    """Der geforderte Nachweis: zwei angelegte Testskripte, `new_name`
    entspricht dem ANDEREN -- Abbruch VOR jedem Editor-/Menue-Kontakt.
    `client.expressions` traegt nur die eine Listing-Lesung."""
    client = ScriptedClient(
        [{"ok": True, "scripts": _scripts("zz_test_alt_1234", other_name="zz_test_schon_da")}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_schon_da"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "new_name_already_exists"
    assert result["data"]["existing_script_id"] == OTHER_ID
    assert result["warnings"], result
    assert client.calls == []
    assert len(client.expressions) == 1, client.expressions  # nur die Listing-Lesung


# -- Verweigerungsfall 3 (Auftrag): Bindungszustand nicht lesbar --------------


def test_rename_bricht_ab_wenn_bindungszustand_nicht_lesbar(monkeypatch) -> None:
    close_calls: list[str] = []
    _patch_common_defaults(monkeypatch, bound_name=None, close_calls=close_calls)

    async def fake_binding_unreadable(_client, *, sleep=None):
        return {"ok": False, "reason": "facade_not_found"}

    monkeypatch.setattr(pine_rename.pine_common, "get_binding_state_stable", fake_binding_unreadable)

    client = ScriptedClient([{"ok": True, "scripts": _scripts("zz_test_alt_1234")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"
    assert close_calls == []  # Editor bleibt auch beim Fehlschlag offen


# -- Verweigerungsfall (Auftrag): falsche Bindung, kein Klick -----------------


def test_rename_bricht_ab_wenn_umbindung_scheitert(monkeypatch) -> None:
    """Die Session ist an ein ANDERES Skript gebunden, `bind_to_target()`
    (dieselbe Mechanik wie `tv_pine_open_script_in_editor`, hier gepatcht) scheitert -- kein
    Klick auf 'Umbenennen...', kein Umbenennen."""
    close_calls: list[str] = []
    _patch_common_defaults(monkeypatch, bound_name="ein_anderes_skript", close_calls=close_calls)

    async def fake_bind_to_target(_client, _name, *, sleep=None):
        return {"ok": False, "status": "script_not_found", "data": {}}

    monkeypatch.setattr(pine_rename.pine_bind, "bind_to_target", fake_bind_to_target)

    client = ScriptedClient([{"ok": True, "scripts": _scripts("zz_test_alt_1234")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "bind_failed"
    assert close_calls == []


def test_rename_bricht_ab_wenn_nach_umbindung_immer_noch_falsch_gebunden(monkeypatch) -> None:
    """`bind_to_target()` meldet ok:true, die NACHFOLGENDE Lesung zeigt aber
    weiterhin nicht auf `target` -- ehrlicher Abbruch statt einer behaupteten
    Bindung, auf die sich der Klick verlassen wuerde."""
    _patch_common_defaults(monkeypatch, bound_name="immer_noch_falsch")

    async def fake_bind_to_target(_client, _name, *, sleep=None):
        return {"ok": True, "status": "bound", "data": {}}

    monkeypatch.setattr(pine_rename.pine_bind, "bind_to_target", fake_bind_to_target)

    client = ScriptedClient([{"ok": True, "scripts": _scripts("zz_test_alt_1234")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "not_bound_to_target"


# -- Zeile 2 nicht erkennbar: nichts geaendert, nichts geklickt --------------


def test_rename_fasst_den_quelltext_nicht_an(monkeypatch) -> None:
    """Seit 02.08.2026: frueher setzte dieses Tool zusaetzlich den
    Titel in Zeile 2 und brach mit `line2_title_not_found` ab, wenn dort
    keine Deklaration stand -- was bei jedem Skript mit Lizenzkopf der Fall
    ist. Der Code-Eingriff ist raus; `tv_pine_rename_editor_name` benennt nur
    noch den Bibliothekseintrag um. Nachweis: ein Quelltext GANZ OHNE
    Deklaration laeuft durch, und `set_source` wird nie gerufen."""
    set_source_calls: list[str] = []
    _patch_common_defaults(
        monkeypatch,
        bound_name="zz_test_alt_1234",
        source="//@version=6\n// kein strategy()-Aufruf hier\nplot(close)\n",
        set_source_calls=set_source_calls,
    )

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {
            "ok": True,
            "status": status,
            "data": {"name": name, "editor_name": name, "code_name": name, "saved": True},
            "warnings": [],
            "side_effects": ["pine_skript_in_cloud_gespeichert"],
        }

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},  # Vorab-Listing
            {"ok": True, "count": 1},  # Menue schon offen
            _menu_entries(),  # Titelmenue
            {"ok": True, "present": True},  # Namensdialog erschienen
            {"ok": True, "scripts": _scripts("zz_test_neu_1234")},  # Verifikations-Listing
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is True, result
    assert set_source_calls == [], "der Quelltext darf nicht mehr angefasst werden"


# -- Erfolgspfad ---------------------------------------------------------------


def test_rename_erfolgreich_bereits_gebunden(monkeypatch) -> None:
    close_calls: list[str] = []
    _patch_common_defaults(monkeypatch, bound_name="zz_test_alt_1234", close_calls=close_calls)

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        assert name == "zz_test_neu_1234"
        assert status == "renamed"
        return {
            "ok": True,
            "status": status,
            "data": {"name": name, "editor_name": name, "code_name": name, "saved": True},
            "warnings": [],
            "side_effects": ["pine_skript_in_cloud_gespeichert"],
        }

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},  # Vorab-Listing
            {"ok": True, "count": 1},  # Menue schon offen
            _menu_entries(),  # Titelmenue: "Umbenennen..." ueber Icon-Signatur
            {"ok": True, "present": True},  # Namensdialog erschienen
            {"ok": True, "scripts": _scripts("zz_test_neu_1234")},  # Verifikations-Listing
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is True, result
    assert result["status"] == "renamed"
    assert result["data"]["script_id"] == TARGET_ID
    assert result["data"]["new_name"] == "zz_test_neu_1234"
    assert close_calls == []


def test_rename_meldet_den_code_namen_des_skripts_nicht_den_des_editors(monkeypatch) -> None:
    """Das Ergebnisfeld heisst `bound_script_code_name` und kommt aus der
    BIBLIOTHEK -- es beschreibt das umbenannte Skript, nicht den Text im
    Editor.

    Warum das bewacht wird: Unter dem frueheren Namen `code_name` las sich das
    Feld wie eine Bestaetigung, der richtige Quelltext sei geladen. Genau so
    wurde es am 16.08.2026 gelesen, als der Editor den Text eines ANDEREN
    Skripts trug. Damit der Test etwas beweist, traegt der Bibliothekseintrag
    hier einen Code-Namen, der sich vom Editor-Namen UNTERSCHEIDET."""
    _patch_common_defaults(monkeypatch, bound_name="zz_test_alt_1234")

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {"ok": True, "status": status, "data": {"name": name}, "warnings": [], "side_effects": []}

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    # Der Code-Name des Zielskripts weicht bewusst vom Editor-Namen ab.
    nachher = _scripts("zz_test_neu_1234")
    nachher[0]["code_name"] = "Ganz Anderer Titel"

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},
            {"ok": True, "count": 1},
            _menu_entries(),
            {"ok": True, "present": True},
            {"ok": True, "scripts": nachher},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name(
            {"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["bound_script_code_name"] == "Ganz Anderer Titel"
    # Der alte, irrefuehrende Feldname darf nicht zurueckkommen.
    assert "code_name" not in result["data"]


def test_rename_erfolgreich_bindet_erst_um(monkeypatch) -> None:
    """Ausgangslage: die Session ist an ein ANDERES Skript gebunden --
    `bind_to_target()` (gepatcht) stellt die Bindung auf `target` um, danach
    laeuft der Rest wie im bereits-gebundenen Fall."""
    _patch_common_defaults(monkeypatch, bound_name="ein_fremdes_skript")

    async def fake_bind_to_target(_client, _name, *, sleep=None):
        return {"ok": True, "status": "bound", "data": {}}

    monkeypatch.setattr(pine_rename.pine_bind, "bind_to_target", fake_bind_to_target)

    # NACH dem (simulierten) Umbindungserfolg zeigt die naechste Lesung auf 'target'.
    binding_calls = iter(
        [
            {  # Vorabpruefung: gebunden an ein FREMDES Skript
                "ok": True,
                "bound": True,
                "script_id": "USER;fremd",
                "script_name": "ein_fremdes_skript",
                "script_title": "ein_fremdes_skript",
            },
            {  # Nach bind_to_target(): jetzt an 'target' gebunden
                "ok": True,
                "bound": True,
                "script_id": TARGET_ID,
                "script_name": "zz_test_alt_1234",
                "script_title": "zz_test_alt_1234",
            },
        ]
    )

    async def fake_get_binding_state_stable(_client, *, sleep=None):
        return next(binding_calls)

    monkeypatch.setattr(pine_rename.pine_common, "get_binding_state_stable", fake_get_binding_state_stable)

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {
            "ok": True,
            "status": status,
            "data": {"name": name, "editor_name": name, "code_name": name, "saved": True},
            "warnings": [],
            "side_effects": ["pine_skript_in_cloud_gespeichert"],
        }

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},
            {"ok": True, "count": 1},
            _menu_entries(),
            {"ok": True, "present": True},
            {"ok": True, "scripts": _scripts("zz_test_neu_1234")},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is True, result
    assert result["status"] == "renamed"


# -- Verifikation nach dem Umbenennen: ID/Name/Bestandszahl muessen passen ----


def test_rename_meldet_fehlschlag_wenn_id_nach_umbenennen_nicht_mehr_stimmt(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch, bound_name="zz_test_alt_1234")

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {"ok": True, "status": status, "data": {"name": name, "editor_name": name, "code_name": name, "saved": True}, "warnings": [], "side_effects": []}

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    # Verifikation: TARGET_ID fehlt komplett (z. B. durch einen externen
    # Vorgang veraendert) -- muss als Fehlschlag gemeldet werden. Da die
    # erwartete Bestaetigung nie eintrifft, schoepft der Verify-Loop sein
    # volles Fenster aus; die Antwort wird entsprechend oft gebraucht.
    verify_response = {
        "ok": True,
        "scripts": [
            {"id": "USER;unerwartet", "editor_name": "zz_test_neu_1234", "code_name": "x", "version": "1.0", "modified": 1},
            _scripts("zz_test_alt_1234")[1],
        ],
    }

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},
            {"ok": True, "count": 1},
            _menu_entries(),
            {"ok": True, "present": True},
        ]
        + [verify_response] * pine_rename.RENAME_VERIFY_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "rename_verification_failed"


def test_rename_meldet_fehlschlag_wenn_bestandszahl_abweicht(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch, bound_name="zz_test_alt_1234")

    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {"ok": True, "status": status, "data": {"name": name, "editor_name": name, "code_name": name, "saved": True}, "warnings": [], "side_effects": []}

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)

    verify_scripts = _scripts("zz_test_neu_1234")
    verify_scripts.append({"id": "USER;ueberraschung", "editor_name": "noch_eins", "code_name": "x", "version": "1.0", "modified": 1})

    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_alt_1234")},
            {"ok": True, "count": 1},
            _menu_entries(),
            {"ok": True, "present": True},
            {"ok": True, "scripts": verify_scripts},  # eine Bestandszahl mehr als vorher
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_rename.pine_rename_editor_name({"target": "zz_test_alt_1234", "new_name": "zz_test_neu_1234"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "rename_verification_failed"
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 3


# -- Der Icon-Anker des Menuepunkts -------------------------------------------


def test_fixture_pfad_ergibt_die_produktionssignatur() -> None:
    """Waechter: der gemessene Icon-Pfad MUSS die Konstante ergeben, gegen
    die `pine_rename_editor_name` live sucht. Schlaegt er fehl, pruefen alle anderen
    Tests dieser Gruppe an einem Phantom vorbei -- und niemand merkt es."""
    assert pine_rename.icon_signature(RENAME_ICON_PATH) == pine_rename.RENAME_ICON_SIGNATURE


def test_menuepunkt_wird_ueber_die_icon_signatur_gefunden() -> None:
    item, reason = pine_rename.locate_rename_item(_menu_entries()["entries"])
    assert reason == "ok"
    assert item is not None
    assert item["index"] == 2


def test_fehlende_signatur_findet_nichts_statt_den_nachbarn_zu_treffen() -> None:
    """TradingView zeichnet das Icon neu -> Fehlschlag ohne Klick. Der
    Nachbareintrag ist 'Kopie erstellen...', der ein Skript ANLEGT."""
    entries = [e for e in _menu_entries()["entries"] if e["icon_path"] != RENAME_ICON_PATH]
    item, reason = pine_rename.locate_rename_item(entries)
    assert item is None
    assert reason == "rename_item_not_found"


def test_mehrdeutige_signatur_bricht_ab_statt_den_ersten_zu_nehmen() -> None:
    item, reason = pine_rename.locate_rename_item(_menu_entries(rename_count=2)["entries"])
    assert item is None
    assert reason == "rename_item_ambiguous"


def test_ausgegrauter_menuepunkt_wird_nicht_geklickt() -> None:
    item, reason = pine_rename.locate_rename_item(_menu_entries(rename_disabled=True)["entries"])
    assert item is None
    assert reason == "rename_item_disabled"


def test_verschobene_position_aendert_nichts(monkeypatch) -> None:
    """Der v4-Fall: 'Convert code to v5...' schiebt sich ins Menue und
    verschiebt die Indizes. Live gemessen (8 statt 7 Eintraege). Die
    Signatur traegt trotzdem."""
    entries = _menu_entries()["entries"]
    verschoben = [
        {"index": 0, "icon_path": "M0 0h9", "qa_id": None, "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 70.0}
    ] + [dict(e, index=e["index"] + 1) for e in entries]

    item, reason = pine_rename.locate_rename_item(verschoben)

    assert reason == "ok"
    assert item is not None
    assert item["index"] == 3  # verschoben -- aber ueber das Icon gefunden
