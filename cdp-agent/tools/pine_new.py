# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`pine_create_editor_template`: neues Editor-Template ueber TradingViews eigenes Titelmenue.

Der Skript-Titelknopf (`[data-qa-id="pine-script-title-button"]`) oeffnet ein
Menue mit "Neu erstellen" (Untermenue Indicator/Strategy/Library),
"Skript oeffnen...", "Umbenennen...", "Kopie erstellen..." und mehr --
`pine_create_editor_template` fuehrt genau den Weg "Neu erstellen -> <Typ>" aus, ueber echte
Mausereignisse (ein synthetisches `.click()` oeffnet das Untermenue
nachweislich NICHT, nur echter Mauskontakt tut es). Der Editor-Inhalt danach
ist TradingViews EIGENES Template (Lizenzkopf, `// © <Nutzername>`,
Beispiel-Logik), kein selbst geschriebenes Minimal-Snippet. Die
Editor-Session ist DANACH ungebunden (`pine_common.get_binding_state()`
liefert `bound:false`) -- ein nachfolgender `pine_save` legt deshalb
zuverlaessig ein NEUES Cloud-Skript an, unabhaengig davon, an welches Skript
die Session zuvor gebunden war.

**Zwei unterschiedliche Ausgangslagen bei ungespeicherten Aenderungen --
TradingViews Rueckfrage erscheint in BEIDEN, die Antwort unterscheidet sich:**

- Ist die Session GEBUNDEN (an ein bereits gespeichertes Cloud-Skript) UND
  traegt der Editor seither ungespeicherte Aenderungen, bricht `pine_create_editor_template`
  VOR jedem Klick ab (`unsaved_changes_in_editor`) -- dort haengt echte
  Cloud-Arbeit dran, und die Rueckfrage wird NIE beantwortet (weder mit
  Speichern noch mit Nicht speichern).
- Ist die Session UNGEBUNDEN (kein Cloud-Skript kann ueberschrieben werden)
  UND traegt der Editor einen ungespeicherten Entwurf, beantwortet `pine_create_editor_template`
  TradingViews Rueckfrage MIT "Nicht speichern" (`dontSave-btn` im
  `warning-dialog`) -- der Entwurf wird verworfen, das neue Template steht
  danach. Der verworfene Text kommt im Ergebnis (`data.discarded_draft`)
  zurueck, damit nichts unbemerkt verschwindet.

Fuer "Bibliothek" gibt es im Untermenue KEINEN nicht-textlichen Anker (kein
`data-name`, kein `data-qa-id`, kein `aria-keyshortcuts`) -- verankert wird
deshalb rein strukturell ueber die DOM-Nachbarschaft zum Strategie-Eintrag
(dessen Tastenkuerzel `aria-keyshortcuts="Ctrl+K Ctrl+S"` traegt), s.
`cdp/js/pine_new_menu_submenu_locate.js`.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, tool

# Titel-Knopf-Menue: Oeffnen (geteilt mit `pine_bind.py`), Eintragszahl
# (Toggle-Erkennung) und der "Neu erstellen"-Anker samt Untermenue-Auswahl.
OPEN_TITLE_MENU_EXPRESSION = load_js("pine_open_dialog_menu_open")
MENU_ITEM_COUNT_EXPRESSION = load_js("pine_title_menu_item_count")
TRIGGER_RECT_EXPRESSION = load_js("pine_new_menu_trigger_rect")

# Fuer die Vorabpruefung "traegt der Editor ungespeicherte Aenderungen an
# einem gebundenen Skript?" -- derselbe Baustein wie in `pine_bind.py`.
SAVE_STATE_EXPRESSION = load_js("pine_save_state")

# Beantwortet die Rueckfrage bei UNGEBUNDENER Session mit "Nicht speichern"
# (verwirft den lokalen Entwurf, kein Cloud-Skript gefaehrdet) -- nur fuer
# diesen einen Fall vorgesehen, s. Moduldocstring.
DISCARD_UNSAVED_DIALOG_EXPRESSION = load_js("pine_editor_unsaved_dialog_discard")

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_VALID_SCRIPT_TYPES = ("indicator", "strategy", "library")

# Titel-Menue TOGGELT bei wiederholtem Klick -- erst pruefen, ob schon
# offen, dann pollen, bis die Eintraege tatsaechlich im DOM stehen.
MENU_POLL_INTERVAL = 0.2
MENU_POLL_ATTEMPTS = 15

# Das Untermenue oeffnet erst nach echtem Mauskontakt und braucht danach
# einen Moment zum Rendern, bevor der Zieleintrag auffindbar ist.
SUBMENU_POLL_INTERVAL = 0.2
SUBMENU_POLL_ATTEMPTS = 15

