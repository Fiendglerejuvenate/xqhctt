# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Zustandsschutz: löst eine Editor-Session, die an TradingViews anonymen
Entwurfs-Slot gebunden ist, wieder ab -- ergänzt `pine_editor_guard.py`
(Inhalt/Offen-Zu-Zustand) um den Bindungszeiger, den dieser bisher nicht
anfasst. Eigenes Modul statt Erweiterung von `pine_editor_guard.py`, weil die
Sicherheitsprüfung (Identität der gebundenen Kennung gegen
`pine_list_scripts`) und die Menüführung eigenes Gewicht tragen -- derselbe
Schnitt wie bei `dialog_guard.py`/`draw_state_guard.py` neben
`chart_state_guard.py`.

Die Pine-Tool-Gruppe (`pine_create_editor_template -> pine_set_editor_source -> pine_compile_and_add_to_chart`) legt bei
einem noch nie gespeicherten Entwurf ein Cloud-Objekt an, das TradingView als
Entwurf klassifiziert -- nicht als "gespeichertes Skript" -- und bindet die
Editor-Session daran. Der Editor trägt danach zugleich ungespeicherte
Änderungen. Dieser Zustand überlebt den Testlauf, weil kein Produkt-Tool ihn
abbaut: `pine_create_editor_template` verweigert bei einer gebundenen Session mit
ungespeicherten Änderungen zu Recht den Dienst (`unsaved_changes_in_editor`),
und diese Verweigerung bleibt unangetastet. Der Abbau hier läuft deshalb
NICHT über ein Produkt-Tool, sondern über denselben Menüweg, den
`tools/pine_new.py` für den ungebundenen Fall bereits geht (Titelmenü "Neu
erstellen" -> Typ -> ggf. "Nicht speichern"), hier nur für eine GEBUNDENE
Session ausgeführt und mit einer eigenen Sicherheitsprüfung davor.

**Die Sicherheitsprüfung ist der Kern dieses Bausteins.** Sie entscheidet VOR
dem ersten Klick -- kein Menü wird auch nur geöffnet, wenn sie verweigert:

- Editor nicht offen -> `editor_not_open`, nichts gelesen, nichts geklickt
  (kein erzwungenes Öffnen für Tests ausserhalb der Pine-Gruppe).
- Session nicht gebunden -> `not_bound`, nichts zu tun.
- Gebundene Kennung steht im AKTUELLEN `pine_list_scripts`-Inventar ->
  `bound_to_known_script`, NICHTS wird geklickt -- das ist ein echtes,
  gespeichertes Skript, möglicherweise eines des Nutzers.
- Inventar nicht lesbar -> `inventory_unreadable`, NICHTS wird geklickt (kein
  stiller Default in die gefährliche Richtung).
- Nur wenn die Kennung im Inventar FEHLT (der anonyme Entwurfs-Slot), läuft
  der Abbau.

Die Kennung wird dabei nicht festgeschrieben -- sie ist kontogebunden und in
einem anderen Konto eine andere. Geprüft wird ausschliesslich gegen das zur
Laufzeit gelesene Inventar (`pine_scripts_state_guard.snapshot_ids()`,
derselbe Baustein wie beim Skript-Kontostand, kein eigener Lesevorgang).

**Der Dialog erscheint nicht bei jedem Durchgang** (gemessen): mal zeigt
TradingView nach der Menüauswahl den `warning-dialog` mit "Nicht speichern",
mal löst sich die Bindung direkt, ohne dass ein Dialog im Poll-Fenster
sichtbar wird. Beide Wege führen zum selben Ergebnis. Deshalb wird auf den
ZUSTAND gewartet (`bound: false`), nicht auf das Erscheinen des Dialogs und
nicht auf einen festen Fristablauf.

Kein eigener JS-Baustein: Menü-Öffnen, Untermenü-Lokalisierung und der
"Nicht speichern"-Klick sind bereits als benannte Konstanten in
`tools/pine_new.py` geladen (dieselben Bausteine, die das Produkt-Tool für
den ungebundenen Fall nutzt) -- hier nur mit anderer Vorbedingung
wiederverwendet, kein Nachbau.
"""

from __future__ import annotations

import asyncio
import warnings
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from pine_scripts_state_guard import snapshot_ids
from tools import pine_common, pine_new

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Fenster fuer "Dialog erscheint" ODER "Bindung loest sich direkt" -- beides
# gemessen schwankend (s. Moduldocstring), deshalb grosszuegig bemessen statt
# auf einen festen Fristablauf verlassen.
DISSOLVE_POLL_INTERVAL = 0.3
DISSOLVE_POLL_ATTEMPTS = 20


async def resolve_pine_anonymous_binding(client, *, sleep: _Sleep = None) -> dict:
    """Löst die Editor-Session vom anonymen Entwurfs-Slot, falls sie daran
    gebunden ist -- die Sicherheitsprüfung läuft VOR jedem Klick, s.
    Moduldocstring. Wirft nie, meldet stattdessen `checked`/`resolved` mit
    Begründung (`reason`)."""
    if not await pine_common.is_editor_open(client):
        return {"checked": False, "resolved": False, "reason": "editor_not_open"}

    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return {"checked": True, "resolved": False, "reason": "binding_state_check_failed", "detail": binding}
    if not binding.get("bound"):
        return {"checked": True, "resolved": False, "reason": "not_bound"}

    script_id = binding.get("script_id")
    known_ids = await snapshot_ids()
    if known_ids is None:
        return {"checked": True, "resolved": False, "reason": "inventory_unreadable", "script_id": script_id}
    if script_id in known_ids:
        return {
            "checked": True,
            "resolved": False,
            "reason": "bound_to_known_script",
            "script_id": script_id,
            "known_as": known_ids[script_id],
        }

    # Ab hier: die Kennung steht in KEINER Liste gespeicherter Skripte -- der
    # anonyme Entwurfs-Slot. Erst jetzt der erste Klick.
    sleeper = sleep or asyncio.sleep
    outcome = await _dissolve_via_new_menu(client, sleeper)
    outcome["checked"] = True
    outcome["script_id"] = script_id
    return outcome


async def _dissolve_via_new_menu(client, sleeper) -> dict:
    """Fährt denselben Menüweg wie `tools/pine_new.py` (Titelmenü "Neu
    erstellen" -> Indikator, echter Mauskontakt) -- hier für eine GEBUNDENE
    Session, deshalb ausserhalb des Produkt-Tools (das verweigert genau
    diesen Fall bewusst, s. Moduldocstring). Wartet danach auf `bound:false`,
    beantwortet einen ggf. erscheinenden `warning-dialog` mit "Nicht
    speichern" -- verwirft nur den lokalen Editor-Text des anonymen
    Entwurfs, nichts, was in `pine_list_scripts` stünde."""
    menu_state = await client.evaluate(pine_new.MENU_ITEM_COUNT_EXPRESSION)
    if not menu_state.get("ok"):
        return {"resolved": False, "reason": "menu_state_check_failed", "detail": menu_state}
    if menu_state.get("count", 0) == 0:
        opened = await client.evaluate(pine_new.OPEN_TITLE_MENU_EXPRESSION)
        if not opened.get("ok"):
            return {"resolved": False, "reason": "title_menu_failed", "detail": opened}
        for _attempt in range(pine_new.MENU_POLL_ATTEMPTS):
            await sleeper(pine_new.MENU_POLL_INTERVAL)
            menu_state = await client.evaluate(pine_new.MENU_ITEM_COUNT_EXPRESSION)
            if menu_state.get("count", 0) > 0:
                break
        if menu_state.get("count", 0) == 0:
            return {"resolved": False, "reason": "title_menu_did_not_open"}

    trigger = await client.evaluate(pine_new.TRIGGER_RECT_EXPRESSION)
    if not trigger.get("ok"):
        return {"resolved": False, "reason": "new_menu_trigger_not_found", "detail": trigger}

    # Untermenue oeffnet nur bei echtem Mauskontakt, kein synthetisches .click().
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": trigger["x"], "y": trigger["y"]})

    item_expression = render_js(
        "pine_new_menu_submenu_locate",
        CONTAINER_ID=safe_string(trigger.get("aria_controls") or ""),
        SCRIPT_TYPE=safe_string("indicator"),
    )
    item: dict = {"ok": False, "reason": "not_polled"}
    for _attempt in range(pine_new.SUBMENU_POLL_ATTEMPTS):
        await sleeper(pine_new.SUBMENU_POLL_INTERVAL)
        item = await client.evaluate(item_expression)
        if item.get("ok"):
            break
    if not item.get("ok"):
        return {"resolved": False, "reason": "new_menu_item_not_found", "detail": item}

    # Die Auswahl selbst braucht ebenfalls echten Mauskontakt.
    await keyboard.click_at(client, item["x"], item["y"])

    dialog_handled = False
    for _attempt in range(DISSOLVE_POLL_ATTEMPTS):
        await sleeper(DISSOLVE_POLL_INTERVAL)

        binding_now = await pine_common.get_binding_state(client)
        if binding_now.get("ok") and not binding_now.get("bound"):
            return {"resolved": True, "dialog_handled": dialog_handled}

        if dialog_handled:
            continue

        dialog = await pine_common.is_unsaved_changes_dialog_open(client)
        if not dialog.get("present"):
            continue
        if dialog.get("dialog_type") != "warning-dialog":
            # Unerwarteter Dialogtyp -- NIE beantworten, sicher schliessen.
            await pine_common.cancel_unsaved_changes_dialog(client)
            return {"resolved": False, "reason": "unexpected_dialog", "dialog_type": dialog.get("dialog_type")}

        discard = await client.evaluate(pine_new.DISCARD_UNSAVED_DIALOG_EXPRESSION)
        if discard.get("ok"):
            dialog_handled = True

    return {"resolved": False, "reason": "binding_still_present_after_wait"}


async def safe_resolve_pine_anonymous_binding(client) -> dict:
    """`resolve_pine_anonymous_binding()`, aber wirft nie -- fuer den
    Teardown-Pfad der Live-Fixture (best-effort Aufraeumen, dieselbe
    Fehlerklasse wie bei den uebrigen Waechtern in `chart_state_guard.py`)."""
    try:
        return await resolve_pine_anonymous_binding(client)
    except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
        return {"checked": None, "resolved": False, "reason": "exception", "error": str(exc)}


def warn_if_unresolved(pine_binding: dict) -> None:
    """Meldet ueber `warnings.warn`, wenn eine erkannte anonyme Bindung NICHT
    aufgeloest werden konnte -- raeumt nie eine Ausnahme aus, dieselbe
    "Waechter statt Anklaeger"-Haltung wie bei den uebrigen Waechtern in
    `chart_state_guard.py`. `bound_to_known_script`/`not_bound` sind kein
    Anlass zur Warnung -- eine echte, gespeicherte Session bleibt unberuehrt."""
    if not pine_binding.get("checked") or pine_binding.get("resolved"):
        return
    if pine_binding.get("reason") in ("not_bound", "bound_to_known_script"):
        return
    warnings.warn(
        "Pine-Editor-Session war nach dem Testlauf an einen anonymen Entwurf "
        f"gebunden (script_id={pine_binding.get('script_id')!r}) und liess sich nicht "
        f"aufloesen -- Grund: {pine_binding.get('reason')!r}. Der naechste Testlauf "
        "startet damit ggf. wieder gesperrt.",
        stacklevel=2,
    )
