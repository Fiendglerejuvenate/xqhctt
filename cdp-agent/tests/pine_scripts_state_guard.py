"""Zustandsschutz für Cloud-Pine-Skripte -- ersetzt das in mehreren
Live-Testdateien parallel gepflegte `count_before`/`created`/`count_after`-
Bilanzierungsmuster durch EINEN gemeinsamen Baustein (Vorbild
`watchlist_state_guard.py`/`draw_state_guard.py`).

**Feldauswahl betrifft diesen Wächter nicht:** `_list_ids()`
ruft `pine_scripts.pine_list_scripts({})` DIREKT auf, nicht über die Registry
-- `apply_selection()` greift ausschließlich in
`registry_adapters._invoke_tool()`, ein direkter Funktionsaufruf bekommt
deshalb immer die ungefilterte Kernform mit `id`/`editor_name` (nachgeprüft
gegen `tools/field_selection.py` und `tools/registry_adapters.py`, 20.08.2026).

**Die Aufräumung folgt dem Kontostand, nicht der Erfolgsmeldung eines
Tests.** Bisher führte jeder betroffene Test eine eigene `created`-Liste mit
den Namen, die er ANLEGEN ZU HABEN GLAUBTE, und räumte am Ende nur diese ab.
Meldet `pine_save` einen Fehlschlag, hat TradingView aber trotzdem
gespeichert, fällt der Name aus `created` heraus -- das Skript blieb liegen,
band die Editor-Session, und alle folgenden Pine-/Strategy-Tester-Tests
scheiterten reihenweise, weil sich keine unbenutzte Session mehr herstellen
ließ.

`snapshot_ids()` liest das Vorher-Inventar als Abbildung `id -> name`
(`scriptIdPart` -- stabil über die Laufzeit eines Skripts, anders als sein
Name, der sich per Umbenennen ändern kann) statt nur einer Anzahl.
`cleanup_new_test_scripts()`/`cleanup_new_test_scripts_now()` bilden am
Testende die Differenz gegen das AKTUELLE Inventar -- entfernt wird NUR, was
BEIDE Bedingungen erfüllt: neu gegenüber der Vorher-Menge (per ID) UND mit
dem Präfix `zz_test_`. Ein vor dem Testlauf bereits vorhandenes
`zz_test_`-Skript (z. B. ein liegengebliebener Rest, den jemand gerade von
Hand untersucht) gehört damit NICHT zur Differenz und bleibt unangetastet --
alles andere wäre ein "löscht alles mit dem Präfix"-Wächter, kein
Kontostands-Vergleich.

**Der Löschweg entscheidet über die IDENTITÄT, nicht über den Namen.**
Am 30.07.2026 ist auf diesem Weg ein Skript des Nutzers verschwunden,
das kein Testpräfix trug. Ursache war die Bauform: geprüft wurden nur Namen
(exakte Zeile, Text des Bestätigungsdialogs), und Namen sind kein Ausweis --
ein Umbenennen genügt, damit ein fremdes Skript wie ein eigenes Testskript
aussieht. `_delete_test_script_by_exact_name()` verlangt deshalb die
Vorher-Menge und verweigert VOR dem ersten Klick, wenn das Ziel schon vor
diesem Lauf existierte (per ID), wenn sein Name nicht eindeutig einer ID
zuzuordnen ist, oder wenn ihm das `zz_test_`-Präfix fehlt. Die Verweigerung
ist hart -- kein `force`, kein `allow_`. Die Namensprüfungen im Dialog
bleiben zusätzlich bestehen: sie schützen gegen die falsche ZEILE, die
Identitätsprüfung gegen das falsche SKRIPT, und das sind zwei verschiedene
Fehler.

Löscht über denselben, bereits gemessenen Weg wie zuvor (Ctrl+O-Dialog ->
Suche -> exakte Zeile -> echter CDP-Mausklick auf den Entfernen-Knopf ->
Bestätigungsdialog, dessen Text den Zielnamen wörtlich enthalten muss ->
Bestätigen) -- `_delete_test_script_by_exact_name()` steht HIER, nicht mehr
in `test_pine_live_smoke.py`: sowohl die einzelnen Testdateien als auch
dieser gemeinsame Wächter brauchen ihn, und `test_pine_live_smoke.py` selbst
gehört zu den Testdateien, die den Wächter nutzen -- ein Import von hier
zurück nach dort wäre ein Kreis. Die Verlegung ist reine Verschiebung, keine
Neufassung.

**Der Öffnen-Dialog bindet die Editor-Session um:** nach dem Löschen steht
`bound: true` auf dem zuletzt berührten Skript. War das gelöschte Skript das
gebundene, zeigt die Bindung danach ins Leere -- das ist derselbe Zustand
wie nach jedem Testlauf, der schon bisher über diesen Dialog aufräumte,
kein neu eingeführtes Verhalten dieses Wächters. Der jeweils nächste Test
stellt seine eigene Bindung ohnehin selbst her (`_bind_via_rename_menu()`,
unabhängig vom aktuellen Bindungszustand) -- eine ins Leere zeigende Bindung
blockiert deshalb keinen Folgetest.

Kein Lösch-Tool nach außen: Löschen gehört absichtlich nicht zu den
angebotenen Tools (zu riskant für eine dauerhaft angebotene Funktion) -- der
Weg bleibt test-lokal.
"""