# Nach dem echten Klick reagieren Editor-Inhalt und Bindungszeiger nicht im
# selben Tick -- gepollt statt fest gewartet, gleiche Fehlerklasse wie an den
# uebrigen Wartestellen dieser Tool-Gruppe.
NEW_RESULT_POLL_INTERVAL = 0.3
NEW_RESULT_POLL_ATTEMPTS = 15


@tool(
    name="tv_pine_create_editor_template",
    description=(
        "Legt über TradingViews eigenes Titelmenü ('Neu erstellen' -> "
        "Indicator/Strategy/Library) ein neues Editor-Template an -- "
        "TradingViews EIGENER Lizenzkopf samt '© <Nutzername>', kein "
        "selbst geschriebenes Minimal-Snippet. ERSETZT NUR DEN "
        "EDITOR-INHALT -- legt KEIN Skript in der TradingView-Cloud an "
        "(dafür: pine_save). Die Editor-Session ist danach ungebunden: ein "
        "nachfolgender pine_save legt zuverlässig ein NEUES Cloud-Skript "
        "an. Öffnet den Editor bei Bedarf. Trägt der Editor bereits "
        "ungespeicherte Änderungen an einem GESPEICHERTEN Cloud-Skript, "
        "bricht das Tool ab, statt TradingViews Speichern-Rückfrage zu "
        "beantworten. Steht dagegen kein gespeichertes Skript dahinter -- "
        "ungebundene Session ODER Bindung an einen nie gespeicherten Entwurf "
        "--, wird die Rückfrage mit 'Nicht speichern' beantwortet; der "
        "verworfene Text kommt in data.discarded_draft zurück. Ob ein "
        "Entwurf vorliegt, wird an der Skriptliste gemessen (die führt nur "
        "Gespeichertes); lässt sie sich nicht lesen, gilt die strengere "
        "Lesart und das Tool bricht ab. Damit ist dies der Weg aus einer "
        "Session, die an einen ungespeicherten Entwurf gebunden ist -- wer "
        "den Entwurf BEHALTEN will, nimmt stattdessen pine_save."
    ),
    side_effects=(
        "ersetzt den Inhalt des geoeffneten Pine-Editors durch TradingViews "
        "eigenes Template und löst dabei die Bindung der Editor-Session an "
        "ein zuvor gebundenes Cloud-Skript; verwirft dabei ggf. einen "
        "ungespeicherten Entwurf, hinter dem kein gespeichertes Cloud-Skript "
        "steht (liefert ihn in data.discarded_draft zurück); legt selbst "
        "KEIN Cloud-Skript an; "
        "öffnet den Editor ggf. zuvor (gemeinsame Chart-UI)"
    ),
    smoke=SmokeCall(params={"script_type": "indicator"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt script_type, source, "
        "cloud_script_created (immer false), discarded_draft (verworfener "
        "Entwurf oder null)"
    ),
    params=(
        Param("script_type", str, default="indicator", description="'indicator' (Vorgabe), 'strategy' oder 'library'"),
        *_BROWSER_PARAMS,
    ),
)
async def pine_create_editor_template(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    script_type = (overrides.get("script_type") or "indicator").strip().lower()
    if script_type not in _VALID_SCRIPT_TYPES:
        return build_result(
            False,
            "invalid_parameter",
            data={"requested": script_type, "valid": sorted(_VALID_SCRIPT_TYPES)},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    sleeper = sleep or asyncio.sleep

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        # Steht bereits ein "Ungespeicherte Aenderungen"-Dialog offen (Rest
        # einer vorherigen Aktion), koennte der gleich folgende echte
        # Mausklick ihn statt des Menues treffen -- sein Vorgabe-Knopf
        # schreibt in die Cloud. Nichts anfassen.
        pre_existing_dialog = await pine_common.is_unsaved_changes_dialog_open(client)
        if not pre_existing_dialog.get("ok"):
            return build_result(
                False, "unsaved_dialog_check_failed", data={"detail": pre_existing_dialog.get("error", "")}
            )
        if pre_existing_dialog.get("present"):
            return build_result(
                False,
                "unsaved_changes_dialog_already_open",
                data={"dialog_type": pre_existing_dialog.get("dialog_type")},
                warnings=[
                    "TradingViews 'Ungespeicherte Aenderungen'-Dialog stand bereits offen "
                    f"({pre_existing_dialog.get('dialog_type')}) -- pine_create_editor_template hat NICHTS "
                    "geklickt. Dialog zuerst ueber eine andere Stelle klaeren."
                ],
            )

        # Ist die Session an ein bereits gespeichertes Cloud-Skript gebunden
        # UND traegt der Editor seither ungespeicherte Aenderungen, wuerde
        # die Menueauswahl TradingViews eigene Rueckfrage ausloesen (deren
        # Vorgabe-Knopf schreibt in die Cloud) -- pine_create_editor_template beantwortet diese
        # Rueckfrage NIE, sondern bricht vorher ab. Ist die Session dagegen
        # UNGEBUNDEN, kann kein Cloud-Skript ueberschrieben werden -- ein
        # ungespeicherter Entwurf wird dort bewusst verworfen (s. unten,
        # Moduldocstring).
        binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
        if not binding.get("ok"):
            return build_result(False, "binding_state_check_failed", data={"detail": binding.get("reason", "")})

        save_state = await client.evaluate(SAVE_STATE_EXPRESSION)
        if not save_state.get("ok"):
            return build_result(False, "unsaved_state_check_failed", data={"detail": save_state.get("error", "")})

        bound = bool(binding.get("bound"))
        unsaved = bool(save_state.get("unsaved"))

        # `bound` allein sagt nicht, ob echte Cloud-Arbeit
        # dranhaengt. TradingView vergibt die `script_id` bereits fuer einen
        # nie gespeicherten Entwurf -- der meldet `bound: true`, obwohl es
        # kein Cloud-Skript gibt, das die Rueckfrage gefaehrden koennte.
        # Genau diese Verwechslung machte den Zustand unaufloesbar: der
        # Abbruch unten verwies auf "erst speichern", waehrend `pine_save`
        # seinerseits mit `bound_to_different_script` abwies.
        #
        # Der Listen-Roundtrip laeuft nur, wenn sonst abgebrochen wuerde.
        binding_target = "saved"
        if bound and unsaved:
            binding_target = await pine_common.classify_binding_target(client, binding.get("script_id"))

        if bound and unsaved and binding_target != "draft":
            return build_result(
                False,
                "unsaved_changes_in_editor",
                data={
                    "bound_script_name": binding.get("script_name"),
                    "bound_script_title": binding.get("script_title"),
                    # Sagt, worauf die Ablehnung beruht: "saved" ist gemessen
                    # (die ID steht in der Bibliothek), "unknown" heisst, die
                    # Liste war nicht lesbar -- dann gilt die strengere Lesart.
                    "binding_target": binding_target,
                },
                warnings=[
                    "Der Pine-Editor traegt ungespeicherte Aenderungen an einem bereits "
                    "gebundenen Cloud-Skript. TradingViews Rueckfrage 'Das Script speichern, "
                    "bevor Sie ein neues erstellen?' wuerde erscheinen -- pine_create_editor_template beantwortet "
                    "sie NIE (weder mit Speichern noch mit Nicht speichern). Erst speichern "
                    "oder den Editor-Inhalt selbst verwerfen, dann erneut versuchen."
                ]
                + (
                    [
                        "Ob hinter der Bindung ueberhaupt ein gespeichertes Skript steht, "
                        "liess sich NICHT feststellen (Skriptliste nicht lesbar) -- "
                        "abgelehnt wurde deshalb nach der strengeren Lesart."
                    ]
                    if binding_target == "unknown"
                    else []
                ),
            )

        # Entwurf mit lokal ungespeichertem Text: TradingViews Rueckfrage
        # wird gleich MIT "Nicht speichern" beantwortet, sobald sie
        # erscheint -- kein Cloud-Skript kann dabei ueberschrieben werden.
        # `discard_draft` steuert das im Poll unten; der verworfene Text
        # wird erst kurz vor dem Klick gelesen (s. `before_source`) und
        # bleibt bis dahin unangetastet.
        #
        # Gilt jetzt fuer BEIDE Entwurfslagen -- die ungebundene
        # Session und die an einen nie gespeicherten Entwurf gebundene. Beide
        # haben gemeinsam, was hier allein zaehlt: es gibt nichts in der
        # Cloud, das "Nicht speichern" beschaedigen koennte.
        discard_draft = unsaved and (not bound or binding_target == "draft")

        # Titel-Menue oeffnen -- der Knopf TOGGELT, deshalb erst pruefen, ob
        # bereits etwas offensteht, statt blind zu klicken.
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

        # "Neu erstellen" traegt weder data-name noch data-qa-id noch
        # aria-keyshortcuts -- verankert wird ueber aria-haspopup="menu", den
        # einzigen Eintrag des Titelmenues mit diesem Attribut.
        trigger = await client.evaluate(TRIGGER_RECT_EXPRESSION)
        if not trigger.get("ok"):
            return build_result(False, "new_menu_trigger_not_found", data={"detail": trigger.get("reason", "")})

        # Das Untermenue oeffnet NUR bei echtem Mauskontakt -- ein
        # synthetisches .click() aendert aria-expanded nachweislich nicht.
        await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": trigger["x"], "y": trigger["y"]})

        item_expression = render_js(
            "pine_new_menu_submenu_locate",
            CONTAINER_ID=safe_string(trigger.get("aria_controls") or ""),
            SCRIPT_TYPE=safe_string(script_type),
        )
        item: dict = {"ok": False, "reason": "not_polled"}
        for _attempt in range(SUBMENU_POLL_ATTEMPTS):
            await sleeper(SUBMENU_POLL_INTERVAL)
            item = await client.evaluate(item_expression)
            if item.get("ok"):
                break
        if not item.get("ok"):
            return build_result(
                False,
                "new_menu_item_not_found",
                data={"script_type": script_type, "detail": item.get("reason", "")},
            )

        before_source = await pine_common.get_source(client)
        if not before_source.get("ok"):
            return build_result(False, "source_check_failed", data={"detail": before_source.get("error", "")})

        # Die Auswahl selbst braucht ebenfalls echten Mauskontakt, kein
        # synthetisches .click() (dieselbe Kernmine wie beim Trigger).
        await keyboard.click_at(client, item["x"], item["y"])

        discarded_source = before_source.get("source") if discard_draft else None
        discard_clicked = False

        source_after = before_source
        for _attempt in range(NEW_RESULT_POLL_ATTEMPTS):
            await sleeper(NEW_RESULT_POLL_INTERVAL)

            warning = await pine_common.is_unsaved_changes_dialog_open(client)
            if warning.get("present"):
                if discard_draft and not discard_clicked and warning.get("dialog_type") == "warning-dialog":
                    # Ungebundener Entwurf: bewusst verwerfen statt zu
                    # speichern -- kein Cloud-Skript ist hier gefaehrdet. Der
                    # `confirm-dialog` kennt "Nicht speichern" nicht und faellt
                    # nie in diesen Zweig (er erscheint nur bei gebundener
                    # Session, die oben bereits abgefangen wurde).
                    discard_result = await client.evaluate(DISCARD_UNSAVED_DIALOG_EXPRESSION)
                    if not discard_result.get("ok"):
                        await pine_common.cancel_unsaved_changes_dialog(client)
                        return build_result(
                            False,
                            "discard_dialog_failed",
                            data={"script_type": script_type, "detail": discard_result.get("reason", "")},
                        )
                    discard_clicked = True
                    continue
                # Gebundene Session (sollte die Vorabpruefung oben eigentlich
                # ausschliessen) oder unerwarteter Dialogtyp -- NIE beantworten.
                await pine_common.cancel_unsaved_changes_dialog(client)
                return build_result(
                    False,
                    "unsaved_changes_dialog_appeared",
                    data={"script_type": script_type, "dialog_type": warning.get("dialog_type")},
                    warnings=[
                        "TradingView fragte beim Anlegen doch nach dem Speichern des "
                        "aktuellen Skripts -- pine_create_editor_template hat abgebrochen (Abbrechen geklickt, "
                        "weder gespeichert noch verworfen)."
                    ],
                )

            source_after = await pine_common.get_source(client)
            if source_after.get("ok") and source_after.get("source") != before_source.get("source"):
                break

        if not source_after.get("ok"):
            return build_result(False, "new_menu_click_had_no_effect", data={"script_type": script_type})

        # Erfolg wird an der WIRKUNG gemessen (ungebundene Session), nicht am
        # Nebeneffekt einer Textaenderung: TradingViews "Neu erstellen" setzt
        # JEDES Mal dasselbe Template -- beim zweiten Aufruf in Folge (selber
        # script_type) ist der Editor-Text deshalb zeichengleich zum
        # vorherigen Stand, obwohl der Klick gewirkt und die Bindung geloest
        # hat. Ein Textvergleich allein haette diesen Fall faelschlich als
        # Fehlschlag gemeldet (live reproduziert: ruft man `pine_create_editor_template` zweimal
        # hintereinander mit demselben script_type auf, scheiterte der zweite
        # Aufruf an genau dieser Fehlmessung, nicht an einer klebenden
        # Bindung).
        binding_after = await pine_common.get_binding_state_stable(client, sleep=sleep)
        if not binding_after.get("ok") or binding_after.get("bound"):
            return build_result(
                False,
                "session_still_bound_after_new",
                data={"script_type": script_type, "detail": binding_after},
            )

        return build_result(
            True,
            "ok",
            data={
                "script_type": script_type,
                "source": source_after.get("source", ""),
                "cloud_script_created": False,
                "discarded_draft": discarded_source,
            },
            side_effects=["pine_editor_inhalt_ersetzt", "pine_editor_session_entbunden"],
        )
