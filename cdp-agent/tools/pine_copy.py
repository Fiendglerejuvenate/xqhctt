# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_pine_create_copy_from_script`: von einem gespeicherten Pine-Skript eine
Kopie unter neuem Namen anlegen -- Quelle und Zielname als Pflichtargumente,
nie ein Wirken auf das, woran die Editor-Session gerade zufällig hängt.

**Wozu:** Der Iterations-Workflow dieser Suite verlangt, dass jede Iteration
ein eigenes Skript ist (`..._v1`, `..._v2`). Die Vorgängerversion bleibt
unverändert stehen, sonst ist die Messung, auf die sie sich beruft, nicht mehr
nachvollziehbar. Der kürzeste Weg dorthin ist eine Kopie unter neuem Namen.

**Der Weg ist TradingViews Menüpunkt "Kopie erstellen..." im Pine-Titelmenü**
-- vollständig vermessen am 02.08.2026 auf einem zweiten Testlayout, mit eigens
angelegten `zz_test_`-Skripten:

- Der Eintrag trägt weder `data-name` noch `data-qa-id` noch ein
  Tastenkürzel; sein `aria-label` ist lokalisiert. Sprachfrei ist allein sein
  Icon-Vektorpfad, s. `COPY_ICON_SIGNATURE`.
- Der Klick öffnet **denselben** Dialog wie das Speichern
  (`[data-name="rename-dialog"]`, Knöpfe `save-btn`/`cancel-btn`), nur unter
  anderer Überschrift ("Scriptkopie erstellen") und mit dem Namensfeld auf
  `"<Name> kopieren"` vorbelegt. Deshalb tippt und bestätigt hier
  `pine_save.complete_naming_dialog()` -- derselbe produktiv genutzte
  Baustein, kein Nachbau.
- Nach dem Bestätigen ist die Editor-Session an die **Kopie** gebunden (neue
  Skript-ID), der Titel-Knopf zeigt deren Editor-Namen, der Quelltext ist
  zeichengleich, und der **Code-Name im indicator()/strategy()-Aufruf bleibt
  unverändert** -- Kopie und Original tragen danach denselben Code-Namen.
  TradingView erlaubt das ausdrücklich; wer ihn angleichen will, nimmt
  `tv_pine_rename_code_name`.
- Ein direkt anschließendes `tv_pine_save` schreibt nachweislich in die Kopie
  (`saved_updated`, Bestandszahl unverändert), nicht ins Original.

**Gemessene Falle, die den Bindungszustand betrifft:** Nach dem Kopieren
bleibt `created` im Redux-Zustand LEER -- dauerhaft, bis zum nächsten
Speichern. Eine Bindungsprüfung, die nur darauf schaut, läse die Session
fälschlich als ungebunden und öffnete damit einen bekannten Überschreibpfad.
`pine_common.get_binding_state()` prüft deshalb `scriptIdPart` (s. dort
und `cdp/js/pine_editor_binding_state.js`) -- beim Bauen nicht umgehen. Im
selben Zustand ist zusätzlich `script_title` **leer**; für die Zielprüfung
ist das folgenlos, weil `pine_bind.binding_matches()` ausschließlich
`script_name` vergleicht.

**Vor jedem Klick wird geprüft, was sich ohne Klick prüfen lässt:** existiert
die Quelle überhaupt, und ist der Zielname noch frei. Beides sind reine
Lesezugriffe auf die Skriptliste -- ein absehbarer Fehlschlag kostet damit
keinen einzigen Klick und legt kein halbes Skript an.

**Das Werkzeug steuert seine Quelle selbst an:** ist die Session nicht an
`target` gebunden, bindet `pine_bind.bind_to_target()` (dieselbe Mechanik wie
`tv_pine_open_script_in_editor`, wiederverwendet statt nachgebaut) zuerst
dorthin. Unmittelbar vor dem Klick wird der Bindungszustand erneut gelesen
und nur geklickt, wenn er GENAU auf `target` zeigt -- sonst kopierte der
Menüpunkt ein fremdes Skript. Kein `force`, kein `allow_`.

**Der Editor bleibt am Ende offen** -- dasselbe wie bei `tv_pine_save` und
`tv_pine_rename_editor_name`: der Nutzer soll am Bildschirm sehen, dass er
jetzt auf der Kopie arbeitet. Geschlossen wird über
`tv_ui_close_panel(panel="pine-editor")`, ein eigener Vorgang.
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

