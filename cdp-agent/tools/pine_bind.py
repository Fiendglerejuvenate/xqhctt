# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_pine_open_script_in_editor`: die Editor-Session gezielt an ein bestehendes
Cloud-Skript binden -- der Schritt, ohne den "spaeter aendern" aus dem
Leitfall des Projekts nicht herstellbar ist.

**Warum es dieses Tool braucht (gemessen):** `pine_save`
aktualisiert ein bestehendes Skript nur, wenn die Editor-Session bereits an
genau dieses Skript gebunden ist -- bei fremder Bindung bricht es korrekt mit
`bound_to_different_script` ab. Der Weg ueber die `pine-facade`-API stellt
diese Bindung NICHT her -- gemessen 25.07.2026 an zwei eigens angelegten
Skripten: der Quelltext von `A` liess sich per `editor.setValue()` in eine an
`B` gebundene Session schreiben, der Bindungszeiger blieb unveraendert auf `B`
(gleiche `scriptIdPart`). Damit gab es bis hier keinen Weg, ein bestimmtes
Skript zum Ziel zu machen. (Das Schreiben in den Editor ueber diesen Weg gibt
es inzwischen nicht mehr -- `tv_pine_get_script_source` liest nur noch; die
Messung bleibt der Grund, warum es dieses Tool braucht.)

**Der Weg, der bindet:** TradingViews eigener Oeffnen-Dialog
(`[data-name="open-user-script-dialog"]`) -- die Auswahl einer Zeile setzt
den Bindungszeiger (`scriptIdPart` wechselt auf das gewaehlte Skript,
gemessen). Dieses Tool fuehrt genau diesen Weg aus:
Titel-Menue -> "Skript oeffnen..." -> Suchfeld -> Zeile mit EXAKT passendem
Namen -> echter Mausklick -> Bindungswechsel nachlesen -> Dialog schliessen.

**Eigenes Tool neben `tv_pine_get_script_source` (eigene Design-Entscheidung):**
die beiden trennt LESEN von BEARBEITEN. `tv_pine_get_script_source` holt den
Quelltext ueber die facade-API und gibt ihn zurueck -- unter 1s, ohne den
Editor auch nur zu oeffnen (der schnelle Lese-/Readback-Weg, den auch der
Live-Testbestand an vielen Stellen nutzt). Dieses Tool hier geht ueber die
Oberflaeche: rund 5-8s, es ersetzt den Editor-Inhalt und kann TradingViews
`warning-dialog` ausloesen -- dafuer bindet es. Wer am Original
weiterarbeiten will, ruft deshalb ausdruecklich
`tv_pine_open_script_in_editor`.

**Ungespeicherte Aenderungen im Editor -- der Bindungszustand entscheidet:**
waehlt man bei ungespeichertem Stand im Oeffnen-Dialog ein Skript aus,
erscheint TradingViews Rueckfrage "Das Script speichern, bevor Sie ein neues
oeffnen?". Ob dieses Tool sie beantworten darf, haengt daran, ob ueberhaupt
ein Cloud-Skript Schaden nehmen kann:

- **Gebundene Session -> Abbruch, wie bisher.** Hier wuerde "Speichern"
  (`ok-btn`) das gebundene Cloud-Skript ueberschreiben und "Nicht speichern"
  Nutzerarbeit verwerfen. Beide Wirkungen darf dieses Tool nicht
  herbeifuehren; der Zustand wird VOR dem ersten Klick gelesen und der Aufruf
  ehrlich abgebrochen.
- **Ungebundene Session -> Entwurf wird verworfen.** Es gibt kein
  Cloud-Skript, in das "Speichern" schreiben koennte -- "Nicht speichern"
  (`dontSave-btn` im `warning-dialog`) verwirft nur lokal ungespeicherten
  Text. Dieser Zustand ist der NORMALFALL: frisch geladenes TradingView
  traegt immer einen ungespeicherten Entwurf, und die frueher pauschale
  Verweigerung machte den Oeffnen-Weg damit im Regelfall unbenutzbar. Der
  verworfene Text wird vor dem Klick gelesen und kommt als `discarded_draft`
  im Ergebnis zurueck. Gleiches Vorgehen und derselbe Baustein wie in
  `pine_new.py`.

Erscheint der `confirm-dialog` (gebundene Session) wider Erwarten trotzdem,
wird er ueber seinen Abbrechen-Knopf geschlossen und der Aufruf als
Fehlschlag gemeldet -- er kennt "Nicht speichern" ohnehin nicht.

