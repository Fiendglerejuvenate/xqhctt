"""Live-Regressionstests: TradingViews ZWEITER "Ungespeicherte
Aenderungen"-Dialog.

Eigenes Modul statt Anbau an `test_pine_live_smoke.py` (bereits ueber 1260
Zeilen) oder an `test_pine_binding_live_smoke.py` (das gehoert dem
Bindungszustand) -- hier geht es um die Dialog-Erkennung.

**Gemessener Befund (25.07.2026, live reproduziert):** neben dem bekannten
`[data-name="confirm-dialog"]` ("Dieses Script speichern, bevor Sie es
hinzufuegen?", erscheint vor dem Hinzufuegen zum Chart) gibt es einen zweiten
Dialog derselben Klasse:

    [data-name="warning-dialog"]
    "Das Script speichern, bevor Sie ein neues oeffnen?"
    ok-btn = "Speichern" | dontSave-btn = "Nicht speichern" | cancel-btn = "Abbrechen"

**Ausloeser, reproduzierbar gemessen:** bei ungespeicherten Aenderungen im
Oeffnen-Dialog (`[data-name="open-user-script-dialog"]`) ein Skript
auswaehlen. NICHT ausgeloest wird er vom blossen Oeffnen dieses Dialogs und
auch nicht von `pine_get_script_source` (das liest ueber die facade-API und
fasst den Editor gar nicht an).

**Warum das gefaehrlich war:** `pine_common.is_unsaved_changes_dialog_open()`
kannte nur den `confirm-dialog` und meldete `present:false`, waehrend der
`warning-dialog` sichtbar offenstand. Damit lief `pine_save`s Absicherung
gegen einen ueberlagernden Speichern-Dialog fuer ihn ins Leere -- und dessen
ERSTER Knopf ist "Speichern", nicht "Abbrechen". Der Dialog ist zudem modal:
nachfolgende Klicks liefen wirkungslos ins Leere, solange er offenstand.

Ausschliesslich eigene `zz_test_`-Skripte auf dem Testlayout (aBcDeFgH), nie
ein Bestandsskript. Ein normaler Testlauf ueberspringt diese Datei. Manuell
anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_dialogs_live_smoke.py
"""

from __future__ import annotations

import asyncio
import json
import secrets

import pytest

from cdp import connection
from tools import pine_common, pine_save, pine_scripts, pine_source
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import (
    CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION as _CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION,
    OPEN_TITLE_MENU_EXPRESSION as _OPEN_TITLE_MENU_EXPRESSION,
    cleanup_new_test_scripts_now,
    snapshot_ids_now,
)
from test_pine_live_smoke import _bind_via_rename_menu

pytestmark = pytest.mark.live

# Menuepunkt "Skript oeffnen..." -- ueber `aria-keyshortcuts` verankert, weil
# der Eintrag kein `data-name`/`data-qa-id` traegt (gemessen 23.07.2026,
# identisch zu `_delete_test_script_by_exact_name()`).
_CLICK_OPEN_ITEM_EXPRESSION = (
    """(function(){var i=document.querySelector('[aria-keyshortcuts="Ctrl+O"]'); """
    """if(!i) return {ok:false, reason:"open_item_not_found"}; i.click(); return {ok:true};})()"""
)

_OPEN_DIALOG_PRESENT_EXPRESSION = (
    """(function(){return {ok:true, present: !!document.querySelector("""
    """'[data-name="open-user-script-dialog"]')};})()"""
)


def _search_expression(name: str) -> str:
    return f"""
    (function(){{
      var dlg = document.querySelector('[data-name="open-user-script-dialog"]');
      var input = dlg ? dlg.querySelector('input') : null;
      if (!input) return {{ok:false, reason:"search_input_not_found"}};
      input.focus();
      var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(input, {json.dumps(name)});
      input.dispatchEvent(new Event('input', {{bubbles:true}}));
      return {{ok:true}};
    }})()
    """


def _locate_row_expression(name: str) -> str:
    return f"""
    (function(){{
      var target = {json.dumps(name)};
      var items = document.querySelectorAll('[data-name="open-script-dialog-item-name"]');
      for (var i = 0; i < items.length; i++) {{
        if (items[i].textContent.trim() === target) {{
          var r = items[i].getBoundingClientRect();
          return {{ok:true, x: r.x + r.width / 2, y: r.y + r.height / 2}};
        }}
      }}
      return {{ok:false, reason:"exact_row_not_found", count: items.length}};
    }})()
    """


async def _real_click(client, x: float, y: float) -> None:
    """Echter Mausklick -- ein DOM-`click()` auf die Zeile loest die Auswahl
    im Oeffnen-Dialog nicht aus (gemessen, gleiche Klasse wie der Fokus-Klick
    vor Ctrl+S in `pine_save.py`)."""
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await client.call(
        "Input.dispatchMouseEvent",
        {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
    )
    await client.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})