# Erkennungsmerkmal des "Kopie erstellen..."-Eintrags: SHA1 (12 Stellen) über
# die aneinandergehängten `d`-Attribute seiner Icon-Pfade. Am 02.08.2026 am
# laufenden Titelmenü gemessen (Eintrag mit Index 1, genau einmal vorhanden).
#
# Bricht dieses Merkmal durch ein TradingView-Redesign, findet
# `locate_copy_item()` nichts und der Aufruf endet mit `copy_item_not_found`
# -- ein Fehlschlag ohne Klick, nicht ein Klick auf den falschen Eintrag. Der
# Nachbareintrag ist "Umbenennen...", der das Original umbenennen würde,
# statt es zu kopieren.
COPY_ICON_SIGNATURE = "04c9cbee5b58"

# Titel-Menü TOGGELT bei wiederholtem Klick -- erst prüfen, ob schon offen.
MENU_POLL_INTERVAL = 0.2
MENU_POLL_ATTEMPTS = 15

# Erfolgsprüfung NACH dem Bestätigen des Dialogs. Die Werte sind von
# `pine_rename` übernommen, nicht eigens vermessen: dahinter steht derselbe
# Vorgang (Cloud-Schreibung, danach Abgleich gegen `pine_list_scripts`).
# Gewartet wird auf die Bestätigung eines Zustands -- Kopie in der Liste,
# Bestand um genau eins gewachsen -- nicht auf den Ablauf einer Frist.
COPY_VERIFY_POLL_INTERVAL = 0.3
COPY_VERIFY_POLL_ATTEMPTS = 20

_Sleep = Optional[Callable[[float], Awaitable[None]]]


def locate_copy_item(entries: list[dict]) -> tuple[Optional[dict], str]:
    """Sucht den "Kopie erstellen..."-Eintrag über seine Icon-Signatur.
    Liefert `(eintrag, grund)` -- `eintrag` ist `None`, wenn nicht genau ein
    klickbarer Treffer feststeht.

    Die Auswahl selbst liegt im geteilten Baustein
    `menu_icons.locate_single_by_signature()`; hier steht nur die Übersetzung
    des generischen Grundes in die Statuscodes dieses Werkzeugs."""
    item, reason = locate_single_by_signature(entries, COPY_ICON_SIGNATURE)
    if item is None:
        return None, f"copy_item_{reason}"
    return item, "ok"


def find_by_editor_name(scripts: list[dict], name: str) -> Optional[dict]:
    """Sucht einen Listeneintrag über seinen EDITOR-Namen (Bibliothekseintrag),
    Groß-/Kleinschreibung egal. `None`, wenn keiner passt."""
    gesucht = name.strip().lower()
    return next((s for s in scripts if (s.get("editor_name") or "").strip().lower() == gesucht), None)


def evaluate_copy_listing(
    scripts: list[dict], *, target: str, new_name: str, target_id: str, before_count: int
) -> tuple[Optional[dict], str]:
    """Bewertet die Skriptliste NACH dem Kopieren: liefert
    `(kopie_eintrag, grund)`, `kopie_eintrag` ist `None`, solange der
    erwartete Zustand nicht vollständig eingetreten ist.

    Verlangt werden alle vier Aussagen zusammen -- eine Kopie, die in
    Wahrheit das Original überschrieben oder zwei Skripte angelegt hat, gilt
    nie als Erfolg:

    1. der Bestand ist um **genau eins** gewachsen,
    2. der Zielname existiert **genau einmal**,
    3. er trägt eine **andere** Skript-ID als die Quelle,
    4. die Quelle steht **unverändert** unter ihrem alten Namen.

    Als reine Funktion über eine bereits gelesene Liste ist das gegen
    gespeicherte Antworten prüfbar -- deshalb liegt es hier und nicht in der
    Poll-Schleife."""
    if len(scripts) != before_count + 1:
        return None, "count_mismatch"
    gesucht = new_name.strip().lower()
    treffer = [s for s in scripts if (s.get("editor_name") or "").strip().lower() == gesucht]
    if len(treffer) != 1:
        return None, "copy_not_found" if not treffer else "copy_name_ambiguous"
    if treffer[0]["id"] == target_id:
        return None, "source_renamed_instead_of_copied"
    source_entry = next((s for s in scripts if s["id"] == target_id), None)
    if source_entry is None or (source_entry.get("editor_name") or "").strip().lower() != target.strip().lower():
        return None, "source_changed"
    return treffer[0], "ok"


