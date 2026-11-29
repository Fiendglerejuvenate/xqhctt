# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`pine_create_copy_from_script` ohne echten Browser.

Reiner Kontrollfluss: welche Prüfung in welcher Reihenfolge greift, welche
Abbruchgründe welche Ergebnisse liefern, und ob die Bewertung der Skriptliste
nach dem Kopieren jede der vier verlangten Aussagen wirklich einfordert.
`pine_common`- und `pine_bind`-Bausteine mit eigener interner Mechanik
(`get_binding_state_stable`, `ensure_editor_open`, `bind_to_target`) werden
direkt gepatcht -- deren Verhalten ist an anderer Stelle abgedeckt.
`pine_save.complete_naming_dialog()` ebenfalls: derselbe, bereits getestete
Baustein, kein Nachbau seiner Tipp-/Bestätigen-Logik hier."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_copy, pine_save

TARGET_ID = "USER;target123"
COPY_ID = "USER;copy456"
OTHER_ID = "USER;other999"

# Der ECHTE Icon-Vektorpfad des "Kopie erstellen..."-Eintrags, am 02.08.2026
# aus dem laufenden Titelmenü ausgelesen (Index 1). Nicht nachgebaut: seine
# SHA1-Kurzsignatur MUSS `COPY_ICON_SIGNATURE` ergeben, sonst prüfen alle
# anderen Tests dieser Datei an einem Phantom vorbei.
COPY_ICON_PATH = (
    "M9 6.5c0-.83.67-1.5 1.5-1.5h11c.83 0 1.5.67 1.5 1.5v11c0 .83-.67 1.5-1.5 1.5h-11A1.5 1.5 0 0 1 9 17.5v-11Zm1.5"
    "-.5a.5.5 0 0 0-.5.5v11c0 .28.22.5.5.5h11a.5.5 0 0 0 .5-.5v-11a.5.5 0 0 0-.5-.5h-11Zm-4 4a.5.5 0 0 0-.5.5v11c0 "
    ".28.22.5.5.5h11a.5.5 0 0 0 .5-.5V20h1v1.5c0 .83-.67 1.5-1.5 1.5h-11A1.5 1.5 0 0 1 5 21.5v-11C5 9.67 5.67 9 6.5 "
    "9H8v1H6.5Z"
)

# Der Nachbareintrag "Umbenennen..." -- er steht im echten Menü direkt unter
# "Kopie erstellen..." und würde das Original umbenennen statt es zu kopieren.
RENAME_ICON_PATH = (
    "M16.73 6.56a2.5 2.5 0 0 1 3.54 0l1.17 1.17a2.5 2.5 0 0 1 0 3.54l-.59.58-9 9-1 1-.14.15H6v-4.7l.15-.15 1-1 9-9 "
    ".58-.59Zm2.83.7a1.5 1.5 0 0 0-2.12 0l-.23.24 3.29 3.3.23-.24a1.5 1.5 0 0 0 0-2.12l-1.17-1.17Zm.23 4.24L16.5 "
    "8.2l-8.3 8.3 3.3 3.3 8.3-8.3Zm-9 9L7.5 17.2l-.5.5V21h3.3l.5-.5Z"
)