**Bestehende Sicherheitsregel eingehalten:** wer einen von TradingViews eigenen
Schreibwegen benutzt, liest vorher denselben Zustand wie `pine_save`. Der
Oeffnen-Dialog schreibt zwar selbst nichts, sein Auswahl-Klick fuehrt aber in
den Speichern-Dialog -- die Pruefung auf einen bereits offenen
"Ungespeicherte Aenderungen"-Dialog steht deshalb auch hier vor dem ersten
echten Mausklick.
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
from .registry import Param, SmokeSkip, tool

MENU_OPEN_EXPRESSION = load_js("pine_open_dialog_menu_open")
MENU_ITEM_CLICK_EXPRESSION = load_js("pine_open_dialog_menu_item_click")
DIALOG_STATE_EXPRESSION = load_js("pine_open_dialog_state")
DIALOG_CLOSE_EXPRESSION = load_js("pine_open_dialog_close")
# Derselbe Baustein, den `pine_save` zum Nachlesen benutzt -- hier fuer die
# Vorabpruefung "traegt der Editor ungespeicherte Aenderungen?".
SAVE_STATE_EXPRESSION = load_js("pine_save_state")
# Beantwortet die Rueckfrage bei UNGEBUNDENER Session mit "Nicht speichern"
# (verwirft den lokalen Entwurf, kein Cloud-Skript gefaehrdet) -- derselbe
# Baustein wie in `pine_new.py`, nur fuer diesen einen Fall vorgesehen.
DISCARD_UNSAVED_DIALOG_EXPRESSION = load_js("pine_editor_unsaved_dialog_discard")

# Gemessen (25.07.2026, `tests/test_pine_dialogs_live_smoke.py`): das
# Titel-Menue steht nach ~0.8s, der Oeffnen-Dialog braucht in einer laengeren
# Sitzung erkennbar laenger als 2s, und eine zu frueh befuellte Suchbox
# filtert gar nicht. Deshalb ueberall Poll statt fester Wartezeit -- gleiche
# Fehlerklasse wie POST_CTRL_S_POLL_* in `pine_save.py`.
MENU_POLL_INTERVAL = 0.2
MENU_POLL_ATTEMPTS = 15
DIALOG_POLL_INTERVAL = 0.3
DIALOG_POLL_ATTEMPTS = 20
ROW_POLL_INTERVAL = 0.3
ROW_POLL_ATTEMPTS = 20
# Nach dem Auswahl-Klick: TradingView laedt das Skript und setzt den
# Bindungszeiger -- ueber die Cloud, also mit Netz-Roundtrip.
BIND_POLL_INTERVAL = 0.3
BIND_POLL_ATTEMPTS = 20

_Sleep = Optional[Callable[[float], Awaitable[None]]]


def binding_matches(binding: dict, name: str) -> bool:
    """Traegt die gemeldete Bindung genau `name` (EDITOR-Name,
    case-insensitive)?

    Frueher wurde auch gegen `script_title` geprueft. Dieser
    Zweig war hier von vornherein wirkungslos: `name` kommt aus der Auswahl
    im Oeffnen-Dialog, und der listet ausschliesslich Editor-Namen
    (s. `cdp/js/pine_open_dialog_locate_row.js`) -- ein Code-Name findet dort
    keine Zeile und erreicht diese Nachpruefung nie. Dazu traegt
    `script_title` den Code-Namen ohnehin nicht verlaesslich (live gemessen
    02.08.2026, s. `pine_save.bound_code_name()`), sodass der Zweig faktisch
    den Editor-Namen ein zweites Mal verglich.

    Anders als in `pine_save()` wird hier NICHT in der Cloud-Liste
    nachgeschlagen: diese Funktion laeuft in einer Poll-Schleife nach dem
    Klick, ein Netz-Roundtrip je Runde waere teuer und ohne Nutzen -- der
    gesuchte Name IST ein Editor-Name.
    """
    if not binding.get("bound"):
        return False
    bound_name = (binding.get("script_name") or "").strip().lower()
    return bool(bound_name) and name.strip().lower() == bound_name


async def _close_dialog(client) -> None:
    """Schliesst den Oeffnen-Dialog best-effort (wirft nie) -- ein offen
    gebliebener Dialog laesst nachfolgende Klicks ins Leere laufen."""
    try:
        await client.evaluate(DIALOG_CLOSE_EXPRESSION)
    except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
        pass


@tool(
    name="tv_pine_open_script_in_editor",
    description=(
        "Bindet die Pine-Editor-Session an ein bestehendes Cloud-Skript "
        "(exakter EDITOR-NAME, Groß-/Kleinschreibung egal) -- über "
        "TradingViews eigenen Öffnen-Dialog, den einzigen gemessenen Weg, "
        "der den Bindungszeiger umstellt. Adressiert wird ausschließlich "
        "über den Editor-Namen, den Eintrag in TradingViews Bibliothek: der "
        "Öffnen-Dialog listet nur diesen. Ein CODE-NAME (der Titel aus dem "
        "indicator()/strategy()-Aufruf) findet hier KEINE Zeile -- wer nur "
        "ihn kennt, schlägt den Editor-Namen erst über tv_pine_list_scripts "
        "nach. Erst nach dem Binden aktualisiert pine_save dieses "
        "Skript (status: saved_updated); tv_pine_get_script_source liest den "
        "Quelltext nur AUS und fasst den Editor gar nicht erst an. Nur "
        "exakter Namenstreffer, bei mehreren "
        "gleichnamigen Skripten Abbruch -- gleichnamig zählt dabei ohne "
        "Rücksicht auf Groß-/Kleinschreibung. Trägt der Editor ungespeicherte "
        "Änderungen an einem bereits GEBUNDENEN Skript, bricht das Tool ab, "
        "statt TradingViews Speichern-Rückfrage zu beantworten. Ist die "
        "Session dagegen UNGEBUNDEN (Normalfall nach dem Laden von "
        "TradingView), wird der lokale Entwurf verworfen -- kein Cloud-Skript "
        "kann dabei Schaden nehmen; der verworfene Text kommt als "
        "'discarded_draft' zurück. Dauert rund 5-8s (Oberflächenweg mit "
        "Cloud-Roundtrip), während das bloße LESEN des Quelltextes über "
        "tv_pine_get_script_source unter 1s bleibt."
        " GRENZE: Es sieht nur die EIGENE Bibliothek. Ein fremdes "
        "Chart-Skript (pineId beginnt mit PUB;) findet es NICHT -- weder "
        "dieses Tool noch tv_pine_get_script_source; dort kommt "
        "script_not_found. Den Quelltext eines solchen Skripts liest "
        "tv_pine_open_chart_indicator_source über die Entity-ID aus "
        "tv_chart_get_state."
    ),
    side_effects=(
        "wählt das Skript in TradingViews Öffnen-Dialog aus: die "
        "Editor-Session wird an dieses Cloud-Skript GEBUNDEN und dessen "
        "Quelltext ersetzt den Editor-Inhalt -- ein nachfolgendes pine_save "
        "mit demselben Namen aktualisiert damit dieses Skript; öffnet den "
        "Editor ggf. zuvor (gemeinsame Chart-UI); schreibt selbst NICHTS "
        "in die Cloud"
    ),
    smoke=SmokeSkip(
        reason=(
            "verändert den Bindungszustand der Editor-Session -- damit das "
            "SCHREIBZIEL des nächsten pine_save. Ein generischer "
            "Konformitätslauf dürfte das nicht nebenbei tun; geprüft wird "
            "gegen eigens angelegte zz_test_-Skripte in "
            "tests/test_pine_bind_live_smoke.py"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, script_id, bound_script_name, "
        "previous_script_name; status 'bound' bei erfolgreichem Wechsel"
    ),
    params=(
        Param(
            "name",
            str,
            required=True,
            description=(
                "Exakter EDITOR-NAME des Zielskripts (case-insensitive) -- "
                "nicht der Code-Name, den der Öffnen-Dialog nicht kennt"
            ),
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def pine_bind(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        return await bind_to_target(client, name, sleep=sleep)


async def bind_to_target(client, name: str, *, sleep: _Sleep = None) -> dict:
    """Die komplette Bindungs-Mechanik von `pine_bind()` -- herausgeloest,
    damit `pine_rename_editor_name()` sie fuer die Ausgangslage "Ziel noch nicht im
    Editor geladen" wiederverwenden kann, statt sie nachzubauen. Erwartet
    einen bereits offenen Editor (`pine_common.ensure_editor_open()` liegt
    beim Aufrufer, ebenso `chart_lock()`)."""
    sleeper = sleep or asyncio.sleep

    # Steht einer von TradingViews "Ungespeicherte Aenderungen"-Dialogen
    # bereits offen, wuerde der spaetere ECHTE Mausklick auf die
    # Dialogzeile moeglicherweise ihn treffen -- sein Vorgabe-Knopf
    # schreibt in die Cloud. Nichts anfassen.
    pre_existing = await pine_common.is_unsaved_changes_dialog_open(client)
    if not pre_existing.get("ok"):
        return build_result(False, "unsaved_dialog_check_failed", data={"detail": pre_existing.get("error", "")})
    if pre_existing.get("present"):
        return build_result(
            False,
            "unsaved_changes_dialog_already_open",
            data={"name": name, "dialog_type": pre_existing.get("dialog_type")},
            warnings=[
                "TradingViews 'Ungespeicherte Aenderungen'-Dialog stand bereits offen "
                f"({pre_existing.get('dialog_type')}) -- pine_bind hat NICHTS geklickt. "
                "Dialog zuerst ueber eine andere Stelle klaeren."
            ],
        )

    # Ungespeicherte Aenderungen loesen beim Auswaehlen TradingViews
    # Rueckfrage aus. Ob sie beantwortet werden darf, entscheidet der
    # BINDUNGSZUSTAND: an einem gebundenen Cloud-Skript wuerde "Speichern"
    # ueberschreiben und "Nicht speichern" Nutzerarbeit verwerfen -- dort
    # bleibt es beim Abbruch. Bei UNGEBUNDENER Session existiert kein
    # Cloud-Skript, das Schaden nehmen koennte; der lokale Entwurf wird
    # bewusst verworfen (gleiches Vorgehen wie in `pine_new.py`).
    previous = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not previous.get("ok"):
        return build_result(False, "binding_state_check_failed", data={"detail": previous.get("reason", "")})

    state = await client.evaluate(SAVE_STATE_EXPRESSION)
    if not state.get("ok"):
        return build_result(False, "editor_state_check_failed", data={"detail": state.get("error", "")})
    if state.get("unsaved") is None:
        return build_result(
            False,
            "unsaved_state_unknown",
            data={"name": name},
            warnings=[
                "Ob der Editor ungespeicherte Aenderungen traegt, liess sich nicht "
                "feststellen -- pine_bind hat NICHTS geklickt (im Zweifel scheitern "
                "statt raten)."
            ],
        )

    bound = bool(previous.get("bound"))
    unsaved = bool(state.get("unsaved"))

    if bound and unsaved:
        return build_result(
            False,
            "unsaved_changes_in_editor",
            data={
                "name": name,
                # Heisst, was es ist -- der Anzeigetext des
                # Titel-Knopfes, kein Name im Sinne des Begriffspaars.
                "title_button_text": state.get("title"),
                "bound_script_name": previous.get("script_name"),
                "bound_script_title": previous.get("script_title"),
            },
            warnings=[
                "Der Pine-Editor traegt ungespeicherte Aenderungen an einem bereits "
                "gebundenen Cloud-Skript. Ein Bindungswechsel wuerde TradingViews "
                "Rueckfrage 'Das Script speichern, bevor Sie ein neues oeffnen?' "
                "ausloesen -- pine_bind beantwortet sie bei gebundener Session NIE "
                "(weder mit Speichern, das dieses Cloud-Skript ueberschreibt, noch mit "
                "Nicht speichern, das die Aenderungen verwirft). Erst speichern oder "
                "den Editor-Inhalt selbst verwerfen, dann erneut binden."
            ],
        )

    # Ungebundener Entwurf mit lokal ungespeichertem Text -- der Normalfall
    # direkt nach dem Laden von TradingView. Die Rueckfrage wird gleich MIT
    # "Nicht speichern" beantwortet, sobald sie erscheint; der verworfene
    # Text wird vorher gelesen und im Ergebnis zurueckgegeben.
    discard_draft = (not bound) and unsaved
    discarded_source: Optional[str] = None
    if discard_draft:
        draft = await pine_common.get_source(client)
        if not draft.get("ok"):
            return build_result(False, "source_check_failed", data={"detail": draft.get("error", "")})
        discarded_source = draft.get("source")

    opened_menu = await client.evaluate(MENU_OPEN_EXPRESSION)
    if not opened_menu.get("ok"):
        return build_result(False, "title_menu_failed", data={"detail": opened_menu.get("reason", "")})

    clicked_item = {"ok": False, "reason": "not_polled"}
    for _attempt in range(MENU_POLL_ATTEMPTS):
        await sleeper(MENU_POLL_INTERVAL)
        clicked_item = await client.evaluate(MENU_ITEM_CLICK_EXPRESSION)
        if clicked_item.get("ok"):
            break
    if not clicked_item.get("ok"):
        return build_result(False, "open_item_not_found", data={"detail": clicked_item.get("reason", "")})

    dialog = {"ok": True, "present": False}
    for _attempt in range(DIALOG_POLL_ATTEMPTS):
        await sleeper(DIALOG_POLL_INTERVAL)
        dialog = await client.evaluate(DIALOG_STATE_EXPRESSION)
        if dialog.get("present") and dialog.get("has_search"):
            break
    if not (dialog.get("present") and dialog.get("has_search")):
        await _close_dialog(client)
        return build_result(False, "open_dialog_not_available", data={"name": name, "detail": dialog})

    search_expression = render_js("pine_open_dialog_search", NAME=safe_string(name))
    locate_expression = render_js("pine_open_dialog_locate_row", NAME=safe_string(name))

    row = {"ok": False, "reason": "not_polled"}
    for _attempt in range(ROW_POLL_ATTEMPTS):
        typed = await client.evaluate(search_expression)
        if typed.get("ok"):
            await sleeper(ROW_POLL_INTERVAL)
            row = await client.evaluate(locate_expression)
            if row.get("ok"):
                break
        else:
            await sleeper(ROW_POLL_INTERVAL)
    if not row.get("ok"):
        await _close_dialog(client)
        return build_result(
            False,
            "script_not_found",
            data={"requested": name, "detail": row.get("reason", ""), "rows_seen": row.get("rows")},
        )
    if row.get("matches", 1) > 1:
        # Mehrere gleichnamige Skripte: welches gemeint ist, entscheidet
        # dieses Tool nicht -- das falsche waere das falsche Schreibziel.
        await _close_dialog(client)
        return build_result(
            False,
            "ambiguous_script_name",
            data={"requested": name, "matches": row.get("matches")},
            warnings=[
                f"{row.get('matches')} Skripte tragen exakt den Namen {name!r} -- pine_bind "
                "waehlt keines aus. Erst eindeutig umbenennen."
            ],
        )

    await keyboard.click_at(client, row["x"], row["y"])

    binding = previous
    discard_clicked = False
    for _attempt in range(BIND_POLL_ATTEMPTS):
        await sleeper(BIND_POLL_INTERVAL)
        warning = await pine_common.is_unsaved_changes_dialog_open(client)
        if warning.get("present"):
            if discard_draft and not discard_clicked and warning.get("dialog_type") == "warning-dialog":
                # Ungebundener Entwurf: bewusst verwerfen statt zu speichern
                # -- kein Cloud-Skript ist hier gefaehrdet. Der
                # `confirm-dialog` (gebundene Session) kennt "Nicht speichern"
                # nicht und faellt nie in diesen Zweig.
                discard_result = await client.evaluate(DISCARD_UNSAVED_DIALOG_EXPRESSION)
                if not discard_result.get("ok"):
                    await pine_common.cancel_unsaved_changes_dialog(client)
                    await _close_dialog(client)
                    return build_result(
                        False,
                        "discard_dialog_failed",
                        data={"name": name, "detail": discard_result.get("reason", "")},
                    )
                discard_clicked = True
                continue
            # Gebundene Session (die Vorabpruefung schliesst sie eigentlich
            # aus) oder unerwarteter Dialogtyp -- NIE beantworten.
            await pine_common.cancel_unsaved_changes_dialog(client)
            await _close_dialog(client)
            return build_result(
                False,
                "unsaved_changes_dialog_appeared",
                data={"name": name, "dialog_type": warning.get("dialog_type")},
                warnings=[
                    "TradingView fragte beim Auswaehlen nach dem Speichern des aktuellen "
                    "Skripts -- pine_bind hat abgebrochen (Abbrechen geklickt, weder "
                    "gespeichert noch verworfen). Die Bindung wurde NICHT umgestellt."
                ],
            )
        binding = await pine_common.get_binding_state(client)
        if binding_matches(binding, name):
            break

    await _close_dialog(client)

    if not binding_matches(binding, name):
        return build_result(
            False,
            "binding_not_changed",
            data={
                "requested": name,
                "bound_script_name": binding.get("script_name"),
                "bound_script_title": binding.get("script_title"),
            },
            warnings=[
                "Die Zeile wurde angeklickt, der Bindungszeiger zeigt aber nicht auf "
                f"{name!r} -- pine_bind meldet das als Fehlschlag, statt eine Bindung zu "
                "behaupten, auf die sich pine_save verlassen wuerde."
            ],
        )

    return build_result(
        True,
        "bound",
        data={
            "name": name,
            "script_id": binding.get("script_id"),
            "bound_script_name": binding.get("script_name"),
            "bound_script_title": binding.get("script_title"),
            "previous_script_name": previous.get("script_name"),
            # Bei ungebundener Ausgangslage verworfener Entwurfstext -- damit
            # der Aufrufer sieht, was TradingViews Rueckfrage gekostet hat.
            "discarded_draft": discarded_source if discard_clicked else None,
        },
        side_effects=["pine_editor_session_gebunden", "pine_editor_inhalt_ersetzt"],
    )