@tool(
    name="tv_pine_create_copy_from_script",
    description=(
        "Legt von einem gespeicherten Pine-Skript eine KOPIE unter neuem "
        "Namen an -- 'target' (Editor-Name der Quelle) und 'new_name' sind "
        "beide Pflicht. Geht über TradingViews Menüpunkt 'Kopie "
        "erstellen...' im Pine-Titelmenü, der über seine Icon-Signatur "
        "erkannt wird (nicht über lokalisierten Text). Steuert die Bindung "
        "selbst an: ist die Session nicht bereits an 'target' gebunden, wird "
        "zuerst über TradingViews Öffnen-Dialog dorthin gebunden (dieselbe "
        "Mechanik wie tv_pine_open_script_in_editor). Vor dem Klick wird der "
        "Bindungszustand erneut gelesen -- zeigt er nicht GENAU auf 'target', "
        "bricht das Tool ab, ok:false, kein Klick. Existiert 'new_name' "
        "bereits, bricht es ebenfalls ab, ohne das Menü zu öffnen. Der "
        "CODE-NAME im indicator()/strategy()-Aufruf wird NICHT mitgeaendert: "
        "Kopie und Original tragen danach denselben Code-Namen, nur ihre "
        "Editor-Namen unterscheiden sich (TradingView erlaubt das "
        "ausdrücklich; zum Angleichen tv_pine_rename_code_name). Die "
        "Editor-Session ist danach an die KOPIE gebunden -- ein "
        "anschließendes tv_pine_save schreibt in sie, nicht ins Original. "
        "Schreibt SOFORT in die Cloud. Verifiziert danach über "
        "pine_list_scripts: Bestand genau +1, Zielname genau einmal unter "
        "neuer ID, Quelle unverändert. Lässt den Editor OFFEN -- zum "
        "Schließen tv_ui_close_panel mit panel='pine-editor'."
    ),
    side_effects=(
        "legt ein NEUES Cloud-Skript an (die Kopie, sofort in der Cloud "
        "wirksam) und bindet die Editor-Session daran -- die Bindung an die "
        "Quelle ist danach gelöst; lässt Quelltext und Code-Name der Kopie "
        "unangetastet; bindet die Session ggf. zuvor an 'target' "
        "(TradingViews Öffnen-Dialog); öffnet den Editor ggf. zuvor "
        "(gemeinsame Chart-UI) und lässt ihn offen stehen; bricht ohne jeden "
        "Klick ab, wenn die Session nicht an 'target' gebunden werden kann "
        "oder 'new_name' bereits vergeben ist"
    ),
    smoke=SmokeSkip(
        reason=(
            "legt ein echtes Cloud-Skript an -- ein generischer "
            "Konformitätslauf dürfte das nicht nebenbei tun; geprüft wird "
            "gegen eigens angelegte zz_test_-Skripte in "
            "tests/test_pine_copy_live_smoke.py"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt target, new_name, source_script_id, "
        "copy_script_id, code_name (unverändert aus dem Quelltext), "
        "before_count, after_count; status 'copied' bei Erfolg"
    ),
    params=(
        Param("target", str, required=True, description="Editor-Name des Skripts, von dem kopiert wird"),
        Param("new_name", str, required=True, description="Editor-Name der Kopie (muss frei sein)"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def pine_create_copy_from_script(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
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
        # jedem Editor-/Menü-Kontakt geprüft, damit ein absehbarer Fehlschlag
        # keinen einzigen Klick kostet.
        listing = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
        if not listing.get("ok"):
            return build_result(False, "list_scripts_failed", data={"detail": listing.get("error", "")})
        scripts = listing.get("scripts", [])
        before_count = len(scripts)

        target_entry = find_by_editor_name(scripts, target)
        if target_entry is None:
            return build_result(False, "target_not_found", data={"target": target})

        collision = find_by_editor_name(scripts, new_name)
        if collision is not None:
            return build_result(
                False,
                "new_name_already_exists",
                data={"new_name": new_name, "existing_script_id": collision["id"]},
                warnings=[
                    f"'{new_name}' existiert bereits -- tv_pine_create_copy_from_script hat NICHTS "
                    "geklickt, um kein zweites gleichnamiges Skript zu erzeugen."
                ],
            )

        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor ließ sich nicht öffnen"})

        return await _copy_with_open_editor(
            client, target, new_name, target_entry["id"], before_count, sleeper, sleep
        )


async def _bind_to_source(client, target: str, sleep: _Sleep) -> Optional[dict]:
    """Stellt sicher, dass die Editor-Session an `target` hängt. Liefert
    `None`, wenn sie es tut, sonst das fertige Fehlschlag-Ergebnis.

    Ausgelagert, weil der Bindungsteil drei eigene Abbruchgründe trägt und
    den eigentlichen Kopier-Ablauf sonst überdeckt (gleiches Muster wie in
    `pine_rename.py`)."""
    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return build_result(False, "binding_state_check_failed", data={"detail": binding.get("reason", "")})

    if not pine_bind.binding_matches(binding, target):
        bind_result = await pine_bind.bind_to_target(client, target, sleep=sleep)
        if not bind_result.get("ok"):
            return build_result(
                False,
                "bind_failed",
                data={"target": target, "detail": bind_result},
                warnings=[
                    "Die Session war nicht an 'target' gebunden -- der Versuch, über "
                    "TradingViews Öffnen-Dialog dorthin zu binden, ist gescheitert. "
                    "tv_pine_create_copy_from_script hat NICHTS kopiert."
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
                "bound_script_id": binding.get("script_id"),
            },
            warnings=[
                "Die Editor-Session ist nicht an 'target' gebunden -- tv_pine_create_copy_from_script "
                "hat NICHTS geklickt. Der Menüpunkt kopiert immer das GEBUNDENE Skript; "
                "ein Klick hätte hier ein fremdes Skript vervielfältigt."
            ],
        )
    return None


async def _open_title_menu(client, sleeper) -> tuple[Optional[list[dict]], Optional[dict]]:
    """Öffnet das Pine-Titelmenü (falls zu) und liest seine Einträge.
    Liefert `(eintraege, fehlschlag)` -- genau eines von beiden ist gesetzt."""
    menu_state = await client.evaluate(MENU_ITEM_COUNT_EXPRESSION)
    if not menu_state.get("ok"):
        return None, build_result(False, "menu_state_check_failed", data={"detail": menu_state.get("error", "")})
    if menu_state.get("count", 0) == 0:
        opened = await client.evaluate(OPEN_TITLE_MENU_EXPRESSION)
        if not opened.get("ok"):
            return None, build_result(False, "title_menu_failed", data={"detail": opened.get("reason", "")})
        for _attempt in range(MENU_POLL_ATTEMPTS):
            await sleeper(MENU_POLL_INTERVAL)
            menu_state = await client.evaluate(MENU_ITEM_COUNT_EXPRESSION)
            if menu_state.get("count", 0) > 0:
                break
        if menu_state.get("count", 0) == 0:
            return None, build_result(False, "title_menu_did_not_open", data={"detail": menu_state})

    listing_menu = await client.evaluate(TITLE_MENU_ITEMS_EXPRESSION)
    if not listing_menu.get("ok"):
        return None, build_result(False, "title_menu_read_failed", data={"detail": listing_menu.get("error", "")})
    return listing_menu.get("entries", []), None


async def _copy_with_open_editor(
    client, target: str, new_name: str, target_id: str, before_count: int, sleeper, sleep
) -> dict:
    """Der eigentliche Kopier-Ablauf bei bereits geöffnetem Editor."""
    bind_failure = await _bind_to_source(client, target, sleep)
    if bind_failure is not None:
        return bind_failure

    entries, menu_failure = await _open_title_menu(client, sleeper)
    if menu_failure is not None:
        return menu_failure

    item, reason = locate_copy_item(entries)
    if item is None:
        return build_result(
            False,
            reason,
            data={
                "target": target,
                "expected_icon_signature": COPY_ICON_SIGNATURE,
                "seen_signatures": [icon_signature(e.get("icon_path") or "") for e in entries],
            },
            warnings=[
                "Der Menüpunkt 'Kopie erstellen...' ließ sich nicht eindeutig über seine "
                "Icon-Signatur bestimmen -- tv_pine_create_copy_from_script hat NICHTS geklickt. "
                "Der Nachbareintrag benennt das Original um; im Zweifel scheitern statt raten."
            ],
        )

    # Echter Mausklick auf die gemessene Lage -- derselbe Weg, den auch
    # `pine_rename` und die Zeilenauswahl im Öffnen-Dialog nehmen.
    await keyboard.click_at(client, item["x"], item["y"])

    dialog_state = {"ok": True, "present": False}
    for _attempt in range(pine_save.POST_CTRL_S_POLL_ATTEMPTS):
        await sleeper(pine_save.POST_CTRL_S_POLL_INTERVAL)
        dialog_state = await client.evaluate(pine_save.DIALOG_STATE_EXPRESSION)
        if not dialog_state.get("ok"):
            return build_result(False, "copy_dialog_state_check_failed", data={"detail": dialog_state.get("error", "")})
        if dialog_state.get("present"):
            break
    if not dialog_state.get("present"):
        return build_result(False, "copy_dialog_did_not_open", data={"detail": dialog_state})

    # Derselbe Dialog wie beim Speichern (gemessen 02.08.2026), deshalb
    # derselbe Baustein -- er tippt den Namen über den vorbelegten Wert
    # ("<Name> kopieren") und bestätigt.
    dialog_result = await pine_save.complete_naming_dialog(client, new_name, sleep=sleep, status="copied")

    return await _verify_copy(client, target, new_name, target_id, before_count, dialog_result, sleeper, sleep)


async def _verify_copy(
    client, target: str, new_name: str, target_id: str, before_count: int, dialog_result: dict, sleeper, sleep
) -> dict:
    """Misst die Wirkung statt sie zu behaupten: gepollt wird, bis die
    Skriptliste den vollständigen Soll-Zustand zeigt (s.
    `evaluate_copy_listing()`). Danach wird zusätzlich der Bindungszustand
    gelesen -- eine Kopie, an der die Session nicht hängt, wäre eine andere
    Aussage als die, die dieses Werkzeug verspricht."""
    verify: dict = {"ok": False}
    copy_entry: Optional[dict] = None
    reason = "no_listing"
    after_count: Optional[int] = None
    for _attempt in range(COPY_VERIFY_POLL_ATTEMPTS):
        await sleeper(COPY_VERIFY_POLL_INTERVAL)
        verify = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
        if not verify.get("ok"):
            continue
        verify_scripts = verify.get("scripts", [])
        after_count = len(verify_scripts)
        copy_entry, reason = evaluate_copy_listing(
            verify_scripts, target=target, new_name=new_name, target_id=target_id, before_count=before_count
        )
        if copy_entry is not None:
            break

    if not verify.get("ok"):
        return build_result(
            False,
            "copy_verification_failed",
            data={"reason": "list_scripts_failed", "detail": verify.get("error", ""), "dialog_result": dialog_result},
        )

    if copy_entry is None:
        return build_result(
            False,
            "copy_verification_failed",
            data={
                "reason": reason,
                "target": target,
                "target_id": target_id,
                "new_name": new_name,
                "before_count": before_count,
                "after_count": after_count,
                "dialog_result": dialog_result,
            },
            warnings=[
                "Nach dem Kopieren stimmt Bestandszahl, Zielname oder die Quelle nicht mit "
                "der Erwartung überein -- als Fehlschlag gemeldet, statt eine erfolgreiche "
                "Kopie zu behaupten. Ob dabei ein Skript entstanden ist, sagt after_count."
            ],
        )

    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok") or binding.get("script_id") != copy_entry["id"]:
        return build_result(
            False,
            "binding_not_moved_to_copy",
            data={
                "copy_script_id": copy_entry["id"],
                "bound_script_id": binding.get("script_id"),
                "bound_script_name": binding.get("script_name"),
                "dialog_result": dialog_result,
            },
            warnings=[
                f"Die Kopie '{new_name}' EXISTIERT in der Cloud, aber die Editor-Session hängt "
                "nicht an ihr -- ein anschließendes tv_pine_save träfe damit ein anderes "
                "Skript. Als Fehlschlag gemeldet; die Kopie wird nicht zurückgenommen "
                "(Löschen ist ein eigener, ausdrücklich zu bestätigender Vorgang)."
            ],
        )

    return build_result(
        True,
        "copied",
        data={
            "target": target,
            "new_name": new_name,
            "source_script_id": target_id,
            "copy_script_id": copy_entry["id"],
            # Unverändert aus dem Quelltext übernommen -- Kopie und Original
            # tragen danach denselben Code-Namen.
            "code_name": copy_entry.get("code_name"),
            "before_count": before_count,
            "after_count": before_count + 1,
            "dialog_result": dialog_result,
        },
        side_effects=["pine_skript_kopiert", "pine_skript_in_cloud_gespeichert", "pine_editor_session_neu_gebunden"],
    )