from __future__ import annotations

import asyncio
import json
from typing import Optional

from cdp import connection
from tools import pine_common, pine_scripts
from tools.chart_common import resolve_chart_client

TEST_SCRIPT_PREFIX = "zz_test_"


# Klick auf den Skript-Titel-Button öffnet dessen Menü (Speichern/Kopie
# erstellen/Umbenennen/.../Skript öffnen) -- kein `data-name`/`data-qa-id`
# für den Menüpunkt "Skript öffnen" selbst vorhanden (gemessen), deshalb
# `aria-keyshortcuts="Ctrl+O"` als Anker (lokalisierungsunabhängig).
OPEN_TITLE_MENU_EXPRESSION = """
(function () {
  var titleBtn = document.querySelector('[data-qa-id="pine-script-title-button"]');
  if (!titleBtn) return { ok: false, reason: "title_button_not_found" };
  titleBtn.click();
  return { ok: true };
})();
"""


# Der Schließen-Knopf des Öffnen-Dialogs trägt `data-qa-id="close"`, NICHT
# `data-name="close"` -- live gemessen. `data-name` bleibt als Rückfallebene
# stehen, falls TradingView es nachträgt.
CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION = """
(function () {
  var d = document.querySelector('[data-name="open-user-script-dialog"]');
  if (!d) return { ok: true, closed: "already" };
  var b = d.querySelector('[data-qa-id="close"]') || d.querySelector('[data-name="close"]');
  if (!b) return { ok: false, reason: "close_button_not_found" };
  b.click();
  return { ok: true, closed: "clicked" };
})();
"""


async def _resolve_deletable_target(exact_name: str, before_ids: dict[str, str]) -> dict:
    """Entscheidet VOR jedem Klick, ob `exact_name` überhaupt gelöscht werden
    darf -- über die IDENTITÄT des Ziels, nicht über seinen Namen.

    Am 30.07.2026 ist auf diesem Weg ein Skript des Nutzers
    verschwunden, das kein Testpräfix trug. Ein Löschweg, der nur Namen
    prüft, kann nicht zwischen "ein Skript, das dieser Lauf angelegt hat"
    und "ein vorhandenes Skript, das gerade so heißt" unterscheiden -- ein
    Umbenennen genügt, und die Namensprüfung sagt zu allem Ja.

    Drei Bedingungen, alle notwendig:

    - Der Name lässt sich EINDEUTIG einer ID zuordnen. Zwei Skripte gleichen
      Namens sind kein Grund zu raten.
    - Diese ID steht NICHT in der Vorher-Menge. Was den Lauf schon vorfand,
      wird nie gelöscht -- auch dann nicht, wenn es ein Testpräfix trägt.
    - Der Name trägt das Testpräfix.

    Die Verweigerung ist hart: es gibt bewusst kein `force`, kein `allow_`.
    Ein Aufrufer, der ein fremdes Skript löschen will, soll keinen Weg
    finden."""
    current = await _list_ids()
    if current is None:
        return {"ok": False, "reason": "inventory_unreadable"}

    matches = [sid for sid, name in current.items() if name == exact_name]
    if not matches:
        return {"ok": False, "reason": "target_not_in_inventory", "name": exact_name}
    if len(matches) > 1:
        return {"ok": False, "reason": "target_name_ambiguous", "name": exact_name, "ids": sorted(matches)}

    target_id = matches[0]
    if target_id in before_ids:
        return {
            "ok": False,
            "reason": "target_existed_before_run",
            "name": exact_name,
            "id": target_id,
            "known_as": before_ids[target_id],
        }
    if not exact_name.startswith(TEST_SCRIPT_PREFIX):
        return {"ok": False, "reason": "target_without_test_prefix", "name": exact_name, "id": target_id}
    return {"ok": True, "id": target_id}


async def _delete_test_script_by_exact_name(
    client, exact_name: str, *, before_ids: Optional[dict[str, str]]
) -> dict:
    """Löscht GENAU EIN Testskript, das DIESER LAUF angelegt hat. Test-lokal,
    KEIN Produkt-Tool -- Löschen gehört absichtlich nicht zu den angebotenen
    Tools (zu riskant für eine dauerhaft angebotene Funktion).

    `before_ids` ist Pflicht, nicht optional: ohne Vorher-Menge gibt es
    keinen Begriff von "hat dieser Lauf angelegt", und dann wird nicht
    gelöscht (`AssertionError`, kein stiller Default). Die eigentliche
    Zulässigkeitsprüfung steht in `_resolve_deletable_target()` und läuft
    VOR dem ersten Klick.

    Weg danach: Ctrl+O-Dialog -> nach `exact_name` suchen -> Zeile mit EXAKT
    passendem Text (kein Teilstring-Treffer) -> deren
    `[data-name="remove-button"]` -> Bestätigungsdialog, dessen eigener
    Text `exact_name` wörtlich enthalten MUSS, sonst wird abgebrochen
    (Sicherheitsnetz gegen die falsche Zeile) -- erst dann
    `data-qa-id="yes-btn"` (hier: 'Löschen'; im "Ungespeicherte
    Änderungen"-Dialog bedeutet derselbe `data-qa-id`-Wert 'Speichern' --
    deshalb bestätigt dieser Code NUR nach dem Text-Abgleich, nie blind).

    Die beiden Prüfungen decken verschiedene Fehler ab und ersetzen einander
    nicht: die Identitätsprüfung schützt gegen das falsche SKRIPT, die
    Namensprüfungen im Dialog gegen die falsche ZEILE."""
    before_ids = _require_before_ids(before_ids)

    allowed = await _resolve_deletable_target(exact_name, before_ids)
    if not allowed.get("ok"):
        return allowed

    if not await pine_common.ensure_editor_open(client):
        return {"ok": False, "reason": "editor_not_available"}

    await client.evaluate(OPEN_TITLE_MENU_EXPRESSION)
    await asyncio.sleep(1.0)
    opened = await client.evaluate(
        """(function(){var item=document.querySelector('[aria-keyshortcuts="Ctrl+O"]'); """
        """if(!item) return {ok:false, reason:"open_item_not_found"}; item.click(); return {ok:true};})()"""
    )
    if not opened.get("ok"):
        return opened
    await asyncio.sleep(1.5)

    typed = await client.evaluate(f"""
    (function(){{
      var dlg = document.querySelector('[data-name="open-user-script-dialog"]');
      var input = dlg ? dlg.querySelector('input') : null;
      if (!input) return {{ok:false, reason:"search_input_not_found"}};
      input.focus();
      var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(input, {json.dumps(exact_name)});
      input.dispatchEvent(new Event('input', {{bubbles:true}}));
      return {{ok:true}};
    }})()
    """)
    if not typed.get("ok"):
        return typed
    await asyncio.sleep(1.0)

    located = await client.evaluate(f"""
    (function(){{
      var target = {json.dumps(exact_name)};
      var items = document.querySelectorAll('[data-name="open-script-dialog-item-name"]');
      for (var i = 0; i < items.length; i++) {{
        if (items[i].textContent.trim() === target) {{
          var row = items[i].parentElement.parentElement;
          var btn = row.querySelector('[data-name="remove-button"]');
          if (!btn) return {{ok:false, reason:"remove_button_not_found"}};
          var rect = btn.getBoundingClientRect();
          return {{ok:true, x: rect.x + rect.width / 2, y: rect.y + rect.height / 2}};
        }}
      }}
      return {{ok:false, reason:"exact_row_not_found"}};
    }})()
    """)
    if not located.get("ok"):
        await client.evaluate(CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION)
        return located

    x, y = located["x"], located["y"]
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await client.call(
        "Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1}
    )
    await client.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})
    await asyncio.sleep(1.0)

    dialog_check = await client.evaluate(f"""
    (function(){{
      var dlg = document.querySelector('[data-name="confirm-dialog"]');
      if (!dlg) return {{ok:false, reason:"confirm_dialog_not_found"}};
      var text = dlg.textContent || "";
      return {{
        ok:true,
        contains_target: text.indexOf({json.dumps(exact_name)}) !== -1,
        has_yes_btn: !!dlg.querySelector('[data-qa-id="yes-btn"]'),
      }};
    }})()
    """)
    if not dialog_check.get("ok") or not dialog_check.get("contains_target") or not dialog_check.get("has_yes_btn"):
        # Sicherheitsnetz: bei JEDER Abweichung NICHTS bestätigen, stattdessen abbrechen.
        await client.evaluate(
            """(function(){var d=document.querySelector('[data-name="confirm-dialog"]'); """
            """var b=d?d.querySelector('[data-qa-id="no-btn"]'):null; if(b) b.click();})()"""
        )
        return {"ok": False, "reason": "delete_confirm_mismatch", "detail": dialog_check}

    confirmed = await client.evaluate(
        """(function(){var d=document.querySelector('[data-name="confirm-dialog"]'); """
        """var b=d?d.querySelector('[data-qa-id="yes-btn"]'):null; if(!b) return {ok:false}; b.click(); return {ok:true};})()"""
    )
    await asyncio.sleep(1.0)

    await client.evaluate(CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION)
    return {"ok": bool(confirmed.get("ok"))}


