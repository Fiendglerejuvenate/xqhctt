# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`pine_delete_script`: ein gespeichertes Pine-Skript endgueltig loeschen --
die einzige unumkehrbare Aktion dieser Tool-Gruppe. Es gibt keinen
Papierkorb: TradingViews eigene Rueckfrage sagt "permanent loeschen ... Sie
werden hierbei auch den Zugang zu dem Quellcode verlieren".

**Der Weg wurde gemessen, nicht angenommen (02.08.2026):**

- Das **Titelmenue des Editors hat keinen Loeschpunkt.** Seine sieben
  Eintraege sind Speichern, Kopie erstellen, Umbenennen, Aenderungen
  verwerfen, move-to-bottom, Neu erstellen, Oeffnen -- alle einzeln
  ausgelesen.
- Geloescht wird im **Oeffnen-Dialog**, je Zeile ueber
  `[data-name="remove-button"]` (sprachunabhaengig; sein `title` ist mit
  "Entfernen" lokalisiert und wird nicht ausgewertet).
- Der Klick loescht noch nichts, sondern oeffnet
  `[data-name="confirm-dialog"]` mit `yes-btn`/`no-btn`.

**Drei Gitter vor dem endgueltigen Klick, jedes fuer sich ein Abbruchgrund:**

1. `confirm` muss ausdruecklich gesetzt sein -- wie bei den uebrigen
   destruktiven Tools des Projekts (`draw_remove_all_drawings`,
   `watchlist_delete_entire_list`).
2. Der Zielname muss in der Bibliothek GENAU EINMAL vorkommen. Zwei
   gleichnamige Skripte (gemessen: etwa
   `uptrend_V0_dws`/`uptrend_v0_dws`) sind ein Abbruchgrund, kein Ratefall --
   verglichen wird exakt, ohne Teilstring und ohne Gross-/Kleinschreibung
   zu ignorieren.
3. **Der Text der Rueckfrage muss den Zielnamen enthalten.** TradingView
   nennt darin das betroffene Skript; steht dort ein anderer Name, wird
   `no-btn` geklickt und abgebrochen. Das ist die letzte Stelle, an der ein
   falsch getroffener Knopf noch folgenlos bleibt.

Verifiziert wird ueber `pine_list_scripts` vorher/nachher: die Ziel-ID ist
verschwunden UND der Bestand genau um eins kleiner. Faellt eines von beidem
anders aus, meldet das Tool `ok:false` -- auch dann, wenn TradingView
selbst keinen Fehler zeigte.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import pine_bind, pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeSkip, tool

LIST_SCRIPTS_EXPRESSION = load_js("pine_scripts_list")
CONFIRM_STATE_EXPRESSION = load_js("pine_delete_confirm_state")

# Die Rueckfrage erscheint nach dem Klick nicht sofort -- gepollt statt fest
# gewartet, dieselbe Groessenordnung wie in `pine_save.py`.
CONFIRM_POLL_INTERVAL = 0.3
CONFIRM_POLL_ATTEMPTS = 10

# Nach dem Bestaetigen braucht die Bibliothek einen Server-Roundtrip, bis der
# Eintrag verschwunden ist.
VERIFY_POLL_INTERVAL = 0.4
VERIFY_POLL_ATTEMPTS = 12

# Poll auf die gefilterte Trefferzeile, statt nach fester Frist
# genau einmal zu lesen. Die Liste des Oeffnen-Dialogs ist virtualisiert und
# wird nach dem Tippen in die Suche neu aufgebaut; wer zu frueh liest, sieht
# eine Zeile OHNE `title`-Attribut und haelt das gesuchte Skript fuer
# abwesend. Live gemessen: `script_not_visible` mit `visible_names: [""]`
# fuer ein Skript, das nachweislich in der Bibliothek stand.
SEARCH_POLL_INTERVAL = 0.3
SEARCH_POLL_ATTEMPTS = 15

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def _read_scripts(client) -> Optional[list[dict]]:
    result = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
    if not result.get("ok"):
        return None
    return result.get("scripts", [])


async def _click_confirm(client, button: str) -> dict:
    return await client.evaluate(render_js("pine_delete_confirm_click", BUTTON=button))


@tool(
    name="tv_pine_delete_script",
    description=(
        "Löscht ein gespeichertes Pine-Skript ENDGUELTIG -- es gibt keinen "
        "Papierkorb und keinen Weg zurück, auch nicht zum Quelltext. "
        "'name' ist der Editor-Name (der Eintrag in der Bibliothek) und muss "
        "dort GENAU EINMAL vorkommen; bei zwei gleichnamigen Skripten bricht "
        "das Tool ab, statt zu raten. 'confirm' muss ausdrücklich gesetzt "
        "sein, sonst passiert nichts. Gelöscht wird über den "
        "Entfernen-Knopf im Öffnen-Dialog; TradingViews Rückfrage wird nur "
        "dann bestätigt, wenn ihr Text den Zielnamen nennt -- steht dort ein "
        "anderer Name, wird abgebrochen. Verifiziert danach über "
        "pine_list_scripts: die Ziel-ID ist weg und der Bestand genau um eins "
        "kleiner. Lässt den Editor offen."
    ),
    side_effects=(
        "LOESCHT ein Pine-Skript endgültig aus der TradingView-Cloud "
        "(unumkehrbar, kein Papierkorb); öffnet dafür den Pine-Editor und "
        "TradingViews Öffnen-Dialog und schließt den Dialog danach wieder; "
        "ohne confirm=True wird nichts geklickt und nichts gelöscht"
    ),
    smoke=SmokeSkip(
        reason=(
            "löscht unumkehrbar ein Skript des Nutzers -- in keinem "
            "generischen Konformitätslauf aufrufbar; geprüft wird gegen "
            "eigens angelegte zz_test_-Skripte"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, script_id, before_count und "
        "after_count; status 'deleted' bei Erfolg. Auf die gefilterte "
        "Trefferliste des Öffnen-Dialogs wird gepollt (sie baut sich nach "
        "dem Tippen in die Suche neu auf) -- 'script_not_visible' meldet das "
        "Tool erst, wenn die Zeile über das ganze Fenster ausbleibt, und "
        "nennt dann search_poll_attempts"
    ),
    params=(
        Param("name", str, required=True, description="Editor-Name des Skripts (Eintrag in der Bibliothek)"),
        Param("confirm", bool, description="Muss True sein -- ohne diese Bestätigung wird nichts gelöscht"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def pine_delete_script(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    if overrides.get("confirm") is not True:
        return build_result(
            False,
            "confirmation_required",
            data={"name": name},
            warnings=[
                "Loeschen ist unumkehrbar -- ohne confirm=True wird nichts geklickt. "
                "TradingView haelt keinen Papierkorb vor, auch der Quelltext ist danach weg."
            ],
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    sleeper = sleep or asyncio.sleep

    async with chart_lock():
        scripts = await _read_scripts(client)
        if scripts is None:
            return build_result(False, "list_scripts_failed", data={"name": name})

        before_count = len(scripts)
        # Feld heisst `editor_name` (vorher `name`) -- geloescht
        # wird ueber den Bibliothekseintrag, also den Editor-Namen.
        treffer = [s for s in scripts if (s.get("editor_name") or "").strip() == name]
        if not treffer:
            return build_result(False, "script_not_found", data={"name": name, "before_count": before_count})
        if len(treffer) > 1:
            return build_result(
                False,
                "ambiguous_script",
                data={"name": name, "matches": [s["id"] for s in treffer]},
                warnings=[
                    f"'{name}' kommt {len(treffer)}-mal in der Bibliothek vor -- "
                    "welches gemeint ist, entscheidet dieses Tool nicht. Nichts geloescht."
                ],
            )
        script_id = treffer[0]["id"]

        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        opened = await _ensure_open_dialog(client, sleeper)
        if not opened.get("ok"):
            return build_result(False, opened.get("reason", "open_dialog_failed"), data={"name": name})

        # Die Trefferliste des Dialogs ist virtualisiert -- ohne Suche steht
        # ein Skript weiter unten gar nicht im DOM und waere nicht klickbar.
        # Auf das Ergebnis der Suche wird gepollt (s. SEARCH_POLL_ATTEMPTS),
        # nicht fest gewartet.
        await client.evaluate(render_js("pine_open_dialog_search", NAME=safe_string(name)))

        try:
            return await _delete_with_open_dialog(client, name, script_id, before_count, sleeper)
        finally:
            await client.evaluate(pine_bind.DIALOG_CLOSE_EXPRESSION)


async def _ensure_open_dialog(client, sleeper) -> dict:
    """Stellt den Oeffnen-Dialog her -- wiederverwendet `pine_bind`s Weg
    (Titelmenue -> "Oeffnen"), statt ihn nachzubauen."""
    state = await client.evaluate(pine_bind.DIALOG_STATE_EXPRESSION)
    if state.get("present"):
        return {"ok": True}
    menu = await client.evaluate(pine_bind.MENU_OPEN_EXPRESSION)
    if not menu.get("ok"):
        return {"ok": False, "reason": "title_menu_failed"}
    await sleeper(0.6)
    item = await client.evaluate(pine_bind.MENU_ITEM_CLICK_EXPRESSION)
    if not item.get("ok"):
        return {"ok": False, "reason": item.get("reason", "open_item_not_found")}
    await sleeper(1.5)
    state = await client.evaluate(pine_bind.DIALOG_STATE_EXPRESSION)
    return {"ok": True} if state.get("present") else {"ok": False, "reason": "open_dialog_not_present"}


async def _delete_with_open_dialog(client, name: str, script_id: str, before_count: int, sleeper) -> dict:
    # Poll statt EINEM Blick nach fester Frist. Der Baustein klickt
    # ausschliesslich bei GENAU EINEM Namenstreffer -- solange die gefilterte
    # Liste noch im Aufbau ist, liefert er `script_not_visible` und hat nichts
    # angefasst. Ein Poll darueber ist damit ungefaehrlich: es wird hoechstens
    # einmal geklickt, naemlich in der Runde, die den Treffer sieht.
    #
    # `ambiguous_script` laeuft bewusst mit ins Fenster: gleichnamige Skripte
    # sind vom Aufrufer bereits ausgeschlossen (Trefferpruefung gegen die
    # Skriptliste), zwei Zeilen im Dialog sind hier also ein Renderzustand,
    # kein Sachverhalt. Bleibt es bis zum Ende dabei, entscheidet der letzte
    # gelesene Zustand -- gemeldet wird dann er, nicht ein beschoenigter.
    clicked = {"ok": False, "reason": "search_poll_never_ran"}
    for _attempt in range(SEARCH_POLL_ATTEMPTS):
        await sleeper(SEARCH_POLL_INTERVAL)
        clicked = await client.evaluate(render_js("pine_delete_click_remove", NAME=safe_string(name)))
        if clicked.get("ok"):
            break
    if not clicked.get("ok"):
        return build_result(
            False,
            clicked.get("reason", "remove_click_failed"),
            data={"name": name, "detail": clicked, "search_poll_attempts": SEARCH_POLL_ATTEMPTS},
            warnings=[
                "Der Entfernen-Knopf wurde nicht eindeutig getroffen -- NICHTS geloescht. "
                f"Die gefilterte Trefferliste wurde ueber {SEARCH_POLL_ATTEMPTS} Runden "
                f"({SEARCH_POLL_ATTEMPTS * SEARCH_POLL_INTERVAL:.1f}s) beobachtet."
            ],
        )

    confirm_state = {}
    for _ in range(CONFIRM_POLL_ATTEMPTS):
        await sleeper(CONFIRM_POLL_INTERVAL)
        confirm_state = await client.evaluate(CONFIRM_STATE_EXPRESSION)
        if confirm_state.get("present"):
            break
    if not confirm_state.get("present"):
        return build_result(
            False,
            "confirm_dialog_did_not_appear",
            data={"name": name},
            warnings=["Die Rueckfrage blieb aus -- nicht bestaetigt, Zustand unklar. Bestand pruefen."],
        )

    # Letztes Gitter: TradingView nennt das betroffene Skript im Text der
    # Rueckfrage. Steht dort ein anderer Name, wird abgebrochen statt geklickt.
    if name not in (confirm_state.get("text") or ""):
        await _click_confirm(client, "no-btn")
        return build_result(
            False,
            "confirm_dialog_names_other_script",
            data={"name": name, "dialog_text": confirm_state.get("text", "")},
            warnings=[
                "Die Rueckfrage nennt nicht das angeforderte Skript -- abgebrochen "
                "(no-btn geklickt), NICHTS geloescht."
            ],
        )

    confirmed = await _click_confirm(client, "yes-btn")
    if not confirmed.get("ok"):
        await _click_confirm(client, "no-btn")
        return build_result(False, confirmed.get("reason", "confirm_click_failed"), data={"name": name})

    for _ in range(VERIFY_POLL_ATTEMPTS):
        await sleeper(VERIFY_POLL_INTERVAL)
        scripts = await _read_scripts(client)
        if scripts is None:
            continue
        if not any(s["id"] == script_id for s in scripts):
            if len(scripts) != before_count - 1:
                return build_result(
                    False,
                    "unexpected_script_count",
                    data={
                        "name": name,
                        "script_id": script_id,
                        "before_count": before_count,
                        "after_count": len(scripts),
                    },
                    warnings=[
                        "Das Zielskript ist weg, aber der Bestand passt nicht -- "
                        "es hat sich mehr geaendert als dieser eine Eintrag."
                    ],
                    side_effects=["pine_skript_geloescht"],
                )
            return build_result(
                True,
                "deleted",
                data={
                    "name": name,
                    "script_id": script_id,
                    "before_count": before_count,
                    "after_count": len(scripts),
                },
                side_effects=["pine_skript_geloescht"],
            )

    return build_result(
        False,
        "still_present_after_confirm",
        data={"name": name, "script_id": script_id, "before_count": before_count},
        warnings=[
            "Nach dem Bestaetigen stand der Eintrag im vollen Zeitfenster noch in der "
            "Bibliothek -- Zustand unklar, Bestand selbst pruefen."
        ],
    )