def _menu_entries(copy_disabled: bool = False, copy_count: int = 1) -> dict:
    """Antwort von `pine_title_menu_items` -- nachgebildet nach dem am
    02.08.2026 gemessenen Titelmenü (Speichern, Kopie, Umbenennen, ...)."""
    entries = [
        {"index": 0, "icon_path": "M0 0h1", "qa_id": None, "key_shortcuts": "Ctrl+S", "has_popup": None, "disabled": True, "x": 100.0, "y": 100.0},
    ]
    for i in range(copy_count):
        entries.append(
            {
                "index": 1 + i,
                "icon_path": COPY_ICON_PATH,
                "qa_id": None,
                "key_shortcuts": None,
                "has_popup": None,
                "disabled": copy_disabled,
                "x": 100.0,
                "y": 130.0 + 30 * i,
            }
        )
    entries.append(
        {"index": 1 + copy_count, "icon_path": RENAME_ICON_PATH, "qa_id": None, "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 200.0}
    )
    entries.append(
        {"index": 2 + copy_count, "icon_path": "M0 0h3", "qa_id": "move-to-bottom", "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 230.0}
    )
    return {"ok": True, "entries": entries}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_copy, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


def _scripts(target_name: str = "zz_test_quelle", other_name: str = "bestandsskript_x") -> list[dict]:
    return [
        {"id": TARGET_ID, "editor_name": target_name, "code_name": "code_quelle", "version": "1.0", "modified": 1},
        {"id": OTHER_ID, "editor_name": other_name, "code_name": other_name, "version": "5.0", "modified": 2},
    ]


def _scripts_nach_kopie(copy_name: str = "zz_test_kopie") -> list[dict]:
    """Der Soll-Zustand: Quelle unverändert, Kopie unter neuer ID, Bestand +1.
    Der Code-Name der Kopie ist derselbe wie der der Quelle (gemessen)."""
    return _scripts() + [
        {"id": COPY_ID, "editor_name": copy_name, "code_name": "code_quelle", "version": "1.0", "modified": 3}
    ]


def _patch_common_defaults(monkeypatch, *, bound_name: str | None, bound_id: str | None = TARGET_ID) -> None:
    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    binding_value = {
        "ok": True,
        "bound": bound_name is not None,
        "script_id": bound_id if bound_name else None,
        "script_name": bound_name,
        "script_title": bound_name,
    }

    async def fake_get_binding_state_stable(_client, *, sleep=None):
        return dict(binding_value)

    monkeypatch.setattr(pine_copy.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    monkeypatch.setattr(pine_copy.pine_common, "get_binding_state_stable", fake_get_binding_state_stable)


def _patch_binding_sequence(monkeypatch, zustaende: list[dict]) -> None:
    """Bindungszustände der Reihe nach -- vor dem Klick zeigt die Session auf
    die Quelle, danach auf die Kopie."""
    folge = iter(zustaende)
    letzter: dict = {}

    async def fake_get_binding_state_stable(_client, *, sleep=None):
        nonlocal letzter
        letzter = dict(next(folge, letzter))
        return letzter

    monkeypatch.setattr(pine_copy.pine_common, "get_binding_state_stable", fake_get_binding_state_stable)


def _patch_dialog(monkeypatch, ok: bool = True) -> None:
    async def fake_complete_naming_dialog(_client, name, *, sleep=None, status="saved_new"):
        return {
            "ok": ok,
            "status": status if ok else "not_confirmed_saved",
            "data": {"name": name, "editor_name": name, "code_name": "code_quelle", "saved": ok},
            "warnings": [],
            "side_effects": ["pine_skript_in_cloud_gespeichert"] if ok else [],
        }

    monkeypatch.setattr(pine_save, "complete_naming_dialog", fake_complete_naming_dialog)


def _erfolgs_client(copy_name: str = "zz_test_kopie") -> ScriptedClient:
    return ScriptedClient(
        [
            {"ok": True, "scripts": _scripts()},  # Vorab-Listing
            {"ok": True, "count": 1},  # Menü schon offen
            _menu_entries(),  # Titelmenü
            {"ok": True, "present": True},  # Namensdialog erschienen
            {"ok": True, "scripts": _scripts_nach_kopie(copy_name)},  # Verifikations-Listing
        ]
    )


# -- Parameter-Validierung ----------------------------------------------------


def test_copy_lehnt_fehlendes_target_ab() -> None:
    result = asyncio.run(pine_copy.pine_create_copy_from_script({"new_name": "x"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_copy_lehnt_fehlenden_new_name_ab() -> None:
    result = asyncio.run(pine_copy.pine_create_copy_from_script({"target": "x"}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Verweigerungsfälle vor jedem Klick ---------------------------------------


def test_copy_lehnt_unbekannte_quelle_ab(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "scripts": _scripts()}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_gibt_es_nicht", "new_name": "x"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "target_not_found"
    assert client.calls == []


def test_copy_verweigert_namenskollision_ohne_jeden_klick(monkeypatch) -> None:
    """Der Zielname ist bereits vergeben -- Abbruch VOR jedem Editor-/
    Menü-Kontakt. `client.expressions` trägt nur die eine Listing-Lesung."""
    client = ScriptedClient([{"ok": True, "scripts": _scripts(other_name="zz_test_schon_da")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script(
            {"target": "zz_test_quelle", "new_name": "zz_test_schon_da"}, sleep=_no_sleep
        )
    )

    assert result["ok"] is False
    assert result["status"] == "new_name_already_exists"
    assert result["data"]["existing_script_id"] == OTHER_ID
    assert result["warnings"], result
    assert client.calls == []
    assert len(client.expressions) == 1, client.expressions


def test_copy_bricht_ab_wenn_bindungszustand_nicht_lesbar(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch, bound_name=None)

    async def fake_binding_unreadable(_client, *, sleep=None):
        return {"ok": False, "reason": "facade_not_found"}

    monkeypatch.setattr(pine_copy.pine_common, "get_binding_state_stable", fake_binding_unreadable)

    client = ScriptedClient([{"ok": True, "scripts": _scripts()}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_quelle", "new_name": "zz_test_kopie"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"


def test_copy_bricht_ab_wenn_umbindung_scheitert(monkeypatch) -> None:
    """Die Session hängt an einem ANDEREN Skript, `bind_to_target()`
    scheitert -- kein Klick. Der Menüpunkt kopiert immer das GEBUNDENE
    Skript, ein Klick hätte hier ein fremdes vervielfältigt."""
    _patch_common_defaults(monkeypatch, bound_name="ein_anderes_skript", bound_id="USER;fremd")

    async def fake_bind_to_target(_client, _name, *, sleep=None):
        return {"ok": False, "status": "script_not_found", "data": {}}

    monkeypatch.setattr(pine_copy.pine_bind, "bind_to_target", fake_bind_to_target)

    client = ScriptedClient([{"ok": True, "scripts": _scripts()}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_quelle", "new_name": "zz_test_kopie"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "bind_failed"
    assert client.calls == []


def test_copy_bricht_ab_wenn_nach_umbindung_immer_noch_falsch_gebunden(monkeypatch) -> None:
    _patch_common_defaults(monkeypatch, bound_name="immer_noch_falsch", bound_id="USER;fremd")

    async def fake_bind_to_target(_client, _name, *, sleep=None):
        return {"ok": True, "status": "bound", "data": {}}

    monkeypatch.setattr(pine_copy.pine_bind, "bind_to_target", fake_bind_to_target)

    client = ScriptedClient([{"ok": True, "scripts": _scripts()}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_quelle", "new_name": "zz_test_kopie"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "not_bound_to_target"
    assert client.calls == []


# -- Erfolgspfad ---------------------------------------------------------------


def test_copy_erfolgreich_bereits_gebunden(monkeypatch) -> None:
    _patch_binding_sequence(
        monkeypatch,
        [
            {"ok": True, "bound": True, "script_id": TARGET_ID, "script_name": "zz_test_quelle", "script_title": "zz_test_quelle"},
            # Nach dem Kopieren: neue ID, `script_title` LEER -- live so
            # gemessen (02.08.2026), deshalb hier auch so.
            {"ok": True, "bound": True, "script_id": COPY_ID, "script_name": "zz_test_kopie", "script_title": None},
        ],
    )

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    monkeypatch.setattr(pine_copy.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    _patch_dialog(monkeypatch)

    client = _erfolgs_client()
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_quelle", "new_name": "zz_test_kopie"}, sleep=_no_sleep)
    )

    assert result["ok"] is True, result
    assert result["status"] == "copied"
    assert result["data"]["source_script_id"] == TARGET_ID
    assert result["data"]["copy_script_id"] == COPY_ID
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 3
    # Der Code-Name wird NICHT mitgeändert -- Kopie und Original tragen
    # denselben (gemessen 02.08.2026).
    assert result["data"]["code_name"] == "code_quelle"
    assert client.calls, "es muss geklickt worden sein"


def test_copy_meldet_fehlschlag_wenn_die_bindung_nicht_mitgeht(monkeypatch) -> None:
    """Die Kopie steht in der Liste, die Session hängt aber weiter an der
    Quelle -- ein anschließendes tv_pine_save träfe das Original. Als
    Fehlschlag melden, und dabei sagen, dass die Kopie existiert."""
    _patch_binding_sequence(
        monkeypatch,
        [
            {"ok": True, "bound": True, "script_id": TARGET_ID, "script_name": "zz_test_quelle", "script_title": "zz_test_quelle"},
            {"ok": True, "bound": True, "script_id": TARGET_ID, "script_name": "zz_test_quelle", "script_title": "zz_test_quelle"},
        ],
    )

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    monkeypatch.setattr(pine_copy.pine_common, "ensure_editor_open", fake_ensure_editor_open)
    _patch_dialog(monkeypatch)

    client = _erfolgs_client()
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        pine_copy.pine_create_copy_from_script({"target": "zz_test_quelle", "new_name": "zz_test_kopie"}, sleep=_no_sleep)
    )

    assert result["ok"] is False
    assert result["status"] == "binding_not_moved_to_copy"
    assert result["data"]["copy_script_id"] == COPY_ID
    assert result["warnings"], result


# -- Der Menüpunkt und sein Icon-Anker ----------------------------------------


def test_fixture_pfad_ergibt_die_produktionssignatur() -> None:
    """Wächter: der gemessene Icon-Pfad MUSS die Konstante ergeben, gegen die
    `pine_create_copy_from_script` live sucht. Schlägt er fehl, prüfen alle
    anderen Tests dieser Datei an einem Phantom vorbei -- und niemand merkt
    es."""
    assert pine_copy.icon_signature(COPY_ICON_PATH) == pine_copy.COPY_ICON_SIGNATURE


def test_kopie_und_umbenennen_tragen_verschiedene_signaturen() -> None:
    """Beide Pfade sind live gemessen. Wären sie gleich, könnte keine
    Signatur die beiden Nachbarn auseinanderhalten -- und der Fehlgriff
    benennt das Original um, statt es zu kopieren."""
    assert pine_copy.icon_signature(COPY_ICON_PATH) != pine_copy.icon_signature(RENAME_ICON_PATH)


def test_menuepunkt_wird_ueber_die_icon_signatur_gefunden() -> None:
    item, reason = pine_copy.locate_copy_item(_menu_entries()["entries"])
    assert reason == "ok"
    assert item is not None
    assert item["index"] == 1


def test_fehlende_signatur_findet_nichts_statt_den_nachbarn_zu_treffen() -> None:
    """TradingView zeichnet das Icon neu -> Fehlschlag ohne Klick. Der
    Nachbareintrag ist 'Umbenennen...', der das Original umbenennt."""
    entries = [e for e in _menu_entries()["entries"] if e["icon_path"] != COPY_ICON_PATH]
    item, reason = pine_copy.locate_copy_item(entries)
    assert item is None
    assert reason == "copy_item_not_found"


def test_mehrdeutige_signatur_bricht_ab_statt_den_ersten_zu_nehmen() -> None:
    item, reason = pine_copy.locate_copy_item(_menu_entries(copy_count=2)["entries"])
    assert item is None
    assert reason == "copy_item_ambiguous"


def test_ausgegrauter_menuepunkt_wird_nicht_geklickt() -> None:
    item, reason = pine_copy.locate_copy_item(_menu_entries(copy_disabled=True)["entries"])
    assert item is None
    assert reason == "copy_item_disabled"


def test_verschobene_position_aendert_nichts() -> None:
    """Der v4-Fall: 'Convert code to v5...' schiebt sich ins Menü und
    verschiebt die Indizes (live gemessen: einmal 8, einmal 7 Einträge). Die
    Signatur trägt trotzdem."""
    entries = _menu_entries()["entries"]
    verschoben = [
        {"index": 0, "icon_path": "M0 0h9", "qa_id": None, "key_shortcuts": None, "has_popup": None, "disabled": False, "x": 100.0, "y": 70.0}
    ] + [dict(e, index=e["index"] + 1) for e in entries]

    item, reason = pine_copy.locate_copy_item(verschoben)

    assert reason == "ok"
    assert item is not None
    assert item["index"] == 2


# -- Die Bewertung der Skriptliste nach dem Kopieren ---------------------------
#
# Jede der vier verlangten Aussagen bekommt einen eigenen Rot-Nachweis: ohne
# sie ginge genau ein falscher Zustand als Erfolg durch.


def _bewerte(scripts: list[dict], new_name: str = "zz_test_kopie") -> tuple:
    return pine_copy.evaluate_copy_listing(
        scripts, target="zz_test_quelle", new_name=new_name, target_id=TARGET_ID, before_count=2
    )


def test_bewertung_nimmt_den_sollzustand_an() -> None:
    entry, reason = _bewerte(_scripts_nach_kopie())
    assert reason == "ok"
    assert entry is not None and entry["id"] == COPY_ID


def test_bewertung_verlangt_genau_ein_skript_mehr() -> None:
    """Bestand unverändert -- es ist nichts entstanden."""
    entry, reason = _bewerte(_scripts())
    assert entry is None
    assert reason == "count_mismatch"


def test_bewertung_lehnt_zwei_zusaetzliche_skripte_ab() -> None:
    zwei_mehr = _scripts_nach_kopie() + [
        {"id": "USER;ueberraschung", "editor_name": "noch_eins", "code_name": "x", "version": "1.0", "modified": 4}
    ]
    entry, reason = _bewerte(zwei_mehr)
    assert entry is None
    assert reason == "count_mismatch"


def test_bewertung_lehnt_fehlenden_zielnamen_ab() -> None:
    """Ein Skript ist entstanden, aber nicht unter dem verlangten Namen --
    etwa weil TradingViews Vorbelegung ('<Name> kopieren') stehen blieb."""
    falsch_benannt = _scripts_nach_kopie("zz_test_quelle kopieren")
    entry, reason = _bewerte(falsch_benannt)
    assert entry is None
    assert reason == "copy_not_found"


def test_bewertung_lehnt_doppelten_zielnamen_ab() -> None:
    doppelt = _scripts_nach_kopie() + [
        {"id": "USER;zwilling", "editor_name": "zz_test_kopie", "code_name": "x", "version": "1.0", "modified": 4}
    ]
    entry, reason = _bewerte(doppelt)
    assert entry is None
    # Zwei gleichnamige heben zugleich die Bestandszahl -- die erste Prüfung
    # greift zuerst; entscheidend ist, dass es KEIN Erfolg ist.
    assert reason in ("count_mismatch", "copy_name_ambiguous")


def test_bewertung_erkennt_umbenennung_statt_kopie() -> None:
    """Der gefährlichste Fehlgriff: der Nachbarmenüpunkt 'Umbenennen...' hat
    getroffen. Dann trägt die QUELL-ID den neuen Namen.

    Der Rot-Nachweis (Prüfung 3 testweise entfernt) zeigte: der Fall fiele
    auch dann nicht durch, weil Prüfung 4 die Quelle unter ihrem alten Namen
    verlangt und sie dort nicht mehr findet -- der Grund hieße nur
    `source_changed`. Dieser Test belegt also die richtige DIAGNOSE, nicht
    erst die Abwehr; die ist doppelt ausgelegt."""
    umbenannt = [
        {"id": TARGET_ID, "editor_name": "zz_test_kopie", "code_name": "code_quelle", "version": "1.0", "modified": 3},
        _scripts()[1],
        {"id": "USER;fremd", "editor_name": "irgendwas", "code_name": "y", "version": "1.0", "modified": 4},
    ]
    entry, reason = _bewerte(umbenannt)
    assert entry is None
    assert reason == "source_renamed_instead_of_copied"


def test_bewertung_erkennt_verschwundene_quelle() -> None:
    ohne_quelle = [
        _scripts()[1],
        {"id": COPY_ID, "editor_name": "zz_test_kopie", "code_name": "code_quelle", "version": "1.0", "modified": 3},
        {"id": "USER;fremd", "editor_name": "irgendwas", "code_name": "y", "version": "1.0", "modified": 4},
    ]
    entry, reason = _bewerte(ohne_quelle)
    assert entry is None
    assert reason == "source_changed"