async def _list_ids() -> Optional[dict[str, str]]:
    result = await pine_scripts.pine_list_scripts({})
    if not result.get("ok"):
        return None
    # Feld heißt `editor_name` (vorher `name`) und darf null sein --
    # der Wächter vergleicht gegen exakte Testnamen, ein `None` trifft nie zu
    # und darf hier nicht als leerer Treffer durchgehen.
    return {s["id"]: (s["editor_name"] or "") for s in result["data"]["scripts"]}


async def snapshot_ids() -> Optional[dict[str, str]]:
    """Liest das Cloud-Skript-Inventar als Abbildung `id -> name` -- die
    Vorher-Menge trägt IDs, nicht nur eine Anzahl. `None` bei einem
    Lesefehlschlag (dann gibt es keinen Diff-Bezugspunkt für diesen
    Testlauf, keinen Absturz)."""
    return await _list_ids()


def snapshot_ids_now() -> Optional[dict[str, str]]:
    """Sync-Fassung für Testkörper außerhalb eines offenen Clients --
    eigener Event-Loop plus Verbindungsschluss."""
    async def scenario() -> Optional[dict[str, str]]:
        try:
            return await snapshot_ids()
        finally:
            await connection.close_all()

    return asyncio.run(scenario())


def _require_before_ids(before_ids: Optional[dict[str, str]]) -> dict[str, str]:
    """Gemeinsamer Wächter-Kontrakt für beide Cleanup-Varianten: ein fehlender
    Ausgangszustand darf nie zu `before_count == after_count == None` und
    damit zu einem stillen Grün führen. Diese Funktion läuft ausschließlich
    im Teardown, NACH dem eigentlichen Testkörper -- von hier aus lässt sich
    nicht mehr feststellen, ob der Testkörper inzwischen etwas angelegt hat.
    Ein `pytest.skip()` wäre deshalb hier falsch: Teardown-Code läuft auch
    nach einer bereits gerissenen Assertion, ein Skip an dieser Stelle würde
    einen echten Fehlschlag stumm überdecken. Der einzig sichere Weg ist ein
    sichtbarer Fehlschlag. Aufrufer, die das vermeiden wollen, prüfen ihren
    Snapshot direkt nach der Aufnahme, bevor irgendetwas angelegt wird --
    dort (und nur dort) ist ein `pytest.skip()` sicher, weil garantiert noch
    nichts entstanden ist."""
    if before_ids is None:
        raise AssertionError(
            "Kontostands-Waechter ohne lesbaren Ausgangszustand aufgerufen -- "
            "der Aufrufer haette direkt nach dem Snapshot-Versuch abbrechen muessen, "
            "bevor irgendetwas angelegt wurde"
        )
    return before_ids