def test_live_warning_dialog_wird_erkannt_und_blockiert_pine_save(protected_chart_state) -> None:
    """Der beim Skript-Auswaehlen erscheinende `warning-dialog`
    wird als "Ungespeicherte Aenderungen"-Dialog ERKANNT, `pine_save` bricht
    daraufhin ab, ohne irgendetwas zu klicken, und der Abbrechen-Weg trifft
    dessen `cancel-btn` (nicht `ok-btn` = "Speichern", nicht `dontSave-btn`).

    Vor dem Fix meldete die Pruefung hier `present:false` -- `pine_save`
    haette seinen realen Fokus-Klick gegen einen modal ueberlagernden Dialog
    gesetzt, dessen erster Knopf in die Cloud schreibt."""
    test_name = f"zz_test_dialog_{secrets.token_hex(4)}"
    base_source = f'//@version=6\nindicator("{test_name}")\nplot(close)\n'
    changed_source = f'//@version=6\nindicator("{test_name}")\nplot(open)\n// ungespeichert\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def scenario() -> tuple[dict, dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure

                await pine_common.ensure_editor_open(client)
                await pine_source.pine_set_editor_source({"source": base_source})
                # Ausgangsbindung bindungszustand-unabhaengig herstellen
                # (s. `test_pine_binding_live_smoke.py`-Modulkommentar).
                bind_result = await _bind_via_rename_menu(client, test_name)

                # Ungespeicherte Aenderung -- ohne sie erscheint kein Dialog.
                await pine_source.pine_set_editor_source({"source": changed_source})
                await asyncio.sleep(0.8)

                # Oeffnen-Dialog, eigenes Skript suchen und auswaehlen
                await client.evaluate(_OPEN_TITLE_MENU_EXPRESSION)
                await asyncio.sleep(0.8)
                await client.evaluate(_CLICK_OPEN_ITEM_EXPRESSION)

                # Gepollt statt fest gewartet: in einer laengeren Sitzung
                # braucht der Oeffnen-Dialog erkennbar laenger als 2s, und
                # eine zu frueh befuellte Suchbox filtert gar nicht (der
                # Testlauf sah dann alle 11 Vorschau-Eintraege statt des
                # eigenen -- gleiche Fehlerklasse wie POST_CTRL_S_POLL_* in
                # `pine_save.py`).
                for _attempt in range(20):
                    await asyncio.sleep(0.3)
                    present = await client.evaluate(_OPEN_DIALOG_PRESENT_EXPRESSION)
                    if present.get("present"):
                        break

                row = {"ok": False, "reason": "not_polled"}
                for _attempt in range(20):
                    typed = await client.evaluate(_search_expression(test_name))
                    if not typed.get("ok"):
                        await asyncio.sleep(0.3)
                        continue
                    await asyncio.sleep(0.4)
                    row = await client.evaluate(_locate_row_expression(test_name))
                    if row.get("ok"):
                        break
                if row.get("ok"):
                    await _real_click(client, row["x"], row["y"])
                    await asyncio.sleep(2.5)

                # KERNMESSUNGEN
                dialog_state = await pine_common.is_unsaved_changes_dialog_open(client)
                save_result = await pine_save.pine_save({"name": test_name})
                cancel_result = await pine_common.cancel_unsaved_changes_dialog(client)
                await asyncio.sleep(1.5)
                after_cancel = await pine_common.is_unsaved_changes_dialog_open(client)

                # Aufraeumen der eigenen Oberflaeche (Tests
                # schliessen ihre Dialoge selbst)
                await client.evaluate(_CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION)
                await asyncio.sleep(1.0)

                return bind_result, row, dialog_state, save_result, (cancel_result | after_cancel)
            finally:
                await connection.close_all()

        bind_result, row, dialog_state, save_result, cancel_and_after = asyncio.run(scenario())

        assert bind_result["ok"] is True and bind_result["status"] == "saved_new", bind_result
        assert row.get("ok") is True, row

        # Beleg 1: der Dialog wird ueberhaupt gesehen -- und als der richtige Typ.
        assert dialog_state.get("ok") is True, dialog_state
        assert dialog_state.get("present") is True, dialog_state
        assert dialog_state.get("dialog_type") == "warning-dialog", dialog_state

        # Beleg 2: pine_save fasst bei offenem Dialog NICHTS an.
        assert save_result["ok"] is False, save_result
        assert save_result["status"] == "unsaved_changes_dialog_already_open", save_result
        assert save_result["data"]["dialog_type"] == "warning-dialog", save_result

        # Beleg 3: der Abbrechen-Weg schliesst ihn tatsaechlich (und trifft
        # damit `cancel-btn`, nicht den Speichern-Knopf -- sonst waere der
        # Dialog zwar auch weg, aber es waere gespeichert worden; genau das
        # prueft Beleg 4).
        assert cancel_and_after.get("closed") == "clicked", cancel_and_after
        assert cancel_and_after.get("present") is False, cancel_and_after

        # Beleg 4: in der Cloud steht weiterhin der urspruengliche Stand --
        # kein Speichern-Knopf wurde getroffen.
        async def readback_scenario() -> dict:
            try:
                return await pine_scripts.pine_get_script_source({"name": test_name})
            finally:
                await connection.close_all()

        open_result = asyncio.run(readback_scenario())
        assert open_result["ok"] is True, open_result
        read_source = open_result["data"]["source"].replace("\r\n", "\n")
        assert "ungespeichert" not in read_source, read_source
    finally:
        async def close_stray_dialogs_scenario() -> dict:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                # Beide Dialoge best-effort schliessen -- nie ueber Speichern --
                # BEVOR der Kontostands-Waechter den Ctrl+O-Dialog fuer sein
                # eigenes Aufraeumen braucht.
                await pine_common.cancel_unsaved_changes_dialog(client)
                await asyncio.sleep(0.5)
                closed = await client.evaluate(_CLOSE_OPEN_SCRIPT_DIALOG_EXPRESSION)
                await asyncio.sleep(0.5)
                return closed
            finally:
                await connection.close_all()

        asyncio.run(close_stray_dialogs_scenario())

        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup
