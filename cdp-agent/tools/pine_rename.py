# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`pine_rename_editor_name`: ein bereits gespeichertes Pine-Skript umbenennen -- Ziel und
neuer Name als Pflichtargumente, nie ein Wirken auf das, woran die Session
gerade zufaellig haengt.

**Warum ein eigenes Ziel-Argument, nicht der Bindungszustand:** der Menuepunkt
"Umbenennen..." im Skript-Titelmenue wirkt auf die AKTUELLE Bindung der
Editor-Session. Ein Aufrufer, der nur "benenne X um" meint, darf sich nicht
darauf verlassen, dass die Session zufaellig an X haengt -- sonst benennt der
Menuepunkt ein anderes, gerade gebundenes Skript um. `pine_rename_editor_name` steuert
sein Ziel deshalb selbst an: ist die Session bereits an `target` gebunden,
wird direkt umbenannt; ist sie es nicht, stellt `pine_bind.bind_to_target()`
(dieselbe Mechanik wie `tv_pine_open_script_in_editor`, hier wiederverwendet statt nachgebaut)
zuerst die Bindung her. In jedem Fall wird VOR dem Klick auf "Umbenennen..."
der Bindungszustand gelesen und nur geklickt, wenn er GENAU auf `target`
zeigt -- ein Lesefehler oder eine abweichende Bindung bricht ab, kein
`force`, kein `allow_`.

**Nur der Editor-Name, nie der Code:** TradingView fuehrt fuer ein Skript zwei
getrennte Namen. Der EDITOR-NAME ist der Bibliothekseintrag -- was im
Oeffnen-Dialog steht, und was dieses Tool aendert. Der CODE-NAME ist der
Titel im `strategy()`/`indicator()`/`library()`-Aufruf -- was der Chart in
der Legende zeigt; ihn aendert `tools/pine_code_name.py` ueber
`tv_pine_rename_code_name`.

Bis zum 02.08.2026 setzte dieses Tool beide in einem Aufruf, mit der
Begruendung, sie sollten nie auseinanderlaufen. Das war eine Bevormundung:
TradingView erlaubt zwei verschiedene Namen ausdruecklich, und welche
Notation der Nutzer waehlt, ist seine Sache. Der Code-Eingriff war zudem
defekt -- er griff starr auf Zeile 2 zu und scheiterte an jedem Skript mit
Lizenzkopf, also praktisch allen (`line2_title_not_found`, live gemessen).

**Namenskollision wird VOR jedem Klick abgewiesen:** existiert `new_name`
bereits unter einer anderen Skript-ID in der Bibliothek, bricht der Aufruf
ab, ohne das Titelmenue ueberhaupt zu oeffnen.

**Der Menuepunkt wird ueber sein ICON erkannt, nicht ueber seinen Text und
nicht ueber seine Position:** "Umbenennen..." traegt weder `data-name` noch
`data-qa-id` noch ein Tastenkuerzel; sein `aria-label` existiert, ist aber
lokalisiert. Sprachunabhaengig ist allein der Vektorpfad seines Icons --
gemessen am 31.07.2026 durch Sprachumstellung an derselben Oberflaeche, in
de_DE und en identisch (s. `RENAME_ICON_SIGNATURE`). Ein Positionsanker
schied im selben Messlauf aus: der Eintrag "Convert code to v5..." erscheint
nur bei Pine-v4-Skripten und verschiebt alles hinter sich, das Menue hatte
einmal 8 und einmal 7 Eintraege. Steht die Signatur nicht GENAU einmal im
Menue, wird nicht geklickt -- der Nachbareintrag ist "Kopie erstellen...",
der ein zusaetzliches Skript anlegt.

**Verifikation nach dem Umbenennen misst die Wirkung, nicht den
Nebeneffekt:** `complete_naming_dialog()`s eigenes `ok` entscheidet NICHT
mehr ueber Erfolg oder Fehlschlag -- es haengt an `unsaved` im Editor, einem
Anzeigezustand, der dem "Umbenennen..."-Dialog gemessen langsamer nachzieht,
als das dortige Beobachtungsfenster erwartet. Massgeblich ist stattdessen die
tatsaechliche Wirkung: `pine_rename_editor_name` pollt `pine_list_scripts` mit EIGENEN Konstanten (s.
`RENAME_VERIFY_POLL_*` unten -- die von `pine_save` geerbten Werte bleiben
dort fuer den Ctrl+S-Pfad unangetastet), bis der Eintrag mit der VORHER
festgehaltenen Skript-ID den neuen Namen traegt. Traegt er ihn: `ok:true`,
auch wenn `complete_naming_dialog()` `not_confirmed_saved` meldete (dessen
Rueckgabewert bleibt zur Diagnose in `data` erhalten). Traegt er ihn nach
dem vollen Fenster nicht, oder taucht der neue Name unter einer ANDEREN
Skript-ID auf, oder aendert sich die Bestandszahl: Fehlschlag mit eigenem
Status -- eine Umbenennung, die in Wahrheit ein zweites Skript angelegt hat,
gilt nie als Erfolg.

**Der Editor bleibt am Ende offen** (Festlegung vom
02.08.2026) -- der Nutzer soll am Bildschirm sehen, was passiert ist.
Geschlossen wird ueber `tv_ui_close_panel(panel="pine-editor")`, ein eigener
Vorgang.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js

from . import pine_bind, pine_common, pine_save
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .menu_icons import icon_signature, locate_single_by_signature
from .registry import Param, SmokeSkip, tool

LIST_SCRIPTS_EXPRESSION = load_js("pine_scripts_list")
MENU_ITEM_COUNT_EXPRESSION = load_js("pine_title_menu_item_count")
OPEN_TITLE_MENU_EXPRESSION = load_js("pine_open_dialog_menu_open")
TITLE_MENU_ITEMS_EXPRESSION = load_js("pine_title_menu_items")

# Erkennungsmerkmal des "Umbenennen..."-Eintrags: SHA1 (12 Stellen) ueber die
# aneinandergehaengten `d`-Attribute seiner Icon-Pfade. Gemessen am
# 31.07.2026 am laufenden Titelmenue, in de_DE und en IDENTISCH -- der
# Eintrag traegt selbst weder `data-name` noch `data-qa-id` noch ein
# Tastenkuerzel, und sein `aria-label` ist lokalisiert.
#
# Bricht dieses Merkmal durch ein TradingView-Redesign, findet
# `_locate_rename_item()` nichts und der Aufruf endet mit
# `rename_item_not_found` -- ein Fehlschlag ohne Klick, nicht ein Klick auf
# den falschen Eintrag. Der Nachbareintrag waere "Kopie erstellen...", der
# ein zusaetzliches Skript anlegt.
RENAME_ICON_SIGNATURE = "dbad49e3a0be"

# Titel-Menue TOGGELT bei wiederholtem Klick -- erst pruefen, ob schon offen.
MENU_POLL_INTERVAL = 0.2
MENU_POLL_ATTEMPTS = 15

# Eigene Poll-Konstanten fuer die Erfolgspruefung NACH dem Bestaetigen des
# Umbenennen-Dialogs -- bewusst NICHT die von `pine_save` geerbten Werte
# (dort fuer den Ctrl+S-Pfad kalibriert, bleiben dort unangetastet).
# Gewartet wird auf die Bestaetigung eines Zustands (Skript-ID traegt den
# neuen Namen in `pine_list_scripts`), nicht auf den Ablauf einer Frist.
RENAME_VERIFY_POLL_INTERVAL = 0.3
RENAME_VERIFY_POLL_ATTEMPTS = 20

_Sleep = Optional[Callable[[float], Awaitable[None]]]


def locate_rename_item(entries: list[dict]) -> tuple[Optional[dict], str]:
    """Sucht den "Umbenennen..."-Eintrag ueber seine Icon-Signatur.
    Liefert `(eintrag, grund)` -- `eintrag` ist None, wenn nicht GENAU ein
    Treffer feststeht.

    Die Auswahl selbst liegt seit 02.08.2026 als
    `menu_icons.locate_single_by_signature()` in einem geteilten Baustein --
    `tv_pine_create_copy_from_script` braucht denselben Vorgang mit einer
    anderen Signatur. Hier bleibt nur die Übersetzung des generischen Grundes
    in die Statuscodes dieses Werkzeugs; sie sind unverändert, damit ein
    Fehlschlag weiterhin den gesuchten Menüpunkt benennt."""
    item, reason = locate_single_by_signature(entries, RENAME_ICON_SIGNATURE)
    if item is None:
        return None, f"rename_item_{reason}"
    return item, "ok"


@tool(
    name="tv_pine_rename_editor_name",
    description=(
        "Benennt ein bereits gespeichertes Pine-Skript um -- 'target' (aktueller "
        "Name) und 'new_name' sind beide Pflicht. Steuert die Bindung selbst an: "
        "ist die Session nicht bereits an 'target' gebunden, wird zuerst über "
        "TradingViews Öffnen-Dialog dorthin gebunden (dieselbe Mechanik wie "
        "tv_pine_open_script_in_editor). Vor dem Klick auf 'Umbenennen...' wird der Bindungszustand "
        "erneut gelesen -- zeigt er nicht GENAU auf 'target', bricht das Tool ab, "
        "ok:false, kein Klick. Existiert 'new_name' bereits unter einer anderen "
        "Skript-ID, bricht das Tool ebenfalls ab, ohne das Menü zu öffnen. "
        "Ändert AUSSCHLIESSLICH den EDITOR-NAMEN -- so heißt das Skript in "
        "TradingViews Bibliothek und im Öffnen-Dialog. Der Quelltext wird "
        "NICHT angefasst: der Code-Name im indicator()/strategy()-Aufruf "
        "bleibt stehen, wie er ist (dafür gibt es tv_pine_rename_code_name). "
        "Beide dürfen auseinanderlaufen, TradingView erlaubt das -- der Chart "
        "zeigt dann den Code-Namen, der Öffnen-Dialog den Editor-Namen. "
        "PRUEFT NICHT, welcher Quelltext im Editor steht: das Ergebnisfeld "
        "bound_script_code_name kommt aus der Bibliothek und beschreibt das "
        "umbenannte SKRIPT, nicht den Editor-Inhalt. "
        "Schreibt SOFORT in die Cloud, ein tv_pine_save ist dafür nicht "
        "nötig. Verifiziert danach über pine_list_scripts: neuer Name, "
        "dieselbe Skript-ID, unveränderte Bestandszahl. Lässt den Editor "
        "OFFEN -- zum Schließen tv_ui_close_panel mit panel='pine-editor'."
    ),
    side_effects=(
        "benennt den EDITOR-NAMEN eines bestehenden Cloud-Skripts um (der "
        "Bibliothekseintrag, sofort in der Cloud wirksam) und lässt den "
        "Quelltext unangetastet; bindet die Editor-Session ggf. zuvor an "
        "'target' (TradingViews Öffnen-Dialog); öffnet den Editor ggf. "
        "zuvor (gemeinsame Chart-UI) und lässt ihn offen stehen; bricht ohne "
        "jeden Klick ab, wenn die Session nicht an 'target' gebunden werden "
        "kann oder 'new_name' bereits vergeben ist"
    ),
    smoke=SmokeSkip(
        reason=(
            "benennt ein bestehendes Cloud-Skript um -- ein generischer "
            "Konformitätslauf dürfte das nicht nebenbei tun; geprüft wird "
            "gegen eigens angelegte zz_test_-Skripte in "
            "tests/test_pine_rename_live_smoke.py"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt target, new_name, script_id, "
        "bound_script_code_name (der Titel aus dem indicator()-Aufruf des "
        "umbenannten Skripts, aus der BIBLIOTHEK gelesen und vom Umbenennen "
        "unberührt -- KEINE Aussage darüber, welcher Quelltext gerade im "
        "Editor steht); status 'renamed' bei Erfolg"
    ),
    params=(
        Param("target", str, required=True, description="Heutiger Editor-Name des Skripts (Eintrag in der Bibliothek)"),
        Param("new_name", str, required=True, description="Neuer Editor-Name (Eintrag in der Bibliothek)"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def pine_rename_editor_name(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    target = overrides.get("target")
    new_name = overrides.get("new_name")
    if not isinstance(target, str) or not target.strip():
        return build_result(False, "invalid_parameter", data={"detail": "target ist Pflicht (nicht-leerer str)"})
    if not isinstance(new_name, str) or not new_name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "new_name ist Pflicht (nicht-leerer str)"})
    target = target.strip()
    new_name = new_name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    sleeper = sleep or asyncio.sleep

    async with chart_lock():
        # Zielexistenz und Namenskollision sind reine Lesezugriffe -- vor
        # jedem Editor-/Menue-Kontakt geprueft, damit ein absehbarer
        # Fehlschlag keinen einzigen Klick kostet.
        listing = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
        if not listing.get("ok"):
            return build_result(False, "list_scripts_failed", data={"detail": listing.get("error", "")})
        scripts = listing.get("scripts", [])
        before_count = len(scripts)

        target_lower = target.lower()
        # Feld heisst `editor_name` (vorher `name`) -- umbenannt wird
        # der Bibliothekseintrag, also genau der Editor-Name.
        target_entry = next((s for s in scripts if (s.get("editor_name") or "").strip().lower() == target_lower), None)
        if target_entry is None:
            return build_result(False, "target_not_found", data={"target": target})

        new_name_lower = new_name.lower()
        collision = next(
            (
                s
                for s in scripts
                if s["id"] != target_entry["id"] and (s.get("editor_name") or "").strip().lower() == new_name_lower
            ),
            None,
        )
        if collision is not None:
            return build_result(
                False,
                "new_name_already_exists",
                data={"new_name": new_name, "existing_script_id": collision["id"]},
                warnings=[
                    f"'{new_name}' existiert bereits unter einer anderen Skript-ID -- "
                    "pine_rename_editor_name hat NICHTS geklickt, um kein zweites gleichnamiges "
                    "Skript zu erzeugen oder ein bestehendes still zu ueberschreiben."
                ],
            )

        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        # Seit 02.08.2026 kein Zwangsschluss mehr -- der Editor bleibt
        # offen stehen, damit der Nutzer die Umbenennung am Bildschirm sieht.
        # Geschlossen wird ueber tv_ui_close_panel(panel="pine-editor").
        return await _rename_with_open_editor(
            client, target, new_name, target_entry["id"], before_count, sleeper, sleep
        )


async def _rename_with_open_editor(
    client, target: str, new_name: str, target_id: str, before_count: int, sleeper, sleep
) -> dict:
    """Der eigentliche Umbenennen-Ablauf -- ausgelagert, damit `pine_rename_editor_name()`
    ihn in ein `try/finally` einbetten kann, das den Editor auf JEDEM Pfad
    schliesst, statt die Schliessung an jedem einzelnen `return` zu
    wiederholen (identisches Muster zu `pine_save.py`)."""
    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return build_result(False, "binding_state_check_failed", data={"detail": binding.get("reason", "")})

    if not pine_bind.binding_matches(binding, target):
        # Das Werkzeug steuert sein Ziel selbst an: ist die Session nicht
        # bereits an 'target' gebunden, wird ueber denselben Weg wie
        # `tv_pine_open_script_in_editor` dorthin gebunden -- kein vorgelagerter Aufruf durch
        # den Nutzer noetig.
        bind_result = await pine_bind.bind_to_target(client, target, sleep=sleep)
        if not bind_result.get("ok"):
            return build_result(
                False,
                "bind_failed",
                data={"target": target, "detail": bind_result},
                warnings=[
                    "Die Session war nicht an 'target' gebunden -- der Versuch, ueber "
                    "TradingViews Oeffnen-Dialog dorthin zu binden, ist gescheitert. "
                    "pine_rename_editor_name hat NICHTS umbenannt."
                ],
            )
        binding = await pine_common.get_binding_state_stable(client, sleep=sleep)

    if not binding.get("ok") or not pine_bind.binding_matches(binding, target):
        return build_result(
            False,
            "not_bound_to_target",
            data={
                "target": target,
                "bound_script_name": binding.get("script_name"),
                "bound_script_title": binding.get("script_title"),
            },
            warnings=[
                "Die Editor-Session ist nicht an 'target' gebunden -- pine_rename_editor_name hat "
                "NICHTS geklickt und NICHTS umbenannt (im Zweifel scheitern statt raten)."
            ],
        )

    menu_state = await client.evaluate(MENU_ITEM_COUNT_EXPRESSION)
    if not menu_state.get("ok"):
        return build_result(False, "menu_state_check_failed", data={"detail": menu_state.get("error", "")})
    if menu_state.get("count", 0) == 0:
        opened = await client.evaluate(OPEN_TITLE_MENU_EXPRESSION)
        if not opened.get("ok"):
            return build_result(False, "title_menu_failed", data={"detail": opened.get("reason", "")})
        for _attempt in range(MENU_POLL_ATTEMPTS):
            await sleeper(MENU_POLL_INTERVAL)
            menu_state = await client.evaluate(MENU_ITEM_COUNT_EXPRESSION)
            if menu_state.get("count", 0) > 0:
                break
        if menu_state.get("count", 0) == 0:
            return build_result(False, "title_menu_did_not_open", data={"detail": menu_state})

    listing_menu = await client.evaluate(TITLE_MENU_ITEMS_EXPRESSION)
    if not listing_menu.get("ok"):
        return build_result(False, "title_menu_read_failed", data={"detail": listing_menu.get("error", "")})

    item, reason = locate_rename_item(listing_menu.get("entries", []))
    if item is None:
        return build_result(
            False,
            reason,
            data={
                "target": target,
                "expected_icon_signature": RENAME_ICON_SIGNATURE,
                "seen_signatures": [icon_signature(e.get("icon_path") or "") for e in listing_menu.get("entries", [])],
            },
            warnings=[
                "Der Menuepunkt 'Umbenennen...' liess sich nicht eindeutig ueber seine "
                "Icon-Signatur bestimmen -- pine_rename_editor_name hat NICHTS geklickt. Der "
                "Nachbareintrag legt ein zusaetzliches Skript an; im Zweifel scheitern "
                "statt raten."
            ],
        )

    # Echter Mausklick auf die gemessene Lage -- derselbe Weg, den auch die
    # Zeilenauswahl im Oeffnen-Dialog nimmt.
    await keyboard.click_at(client, item["x"], item["y"])

    dialog_state = {"ok": True, "present": False}
    for _attempt in range(pine_save.POST_CTRL_S_POLL_ATTEMPTS):
        await sleeper(pine_save.POST_CTRL_S_POLL_INTERVAL)
        dialog_state = await client.evaluate(pine_save.DIALOG_STATE_EXPRESSION)
        if not dialog_state.get("ok"):
            return build_result(
                False, "rename_dialog_state_check_failed", data={"detail": dialog_state.get("error", "")}
            )
        if dialog_state.get("present"):
            break
    if not dialog_state.get("present"):
        return build_result(False, "rename_dialog_did_not_open", data={"detail": dialog_state})

    # `complete_naming_dialog()` wird aufgerufen (es tippt/bestaetigt den
    # Dialog -- dieselbe, bereits produktiv genutzte Logik, kein Nachbau),
    # aber sein `ok` entscheidet NICHT mehr -- s. Moduldocstring. Es haengt
    # an `unsaved` im Editor, einem Anzeigezustand, der beim
    # "Umbenennen..."-Dialog gemessen langsamer nachzieht als das dortige
    # Fenster erwartet, waehrend die Umbenennung serverseitig laengst steht.
    # Der Rueckgabewert bleibt zur Diagnose erhalten.
    dialog_result = await pine_save.complete_naming_dialog(client, new_name, sleep=sleep, status="renamed")

    # Massgeblich ist die Wirkung: traegt die VORHER festgehaltene Skript-ID
    # jetzt den neuen Namen? Gepollt mit EIGENEN Konstanten (s.
    # Moduldocstring) -- nicht auf eine Frist gewartet, sondern auf die
    # Bestaetigung dieses einen Zustands.
    verify: dict = {"ok": False}
    after_count: Optional[int] = None
    renamed_entry: Optional[dict] = None
    for _attempt in range(RENAME_VERIFY_POLL_ATTEMPTS):
        await sleeper(RENAME_VERIFY_POLL_INTERVAL)
        verify = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
        if not verify.get("ok"):
            continue
        verify_scripts = verify.get("scripts", [])
        after_count = len(verify_scripts)
        renamed_entry = next((s for s in verify_scripts if s["id"] == target_id), None)
        if renamed_entry is not None and (renamed_entry.get("editor_name") or "").strip().lower() == new_name.lower():
            break

    if not verify.get("ok"):
        return build_result(
            False,
            "rename_verification_failed",
            data={"reason": "list_scripts_failed", "detail": verify.get("error", ""), "dialog_result": dialog_result},
        )

    if (
        renamed_entry is None
        or (renamed_entry.get("editor_name") or "").strip().lower() != new_name.lower()
        or after_count != before_count
    ):
        return build_result(
            False,
            "rename_verification_failed",
            data={
                "target_id": target_id,
                "expected_name": new_name,
                "found_entry": renamed_entry,
                "before_count": before_count,
                "after_count": after_count,
                "dialog_result": dialog_result,
            },
            warnings=[
                "Nach dem Umbenennen stimmt Name, ID oder Bestandszahl nicht mit der "
                "Erwartung ueberein -- als Fehlschlag gemeldet statt eine erfolgreiche "
                "Umbenennung zu behaupten."
            ],
        )

    return build_result(
        True,
        "renamed",
        data={
            "target": target,
            "new_name": new_name,
            "script_id": target_id,
            # Seit 21.08.2026 heisst das Feld `bound_script_code_name`
            # (vorher `code_name`). Es kommt aus der BIBLIOTHEK -- es ist der
            # Code-Name des umbenannten Skripts, nicht der des Textes, der
            # gerade im Editor steht. Unter dem alten Namen las es sich wie
            # eine Bestaetigung, der richtige Quelltext sei geladen; genau so
            # wurde es am 16.08.2026 gelesen, als der Editor den Text eines
            # ANDEREN Skripts trug. Die Vorsilbe `bound_script_` ist dieselbe
            # wie in `pine_bind`/`pine_save` und sagt, worueber das Feld
            # spricht.
            "bound_script_code_name": renamed_entry.get("code_name"),
            "dialog_result": dialog_result,
        },
        side_effects=["pine_skript_umbenannt", "pine_skript_in_cloud_gespeichert"],
    )