async def cleanup_new_test_scripts(client, before_ids: Optional[dict[str, str]]) -> dict:
    """Entfernt Skripte, die seit `before_ids` neu entstanden sind UND das
    `zz_test_`-Präfix tragen -- unabhängig davon, ob ihr Name in einer
    testeigenen `created`-Liste stand. Folgt damit dem Kontostand, nicht der
    Erfolgsmeldung des Speicherns.

    Liest den Endzustand gepollt zurück (Server-Roundtrip nach dem Löschen,
    dieselbe Fehlerklasse wie an anderen Stellen des Projekts). Liefert
    `{"before_count", "after_count", "removed": [namen], "left_over": [ids],
    "skipped": bool}` -- `left_over` sind neue IDs, die trotz Diff nicht
    entfernt wurden (kein `zz_test_`-Präfix oder ein fehlgeschlagener
    Löschversuch)."""
    before_ids = _require_before_ids(before_ids)
    before_count = len(before_ids)

    current = await _list_ids()
    if current is None:
        return {"before_count": before_count, "after_count": None, "removed": [], "left_over": None, "skipped": True}

    new_ids = set(current) - set(before_ids)
    to_remove = {sid: current[sid] for sid in new_ids if current[sid].startswith(TEST_SCRIPT_PREFIX)}

    await pine_common.cancel_unsaved_changes_dialog(client)
    removed_ids: set[str] = set()
    removed_names: list[str] = []
    for sid, name in to_remove.items():
        result = await _delete_test_script_by_exact_name(client, name, before_ids=before_ids)
        if result.get("ok"):
            removed_ids.add(sid)
            removed_names.append(name)
        await asyncio.sleep(0.5)

    after_ids: Optional[dict[str, str]] = None
    for _attempt in range(5):
        after_ids = await _list_ids()
        if after_ids is not None and len(after_ids) == before_count:
            break
        await asyncio.sleep(1.0)

    left_over = sorted(new_ids - removed_ids)
    return {
        "before_count": before_count,
        "after_count": len(after_ids) if after_ids is not None else None,
        "removed": sorted(removed_names),
        "left_over": left_over,
        "skipped": False,
    }


def cleanup_new_test_scripts_now(before_ids: Optional[dict[str, str]]) -> dict:
    """Sync-Fassung für die Teardown-Blöcke der betroffenen Testdateien: holt
    sich selbst einen Client, räumt auf und liest den Endzustand zurück --
    ein einziger Aufruf ersetzt das bisherige Trio aus `created`-Liste,
    `_cleanup()`/`_delete_test_script_by_exact_name()`-Aufrufen und
    manuellem `count_after`-Polling.

    Wirft SOFORT, ohne jeden Verbindungsversuch, wenn `before_ids is None`
    -- s. `_require_before_ids()`-Docstring."""
    before_ids = _require_before_ids(before_ids)

    async def scenario() -> dict:
        try:
            client, _config, failure = await resolve_chart_client({})
            if failure is not None:
                return {
                    "before_count": len(before_ids),
                    "after_count": None,
                    "removed": [],
                    "left_over": None,
                    "skipped": True,
                    "reason": "client_unavailable",
                }
            return await cleanup_new_test_scripts(client, before_ids)
        finally:
            await connection.close_all()

    return asyncio.run(scenario())
