"""`pine_save`: Skript per Ctrl+S in die TradingView-Cloud speichern -- die
gefaehrlichste Einzelaktion dieser Tool-Gruppe (Ueberschreibpfad geschlossen,
s. Sicherheitsbefund unten).

**Gemessener Sicherheitsbefund:** `Ctrl+S` speichert bei
einer an ein benanntes Cloud-Skript GEBUNDENEN Editor-Session sofort --
BEVOR irgendein Nachher-Check greifen kann. Der fruehere Entwurf pruefte den
Namensdialog erst NACH dem Tastendruck und meldete `ok:false`, wenn keiner
erschien -- das war zu spaet: die Speicherung hatte zu diesem Zeitpunkt
bereits stattgefunden. Live reproduziert (24.07.2026, an einem eigens
angelegten Testskript, s. `tests/test_pine_live_smoke.py`): der alte Pfad
ueberschreibt, ohne das im Ergebnis ehrlich zu melden.

**Neuer Entwurf: der Bindungszustand wird VOR dem Tastendruck festgestellt**
(`pine_common.get_binding_state_stable()`, s. `cdp/js/pine_editor_binding_state.js`
fuer den gemessenen Befund -- Redux-State ueber React-Fiber, NICHT der
lokalisierte Titel-Text; die STABILE Variante pollt auf zwei uebereinstimmende
Lesungen, s. dortiger Docstring -- gemessener Hydration-Race auf
frisch navigierten Tabs):

- Ist die Session an ein Cloud-Skript gebunden UND das gebundene Skript
  traegt NICHT den angeforderten `name` (Name oder Titel, case-insensitive):
  `ok:false`, **kein** Fokus-Klick, **kein** `Ctrl+S` -- der Aufruf haette
  sonst das gebundene FREMDE Skript getroffen, unabhaengig vom angegebenen
  Namen.
- Ist die Session an ein Cloud-Skript gebunden UND das gebundene Skript
  traegt bereits den angeforderten `name`: `Ctrl+S` speichert erwartungsgemaess
  DIREKT (kein Namensdialog) -- Ergebnis `status: saved_updated`.
- Ist die Session UNGEBUNDEN (noch nie in diesem Tab gespeichert/geoeffnet):
  `Ctrl+S` oeffnet den Namensdialog, `name` wird eingetippt und bestaetigt --
  Ergebnis `status: saved_new`.
- Kann der Bindungszustand nicht gelesen werden: `ok:false`, **kein**
  Tastendruck (im Zweifel scheitern statt raten).

**Wo der Schutz ansetzt -- entschieden und gemessen:** am
EIGENEN Auslöser, nicht an TradingViews Schreibvorgang. Der Editor kennt
mehrere Wege, die ohne Ctrl+S in die Cloud schreiben (alle am 25.07.2026 an
selbst angelegten `zz_test_`-Skripten gemessen):

- Kopfleisten-Knopf `[data-qa-id="pine-script-save-button"]` und Titel-Menue
  "Skript speichern" -- beide speichern DIREKT ins gebundene Skript, ohne
  Namensdialog, genau wie Ctrl+S.
- Titel-Menue "Umbenennen..." und "Kopie erstellen..." -- beide legen ein
  NEUES Cloud-Skript an (Skriptzahl +1) und binden die Session daran, statt
  ins vorher gebundene Skript zu schreiben. "Kopie erstellen" ist nur bei
  gespeichertem Editor-Stand anklickbar.
- Der Vorgabeknopf "Speichern" (`data-qa-id="yes-btn"`) im
  "Ungespeicherte Aenderungen"-Dialog -- schreibt ins gebundene Skript.

An diesen Wegen laesst sich kein Wachposten aufstellen: es sind
TradingViews eigene Oberflaechen-Elemente, jeder Nutzerklick loest sie
direkt aus, und die Suite bekommt davon nichts mit. Der Schutz gehoert
deshalb dorthin, wo die Suite SELBST einen Schreibvorgang auslöst -- vor
jedem eigenen Auslöser wird der Bindungszustand gelesen. **Regel fuer
kuenftige Tools:** wer einen dieser Wege benutzt (Umbenennen, Kopie
erstellen, Kopfleisten-Knopf), ruft vorher dieselbe Pruefung auf wie hier;
sie haengt bewusst nicht am Tastendruck, sondern an der Absicht zu
schreiben.

**Sonstiger Sicherheitsentwurf (unveraendert):**

- `name` ist Pflicht -- kein stiller Aufruf ohne bewusst gewaehltes Ziel.
- Ctrl+S braucht echten Fokus im Editor: ein CDP-Mausklick auf den lebendigen
  Editor-Container (`cdp.keyboard.click_at`), danach `press_save_shortcut`
  (synthetische Events reichen nicht, gemessen 23.07.2026).
- Der Namensdialog (`[data-name="rename-dialog"]`) wird ausschliesslich
  ueber `data-qa-id`-Selektoren bedient (`save-btn`/`cancel-btn`,
  lokalisierungsunabhaengig, gemessen 23.07.2026) -- kein Text-Matching.
- Schlaegt das Tippen des Namens oder das Bestaetigen fehl, wird der Dialog
  per `cancel-btn` geschlossen statt offen zu bleiben oder zu raten.
- **Systemische Absicherung gegen TradingViews "Ungespeicherte Aenderungen"-
  Dialoge** (`[data-name="confirm-dialog"]` und
  `[data-name="warning-dialog"]`, s. `pine_compile.py`-Docstring):
  steht der bereits offen (z. B. Ueberrest eines vorherigen `pine_compile_and_add_to_chart`-
  Aufrufs), wuerde der reale Fokus-Mausklick auf den Editor-Container
  moeglicherweise stattdessen auf diesen ueberlagernden Dialog treffen --
  dessen hervorgehobener Vorgabe-Knopf ist "Speichern". `pine_save` prueft
  deshalb VOR dem Fokus-Klick auf diesen Dialog und bricht ab, statt zu
  klicken, wenn er offensteht.
- Bleibt trotz erwartetem Namensdialog (ungebundener Zweig) nach `Ctrl+S`
  keiner sichtbar, greift weiterhin die alte Grenze (`saved_without_naming_
  dialog`, `ok:false`, nichts bestaetigt) -- jetzt als reines Sicherheitsnetz
  fuer den Fall, dass die Bindungspruefung selbst falsch lag, nicht mehr als
  Hauptpfad.
- **Nach dem Bestaetigen des Namensdialogs wird auf den Speicher-Zustand
  GEPOLLT, nicht einmal nach fester Frist gemessen.** TradingViews
  Antwortzeiten schwanken stark; ein einzelner Blick trifft entweder den
  fertigen Zustand oder er trifft ihn nicht, und beides sieht gleich aus.
  Der fruehere Entwurf wartete fest und las danach genau einmal -- er
  meldete `not_confirmed_saved` fuer ein Skript, das nachweislich in der
  Bibliothek lag. Ein `ok:false`, dem man nicht glauben darf, ist schaedlicher
  als gar keine Pruefung: wer darauf reagiert, speichert ein zweites Mal oder
  baut auf einem falschen Zustand weiter. Faellt die Bestaetigung erst
  spaeter, ist das ein Erfolg MIT gemeldeter Dauer
  (`confirmed_after_seconds`, `observe_timeline`), kein Fehlschlag.
  `not_confirmed_saved` bleibt dem Fall vorbehalten, dass die Bestaetigung
  ueber das GANZE Fenster ausbleibt.
- **Im DIREKTEN Speicherpfad (gebundene Session, `saved_updated`) entscheidet
  der Cloud-Stand, nicht der Speichern-Knopf** -- Befund vom 20.08.2026,
  s. Kommentar an `REVISION_POLL_INTERVAL`. Der DOM-Merker `unsaved` sagt nur,
  OB gerade ungespeicherte Aenderungen anliegen; er unterscheidet "gerade
  gespeichert" nicht von "war schon vorher gespeichert". Stand er vor dem
  Ctrl+S bereits auf `false`, meldete der fruehere Pfad `saved_updated`, ohne
  dass etwas geschrieben wurde -- die Cloud-Version blieb stehen, zweimal
  hintereinander reproduziert. Jetzt werden Version und Aenderungszeitpunkt
  des Zielskripts VOR dem Tastendruck gelesen und danach gepollt, bis sie sich
  aendern. Ist der Vorher-Stand nicht lesbar, wird gar nicht erst gedrueckt
  (`revision_check_failed`).
- **Der Editor bleibt nach dem Aufruf offen.** Speichern und Schliessen sind
  zwei Vorgaenge: waehrend der
  Arbeit am Skript wird mehrfach gespeichert, ohne den Editor jedesmal neu
  aufmachen zu muessen. Zum Schliessen gibt es `tv_ui_close_panel`
  (`panel="pine-editor"`). Der frueher hier eingebaute Zwangsschluss sollte
  verhindern, dass eine offene Editor-Bindung zu einem spaeteren,
  unerwarteten Schreibzugriff fuehrt -- diesen Schutz traegt die
  Bindungspruefung VOR jedem eigenen Auslöser (s. oben), nicht das Schliessen:
  TradingViews eigene Schreibwege (Kopfleisten-Knopf, Titel-Menue) stehen dem
  Nutzer ohnehin jederzeit offen, mit oder ohne diesen Aufruf.
"""

from __future__ import annotations

import asyncio
import time
from typing import Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import pine_code_name, pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeSkip, tool

DIALOG_STATE_EXPRESSION = load_js("pine_save_dialog_state")
DIALOG_CANCEL_EXPRESSION = load_js("pine_save_dialog_cancel")
SAVE_STATE_EXPRESSION = load_js("pine_save_state")
LIST_SCRIPTS_EXPRESSION = load_js("pine_scripts_list")

# Gemessen (24.07.2026): eine FESTE Wartezeit von 1.2s nach
# Ctrl+S reicht nicht immer -- unter Serverlast erschien der Namensdialog
# einmal live erst deutlich spaeter, eine feste Sleep-Pruefung meldete
# faelschlich "kein Dialog". Deshalb Poll statt fixer Sleep, Gesamtfenster
# ~3s (analog zum Server-Roundtrip-Fenster in `pine_compile.py`).
POST_CTRL_S_POLL_INTERVAL = 0.3
POST_CTRL_S_POLL_ATTEMPTS = 10

# Poll auf den Speicher-Zustand NACH dem Bestaetigen des
# Namensdialogs. Vorher wurde eine feste Frist abgewartet und der Zustand
# danach GENAU EINMAL gelesen -- ein zu frueher Blick ist von "nicht
# gespeichert" nicht zu unterscheiden und lieferte ein `ok:false` fuer einen
# Vorgang, der stattgefunden hatte. Das Fenster entspricht dem bisherigen
# Gesamtaufenthalt an dieser Stelle (feste Frist plus nachgelagerte
# Beobachtung), wird jetzt aber zum Entscheiden benutzt statt nur zum
# Aufzeichnen.
POST_CONFIRM_POLL_INTERVAL = 0.3
POST_CONFIRM_POLL_ATTEMPTS = 15

# Befund vom 20.08.2026: Der DIREKTE
# Speicherpfad belegt seinen Erfolg an der Cloud-Bibliothek, nicht mehr am
# DOM-Merker `unsaved` des Speichern-Knopfes. Der Merker sagt nur, OB gerade
# ungespeicherte Aenderungen anliegen -- nicht, ob DIESER Aufruf etwas bewirkt
# hat. Stand er schon VOR dem Ctrl+S auf "gespeichert" (nach einem
# Seiten-Neuladen reproduzierbar, obwohl neuer Text im Editor lag), ist er
# danach unveraendert `false`: die fruehere Pruefung brach in der ersten
# Poll-Runde ab und meldete `saved_updated` fuer einen Vorgang, der nie
# stattgefunden hat -- zweimal hintereinander, waehrend die Cloud-Version
# unveraendert stehen blieb. Version und Aenderungszeitpunkt in der Bibliothek
# aendern sich dagegen nur, wenn TradingView tatsaechlich geschrieben hat.
#
# Fenster grosszuegiger als POST_CTRL_S_POLL_* (3s): dort wird ein
# In-Page-Zustand gelesen, hier laeuft je Runde ein Server-Roundtrip -- und der
# Schreibvorgang selbst geht ueber denselben Server. Der Deckel ist ein
# Mehrfaches der bisher gemessenen Bestaetigungsdauer (3,1s am 04.08.2026) und
# kein Regelfall: der Poll bricht ab, sobald die Revision steigt.
REVISION_POLL_INTERVAL = 0.5
REVISION_POLL_ATTEMPTS = 20

# Feldauswahl. `saved`
# bleibt Standard-Set -- daran liest der Aufrufer ab, ob das Speichern
# wirklich ankam; `confirmed_after_seconds`/`observe_timeline` beschreiben nur
# noch, WIE LANGE die Bestaetigung gedauert hat, nicht OB sie eintrat.
# `title_button_text` tritt ausschliesslich in ok:false-Antworten auf (dort
# von der Feldauswahl ohnehin nicht beruehrt, s. field_selection.py), bleibt
# aber deklariert.
SAVE_FIELDS = FieldSpec(
    fields=(
        Field("name", standard=True),
        Field("saved", standard=True),
        Field("editor_name", standard=True),
        Field("code_name", standard=True),
        Field("title_button_text", kind=DIAGNOSTIC),
        # Die Cloud-Version des Skripts NACH dem Speichern -- der Wert, an dem
        # der direkte Pfad seinen Erfolg belegt. Diagnose, kein Fachdatum:
        # ob gespeichert wurde, steht in `saved`; die Versionsnummer sagt nur,
        # WORAN das gemessen wurde.
        Field("version", kind=DIAGNOSTIC),
        Field("confirmed_after_seconds", kind=DIAGNOSTIC),
        Field("observe_timeline", kind=DIAGNOSTIC),
    ),
)


async def _read_revision(client, script_id: Optional[str]) -> tuple[bool, Optional[dict]]:
    """Liest Version und Aenderungszeitpunkt des Skripts `script_id` aus der
    Cloud-Bibliothek -- der Wirkungsnachweis des direkten Speicherpfades
    (s. Kommentar an `REVISION_POLL_INTERVAL`).

    Rueckgabe `(gelesen, revision)`. `gelesen` sagt, ob die Liste ueberhaupt
    abrufbar war; nur dann traegt `revision` eine Aussage. `revision` ist
    `None`, wenn die Liste steht, das Skript darin aber fehlt -- ein nie
    gespeicherter Entwurf also, bei dem schon das Auftauchen in der Liste die
    gesuchte Aenderung ist.

    **Ein misslungener Lesezugriff ist nicht "unveraendert".** Genau dafuer
    stehen zwei Rueckgabewerte statt einem: `(False, None)` und `(True, None)`
    saehen sonst gleich aus und meinen das Gegenteil voneinander.
    """
    if not script_id:
        return False, None
    try:
        listing = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
    except Exception:  # noqa: BLE001 -- nicht gelesen ist nicht "unveraendert", s. Docstring
        return False, None
    if not listing.get("ok"):
        return False, None
    for entry in listing.get("scripts", []):
        if entry.get("id") == script_id:
            return True, {"version": entry.get("version"), "modified": entry.get("modified")}
    return True, None


async def _cancel_dialog(client) -> None:
    try:
        await client.evaluate(DIALOG_CANCEL_EXPRESSION)
    except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
        pass


async def bound_code_name(client, script_id: Optional[str]) -> Optional[str]:
    """Der CODE-Name des GEBUNDENEN Cloud-Skripts, ueber seine
    `script_id` in der pine-facade-Liste nachgeschlagen.

    Warum nicht aus dem Bindungszustand: dessen `script_title` (TradingViews
    Redux-`script.scriptTitle`) traegt den Code-Namen NICHT verlaesslich --
    live gemessen 02.08.2026 stand dort der Editor-Name, obwohl die
    Facade-Liste fuer dasselbe Skript einen abweichenden `scriptTitle`
    fuehrte. Die ODER-Pruefung in `pine_save()` lief damit ins Leere: ein
    Speichern unter dem Code-Namen brach mit `bound_to_different_script` ab,
    obwohl genau dieses Skript gebunden war.

    Warum NICHT aus dem Editor-Text (anders als `read_names()`): der Text
    sagt nichts darueber, welches CLOUD-Skript gebunden ist. Traegt der
    Editor den Quelltext von B, waehrend die Session an A gebunden ist,
    wuerde ein Abgleich gegen den Editor-Code-Namen `tv_pine_save --name B`
    freigeben -- und Ctrl+S schriebe B's Inhalt in A. Genau der
    Datenverlustpfad, den diese Pruefung schliesst. `read_names()` darf den
    Editor-Text lesen, weil es NACH dem Speichern laeuft und nichts
    entscheidet.

    Zum Roundtrip-Vorbehalt im Kopf von `pine_save()` (dort abgelehnt fuer
    die Phantom-Bindungs-Absicherung): der gilt fuer einen Abgleich VOR JEDEM
    Ctrl+S. Dieser hier laeuft nur, wenn der Zielname NICHT schon auf den
    Editor-Namen passt -- im Normalfall also gar nicht.

    Gibt `None` zurueck, wenn sich nichts Belastbares lesen laesst. Der
    Aufrufer wertet das als "kein Treffer" und bricht ab: im Zweifel
    scheitern statt ein Schreibziel zu behaupten.
    """
    if not script_id:
        return None
    try:
        listing = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
    except Exception:  # noqa: BLE001 -- im Zweifel kein Treffer, s. Docstring
        return None
    if not listing.get("ok"):
        return None
    for entry in listing.get("scripts", []):
        if entry.get("id") == script_id:
            return entry.get("code_name")
    return None


async def read_names(client) -> dict:
    """Liest beide Namen des Skripts im Editor frisch nach -- den
    EDITOR-NAMEN (Bibliothekseintrag) und den CODE-NAMEN (Titel aus dem
    indicator()/strategy()-Aufruf).

    Ersetzt das fruehere Rueckgabefeld `title`, das den Textinhalt des
    Titel-Knopfes trug (`cdp/js/pine_save_state.js`). Das war weder das eine
    noch das andere zuverlaessig: der Knopf zeigt den Editor-Namen erst ab
    dem Speichern und bei ungebundener Session den LOKALISIERTEN Platzhalter
    "Unbenanntes Skript" (gemessen 24.07.2026, s. Kopfkommentar von
    `cdp/js/pine_editor_binding_state.js`) -- auf lokalisierten Text stuetzt
    sich hier nichts.

    Stattdessen kommt der Editor-Name aus dem Bindungszustand (dem internen
    `scriptName`, locale-frei) und der Code-Name aus dem Editor-TEXT.

    Setzt einen offenen Editor und ein gehaltenes `chart_lock()` voraus --
    deshalb die direkten Bausteine statt der Tools `tv_pine_get_editor_name`/
    `tv_pine_get_code_name`, die beide selbst `chart_lock()` nehmen wuerden
    (`asyncio.Lock`, nicht reentrant -> Deadlock).

    Wirft nie: was sich nicht lesen laesst, kommt als `None` zurueck. Diese
    Angabe ist Beiwerk zum Speicher-Ergebnis und darf es nicht kippen.
    """
    editor_name = None
    code_name = None
    try:
        binding = await pine_common.get_binding_state(client)
        if binding.get("ok") and binding.get("bound"):
            editor_name = binding.get("script_name")
    except Exception:  # noqa: BLE001 -- Beiwerk, nie das Ergebnis kippen
        pass
    try:
        source = await pine_common.get_source(client)
        if source.get("ok"):
            code_name = pine_code_name.read_code_name(source.get("source", ""))
    except Exception:  # noqa: BLE001 -- Beiwerk, nie das Ergebnis kippen
        pass
    return {"editor_name": editor_name, "code_name": code_name}


async def _poll_after_confirm(client, *, sleep=None) -> tuple[dict, list[dict]]:
    """Pollt nach dem Bestaetigen des Namensdialogs auf den
    Speicher-Zustand und gibt den zuletzt LESBAREN Zustand samt roher
    Zeitreihe zurueck. Vorher lief hier eine reine Beobachtungsschleife,
    die das bereits gefallene Ergebnis nicht mehr aendern durfte.

    Bricht ab, sobald `unsaved` auf `False` steht UND kein Dialog mehr
    offen ist -- das ist die gesuchte Bestaetigung, und ab da hat weiteres
    Warten keinen Erkenntniswert. Bleibt der Zustand ueber das ganze
    Fenster aus, entscheidet der Aufrufer anhand des letzten Zustands.

    Warum die Zeitreihe erhalten bleibt, obwohl sie jetzt nicht mehr die
    einzige Aussage ist: sie zeigt, WIE LANGE die Bestaetigung gedauert hat.
    Das ist die Groessenordnung, an der sich das Fenster spaeter messen
    laesst -- eine feste Zahl waere hier nicht zu rechtfertigen, weil die
    Antwortzeit von einer fremden, schwankend belasteten Plattform kommt.

    Ein Lesefehler beendet den Poll NICHT: das Fenster laeuft weiter, die
    misslungene Runde steht mit `read_ok: False` in der Zeitreihe. Nur wenn
    keine einzige Runde lesbar war, traegt der zurueckgegebene Zustand
    `ok: False` -- dann ist nichts gemessen, und der Aufrufer meldet das,
    statt aus einem unlesbaren Zustand auf "nicht gespeichert" zu schliessen.
    """
    sleeper = sleep or asyncio.sleep
    start = time.monotonic()
    timeline: list[dict] = []
    state: dict = {"ok": False, "error": "kein Lesezugriff im Poll-Fenster gelungen"}
    for _attempt in range(POST_CONFIRM_POLL_ATTEMPTS):
        await sleeper(POST_CONFIRM_POLL_INTERVAL)
        current = await client.evaluate(SAVE_STATE_EXPRESSION)
        timeline.append(
            {
                "elapsed_seconds": round(time.monotonic() - start, 3),
                "read_ok": bool(current.get("ok")),
                "unsaved": current.get("unsaved"),
                "dialog_open": current.get("dialog_open"),
                # Heisst, was es ist -- der Textinhalt des Titel-Knopfes,
                # kein Name im Sinne des Begriffspaars editor_name/code_name.
                # Reines Diagnosefeld.
                "title_button_text": current.get("title"),
            }
        )
        if not current.get("ok"):
            continue
        state = current
        if current.get("unsaved") is False and not current.get("dialog_open"):
            break
    return state, timeline


async def complete_naming_dialog(client, name: str, *, sleep=None, status: str = "saved_new") -> dict:
    """Tippt den Namen in einen BEREITS GEOEFFNETEN `rename-dialog` und
    bestaetigt ihn (der Teil von `pine_save`, der NACH dem Erscheinen des
    Dialogs laeuft -- ausgelagert, damit derselbe Code live gegen einen
    Dialog geprueft werden kann, der nicht ueber Ctrl+S geoeffnet wurde, z. B.
    ueber "Kopie erstellen"; s. `tests/test_pine_live_smoke.py`). Setzt einen
    bereits sichtbaren Dialog voraus -- prueft das selbst nicht. `status`
    traegt den Erfolgs-Status ins Ergebnis -- `saved_new` fuer
    den ungebundenen Zweig (Vorgabe), `saved_updated`, falls ein Dialog
    entgegen der Erwartung im GEBUNDENEN Zweig erscheint (Name ist dort
    bereits als Ziel bestaetigt, s. `pine_save()`)."""
    type_expression = render_js("pine_save_dialog_type_name", NAME=safe_string(name))
    typed = await client.evaluate(type_expression)
    if not typed.get("ok"):
        await _cancel_dialog(client)
        return build_result(False, "dialog_type_failed", data={"detail": typed.get("reason", "")})

    confirmed = await client.evaluate(load_js("pine_save_dialog_confirm"))
    if not confirmed.get("ok"):
        await _cancel_dialog(client)
        return build_result(False, "dialog_confirm_failed", data={"detail": confirmed.get("reason", "")})

    # Gepollt statt einmal nach fester Frist gemessen. Der
    # Unterschied ist nicht die Wartezeit, sondern die Anzahl der Blicke: ein
    # einzelner Blick trifft entweder den fertigen Zustand oder er trifft ihn
    # nicht, und beides sieht gleich aus.
    state, poll_timeline = await _poll_after_confirm(client, sleep=sleep)
    if not state.get("ok"):
        return build_result(
            False,
            "save_state_check_failed",
            data={"detail": state.get("error", ""), "observe_timeline": poll_timeline},
        )

    # In den Fehlerpfaden bleibt der Titel-Knopf-Text als Diagnosefeld
    # erhalten -- gespeichert wurde dort nichts, ein editor_name/code_name-Paar
    # waere eine Aussage ueber einen Zustand, den dieser Aufruf nicht erreicht
    # hat. Die Zeitreihe kommt in BEIDEN Fehlerfaellen mit: sie unterscheidet
    # einen Zustand, der nie eintrat, von einem, der zu spaet eintrat.
    if state.get("dialog_open"):
        return build_result(
            False,
            "dialog_still_open",
            data={"name": name, "title_button_text": state.get("title"), "observe_timeline": poll_timeline},
            warnings=["Namensdialog ist nach dem Bestaetigen weiterhin offen -- nicht als gespeichert gemeldet."],
        )

    saved = state.get("unsaved") is False
    if not saved:
        return build_result(
            False,
            "not_confirmed_saved",
            data={"name": name, "title_button_text": state.get("title"), "observe_timeline": poll_timeline},
        )

    # Erfolgspfad: beide Namen frisch nachgelesen, statt den Knopf-Text zu
    # melden, der den Stand der letzten Speicherung trug.
    names = await read_names(client)
    data = {"name": name, **names, "saved": True}
    warnings = []
    # Die Zeitreihe nur mitgeben, wenn die Bestaetigung NICHT in der ersten
    # Runde stand -- dann ist sie ein Messwert (so lange hat es gedauert).
    # Im Regelfall bleibt der Erfolgsblock schlank.
    if len(poll_timeline) > 1:
        data["observe_timeline"] = poll_timeline
        data["confirmed_after_seconds"] = poll_timeline[-1]["elapsed_seconds"]
        warnings.append(
            "Das Speichern war erst nach "
            f"{poll_timeline[-1]['elapsed_seconds']}s bestaetigt, nicht sofort -- "
            "die rohe Zeitreihe steht in observe_timeline."
        )
    return build_result(
        True,
        status,
        data=data,
        warnings=warnings,
        side_effects=["pine_skript_in_cloud_gespeichert"],
    )


@tool(
    name="tv_pine_save",
    description=(
        "Speichert das Skript im Pine-Editor per Ctrl+S (macOS: Cmd+S) in "
        "die TradingView-Cloud. 'name' ist Pflicht und benennt das Ziel ausdrücklich. Der "
        "Bindungszustand der Editor-Session wird VOR dem Tastendruck "
        "festgestellt: ist die Session an ein Cloud-Skript "
        "gebunden, DESSEN NAME NICHT 'name' entspricht, bricht das Tool mit "
        "ok:false ab, OHNE Ctrl+S zu drücken -- ein Direkt-Speichern ohne "
        "Rückfrage könnte sonst ein anderes, gebundenes Skript "
        "überschreiben. Entspricht der gebundene Name 'name', wird direkt "
        "gespeichert (status: saved_updated). Ist die Session ungebunden, "
        "wird ein neues Skript über den Namensdialog angelegt (status: "
        "saved_new). Hängt die Session an einem nie GESPEICHERTEN Entwurf, "
        "gilt derselbe Weg wie bei einer ungebundenen Session -- es gibt "
        "kein Cloud-Skript, das überschrieben werden könnte, also wird "
        "regulär neu angelegt statt mit bound_to_different_script "
        "abzubrechen. Gemessen wird das an der Skriptliste (die führt nur "
        "Gespeichertes); lässt sie sich nicht lesen, gilt die strengere "
        "Lesart und der Aufruf bricht ab. "
        "Beim AKTUALISIEREN eines gebundenen Skripts (saved_updated) wird der "
        "Erfolg an der Cloud-Bibliothek belegt, nicht am Speichern-Knopf: "
        "Version und Änderungszeitpunkt des Zielskripts werden VOR dem "
        "Ctrl+S gelesen und danach gepollt, bis sie sich ändern. Der "
        "DOM-Merker unterscheidet 'gerade gespeichert' nicht von 'war schon "
        "vorher gespeichert' und meldete deshalb Erfolge, die nie "
        "stattfanden (gemessen 20.08.2026). Ist der Vorher-Stand nicht "
        "lesbar, wird gar nicht erst gedrückt (status: "
        "revision_check_failed). Trägt der Editor gar keine ungespeicherten "
        "Änderungen mehr, ist das Ziel bereits erreicht: ok:true mit status "
        "already_saved, ohne Tastendruck und ohne neue Version -- häufigste "
        "Ursache ist ein vorangegangenes tv_pine_compile_and_add_to_chart, "
        "das den Editor-Inhalt schon mitgespeichert hat. Vorher meldete "
        "dieser Fall ok:false/not_confirmed_saved_direct, weil sich die "
        "Revision nicht mehr änderte (gemessen 21.08.2026). "
        "Gedacht für pine_create_editor_template -> pine_set_editor_source -> pine_save "
        "(neu). Zum AKTUALISIEREN muss die Editor-Session bereits an das "
        "Zielskript gebunden sein -- dafür gibt es tv_pine_open_script_in_editor; "
        "tv_pine_get_script_source stellt diese Bindung NICHT her, es liest den "
        "Quelltext nur aus und fasst den Editor gar nicht an. Lässt den Editor OFFEN -- zum "
        "Schließen tv_ui_close_panel mit panel='pine-editor'. Liefert ohne "
        "weitere Angabe name, saved, editor_name und code_name; wie lange "
        "eine verzögerte Bestätigung gedauert hat (confirmed_after_seconds, "
        "observe_timeline) kommt nur auf Anforderung (fields, z. B. "
        "['+diagnose'])."
    ),
    side_effects=(
        "speichert das im Editor geoeffnete Skript in der TradingView-Cloud "
        "-- als NEUES Skript (ungebundene Session, Namensdialog) oder als "
        "AKTUALISIERUNG des per 'name' bestätigten, bereits gebundenen "
        "Skripts; bricht ohne jeden Tastendruck ab, wenn eine gebundene "
        "Session nicht zum angeforderten Namen passt; öffnet den Pine-Editor "
        "bei Bedarf und lässt ihn offen stehen"
    ),
    smoke=SmokeSkip(
        reason=(
            "könnte ein neues Skript dauerhaft in der TradingView-Cloud anlegen "
            "(kein verlässlicher Löschweg, analog layout_new_and_activate) -- pine_save "
            "läuft NUR gegen ein eigens angelegtes Test-Skript, nie im "
            "generischen Konformitätslauf"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, saved sowie die beiden nach dem "
        "Speichern frisch gelesenen Namen des Skripts: editor_name (der "
        "Eintrag in TradingViews Bibliothek) und code_name (der Titel aus dem "
        "indicator()/strategy()-Aufruf) -- das Standard-Set, ohne weitere "
        "Angabe. Was sich nicht lesen lässt, steht als null da und kippt "
        "das Speicher-Ergebnis nicht. Fehlerpfade tragen statt der beiden "
        "Namen title_button_text -- den bloßen Anzeigetext des "
        "Titel-Knopfes; Fehlerantworten kennen keine Feldauswahl und kommen "
        "immer vollständig. Status unterscheidet saved_new (neu angelegt) "
        "von saved_updated (bestehendes, per name bestätigtes Skript "
        "aktualisiert). Bestätigt TradingView das Speichern nicht sofort, "
        "sondern erst im Lauf des Poll-Fensters, ist das trotzdem ein Erfolg "
        "-- data trägt dann zusätzlich confirmed_after_seconds und die "
        "rohe Zeitreihe observe_timeline (beides Diagnosefelder, nur auf "
        "Anforderung), und eine Warnung nennt die Dauer. Erst wenn die "
        "Bestätigung über das GANZE Fenster ausbleibt, lautet der Status "
        "not_confirmed_saved. Im direkten Pfad (saved_updated) trägt data "
        "zusätzlich version -- die Cloud-Version nach dem Speichern, also "
        "den Wert, an dem der Erfolg gemessen wurde (Diagnosefeld). Bleibt "
        "sie über das ganze Fenster unverändert, lautet der Status "
        "not_confirmed_saved_direct und die Zeitreihe liegt bei"
    ),
    params=(
        Param(
            "name",
            str,
            required=True,
            description="Editor-Name, unter dem gespeichert werden soll (Eintrag in der Bibliothek)",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=SAVE_FIELDS,
)
async def pine_save(overrides: Optional[dict] = None, *, config=None, sleep=None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    sleeper = sleep or asyncio.sleep

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        # Kein Zwangsschluss mehr -- der Editor bleibt auf jedem Pfad offen
        # stehen. Geschlossen wird ueber tv_ui_close_panel, wenn der Nutzer es
        # will.
        return await _pine_save_with_open_editor(client, name, sleeper, sleep)


async def _pine_save_with_open_editor(client, name: str, sleeper, sleep) -> dict:
    """Der eigentliche Speicherablauf -- ausgelagert, damit `pine_save()`
    ihn in ein `try/finally` einbetten kann, das den Editor auf JEDEM Pfad
    schliesst (Erfolg oder Fehlschlag), statt die Schliessung an jedem
    einzelnen `return` zu wiederholen."""
    # Systemische Absicherung (s. Moduldocstring): steht der
    # "Ungespeicherte Aenderungen"-Dialog bereits offen, koennte der
    # gleich folgende REALE Fokus-Mausklick ihn statt des Editors treffen
    # -- sein Vorgabe-Knopf ist "Speichern". Nichts klicken, abbrechen.
    pre_existing_dialog = await pine_common.is_unsaved_changes_dialog_open(client)
    if not pre_existing_dialog.get("ok"):
        return build_result(
            False, "unsaved_dialog_check_failed", data={"detail": pre_existing_dialog.get("error", "")}
        )
    if pre_existing_dialog.get("present"):
        return build_result(
            False,
            "unsaved_changes_dialog_already_open",
            # Der erkannte Dialogtyp gehoert ins Ergebnis -- es gibt zwei,
            # mit unterschiedlichen Ausloesern.
            data={"name": name, "dialog_type": pre_existing_dialog.get("dialog_type")},
            warnings=[
                "TradingViews 'Ungespeicherte Aenderungen'-Dialog stand bereits offen "
                f"({pre_existing_dialog.get('dialog_type')}) -- pine_save hat NICHTS "
                "geklickt, um dessen Speichern-Knopf nicht versehentlich zu treffen. "
                "Dialog zuerst ueber eine andere Stelle klaeren."
            ],
        )

    # Kernstueck: der Bindungszustand MUSS vor dem
    # Tastendruck feststehen, nicht danach (s. Moduldocstring: Ctrl+S
    # speichert bei einer gebundenen Session sofort, ein Nachher-Check
    # kommt zu spaet). Reiner Lesezugriff, klickt/tippt nichts.
    #
    # `get_binding_state_stable()` statt der rohen
    # Einzellesung: auf einem gerade erst navigierten/neu angelegten Tab
    # kann die ERSTE Lesung kurzzeitig veraltet sein (Hydration-Race der
    # PineFacade, live gemessen mit Streuung ueber 10 Tab-Aufbauten --
    # 0.058s bis 0.228s bis zur ersten korrekten `bound:true`-Lesung, s.
    # `pine_common.get_binding_state_stable()`-Docstring) -- ungepollt
    # haette das genau den Datenverlustpfad wieder geoeffnet, den dieser
    # Schutz schliessen sollte
    # (faelschlich 'ungebunden' gelesen, Ctrl+S trifft live trotzdem die
    # echte Bindung). Die Pruefung ist ASYMMETRISCH (Kontrollrunde 1,
    # nicht nur "zwei gleiche Lesungen"): `bound:true` sofort verlaesslich,
    # `bound:false` erst nach dem vollen 2.0s-Fenster -- in einer warmen,
    # laengst offenen, tatsaechlich gebundenen Session (Regelfall) kostet
    # das nur den einen Lesezugriff, in einer tatsaechlich ungebundenen
    # Session bewusst das volle Fenster.
    #
    # Bewusst KEIN Abgleich gegen `pine_list_scripts()` hier
    # (Phantom-Bindung auf ein bereits geloeschtes Skript): zwei
    # eigens dafuer gebaute Live-Reproduktionen (Loeschen im selben Tab;
    # Loeschen ueber einen zweiten Tab mit Rueckwechsel) zeigten beide
    # Mal, dass TradingView den Redux-Bindungszeiger beim Loeschen selbst
    # zuverlaessig zuruecksetzt (bound:false danach) -- ein `pine_save`
    # mit dem vormaligen Namen nahm in beiden Faellen korrekt den
    # UNGEBUNDENEN Zweig und legte ehrlich ein NEUES Skript an
    # (`saved_new`, keine falsche `saved_updated`-Meldung). Der genaue
    # Altmechanismus, der 2018s einmalig beobachtete Phantom-Bindung
    # (`TV_MCP_LIVE_TEST_DIALOGCHECK_28c05e37`) erzeugt hat, blieb trotz
    # zweier gezielter Versuche unreproduziert -- offen dokumentiert,
    # nicht stillschweigend als erledigt behandelt. Ein
    # Abgleich gegen `pine_list_scripts()` wuerde ausserdem einen
    # zusaetzlichen Netzwerk-Roundtrip in genau die Pruefung einbauen,
    # die VOR jedem Ctrl+S schnell und zuverlaessig sein muss -- ohne
    # einen reproduzierbaren Schadensfall ist dieser Preis nicht
    # gerechtfertigt (Simplicity First: keine Absicherung gegen ein nicht
    # belegtes Szenario). Der bereits bestehende Namens-Mismatch-Zweig
    # (`bound_to_different_script` unten) faengt den einzigen bisher
    # tatsaechlich beobachteten Phantom-Fall ohnehin sicher ab.
    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return build_result(
            False,
            "binding_state_check_failed",
            data={"name": name, "detail": binding.get("reason", "")},
            warnings=[
                "Bindungszustand der Editor-Session konnte nicht festgestellt werden -- "
                "pine_save hat NICHTS geklickt und KEIN Ctrl+S gedrueckt (im Zweifel "
                "scheitern statt raten)."
            ],
        )

    bound = bool(binding.get("bound"))
    bound_name = (binding.get("script_name") or "").strip().lower()
    target = name.strip().lower()

    # Der Zielname darf den EDITOR-Namen des gebundenen Skripts
    # treffen -- oder dessen CODE-Namen. Frueher stand hier das
    # Redux-Feld `script_title`, das den Code-Namen nicht verlaesslich
    # traegt (s. `bound_code_name()`); der zweite Zweig war damit eine
    # Kopie des ersten und ein Speichern unter dem Code-Namen unmoeglich.
    #
    # Der Editor-Name wird ZUERST geprueft: er steht bereits gelesen da,
    # deckt den Normalfall ab und spart den Listen-Roundtrip.
    target_matches_binding = bound and bool(bound_name) and target == bound_name
    bound_code = None
    if bound and not target_matches_binding:
        bound_code = await bound_code_name(client, binding.get("script_id"))
        if bound_code and target == bound_code.strip().lower():
            target_matches_binding = True

    # Bevor die Bindung zum Abbruch fuehrt, wird geklaert, WORAN
    # sie haengt. Ein nie gespeicherter Entwurf traegt bereits eine
    # `script_id` und meldet `bound: true` -- es gibt aber kein Cloud-Skript,
    # das ein Ctrl+S beschaedigen koennte. Fuer diesen Fall gilt derselbe
    # Weg wie fuer eine ungebundene Session: Namensdialog, Neuanlage.
    #
    # Der Roundtrip laeuft NUR hier, also nur wenn sonst abgebrochen wuerde
    # -- nicht vor jedem Ctrl+S (s. Kommentar am Bindungsblock oben, der
    # genau das aus Laufzeitgruenden ablehnt).
    binding_target = "saved"
    if bound and not target_matches_binding:
        binding_target = await pine_common.classify_binding_target(client, binding.get("script_id"))
        if binding_target == "draft":
            # Wie ungebunden weiterfahren. Bleibt der erwartete Namensdialog
            # entgegen der Erwartung aus, faengt das Sicherheitsnetz am Ende
            # (`saved_without_naming_dialog`) den Fall ab -- es wird nichts
            # als gespeichert gemeldet, was nicht bestaetigt ist.
            bound = False

    if bound and not target_matches_binding:
        # Die Session ist an ein ANDERES, GESPEICHERTES Cloud-Skript gebunden
        # als das angeforderte Ziel -- Ctrl+S wuerde es unabhaengig vom
        # angegebenen 'name' direkt ueberschreiben. Nichts anfassen.
        return build_result(
            False,
            "bound_to_different_script",
            data={
                "requested_name": name,
                "bound_script_name": binding.get("script_name"),
                # Der in der Cloud-Liste nachgeschlagene Code-Name
                # des gebundenen Skripts statt des Redux-Felds `script_title`,
                # das hier den Editor-Namen doppelte. Null, wenn die Liste
                # nicht lesbar war -- dann ist die Ablehnung auf den
                # Editor-Namen allein gestuetzt.
                "bound_script_code_name": bound_code,
                # Sagt, auf welcher Grundlage abgelehnt wurde --
                # "saved" heisst gemessen (die ID steht in der Bibliothek),
                # "unknown" heisst, die Liste war nicht lesbar und es gilt
                # die strengere Lesart.
                "binding_target": binding_target,
            },
            warnings=[
                "Die Editor-Session ist bereits an ein anderes Cloud-Skript gebunden "
                f"({binding.get('script_name')!r}) als das angeforderte Ziel ({name!r}). "
                "pine_save hat NICHTS geklickt und KEIN Ctrl+S gedrueckt -- ein "
                "Direkt-Speichern haette das gebundene Skript ueberschrieben. "]
            + (
                [
                    "Ob hinter der Bindung ueberhaupt ein gespeichertes Skript steht, "
                    "liess sich NICHT feststellen (Skriptliste nicht lesbar) -- "
                    "abgelehnt wurde deshalb nach der strengeren Lesart."
                ]
                if binding_target == "unknown"
                else []
            )
            + [
                # Seit tv_pine_open_script_in_editor existiert der Weg, der vorher noch als
                # fehlend gemeldet werden musste. tv_pine_get_script_source ist
                # ausdruecklich kein Ersatz -- es liest nur aus und schreibt
                # nichts in den Editor.
                "Hinweis: tv_pine_open_script_in_editor stellt die Bindung auf das gewuenschte Ziel um "
                "(ueber TradingViews Oeffnen-Dialog) -- danach aktualisiert derselbe "
                "pine_save-Aufruf dieses Skript. tv_pine_get_script_source taugt dafuer NICHT, es "
                "liest den Quelltext nur aus."
            ],
        )

    # Der Vorher-Stand des Zielskripts wird VOR dem Tastendruck
    # gelesen -- ohne ihn gibt es hinterher nichts zu vergleichen, und der
    # Speichererfolg waere wieder nur behauptet (s. Kommentar an
    # `REVISION_POLL_INTERVAL`). Der Listen-Roundtrip liegt bewusst NUR im
    # direkten Zweig; die Bindungspruefung weiter oben laeuft vor JEDEM Ctrl+S
    # und bleibt aus Laufzeitgruenden ohne Netzzugriff.
    script_id = binding.get("script_id")
    revision_before = None
    if target_matches_binding:
        revision_read, revision_before = await _read_revision(client, script_id)
        if not revision_read:
            return build_result(
                False,
                "revision_check_failed",
                data={
                    "name": name,
                    "detail": (
                        "keine script_id am gebundenen Skript"
                        if not script_id
                        else "Skriptliste (pine-facade) nicht lesbar"
                    ),
                },
                warnings=[
                    "Der Cloud-Stand des Zielskripts (Version/Aenderungszeitpunkt) war nicht "
                    "lesbar -- pine_save hat NICHTS geklickt und KEIN Ctrl+S gedrueckt. Ohne "
                    "Vorher-Stand liesse sich ein Speichererfolg hinterher nicht belegen, "
                    "sondern nur behaupten (im Zweifel scheitern statt raten)."
                ],
            )

    # Der Speicher-Merker wird VOR dem Tastendruck
    # gelesen. Steht der Editor-Inhalt bereits in der Cloud, aendert Ctrl+S die
    # Revision nicht mehr -- und der Revisions-Poll unten wertete genau das als
    # Misserfolg (`not_confirmed_saved_direct`, zweimal gemessen, dabei stand
    # `unsaved: false` schon in der ERSTEN Poll-Runde). Der Nutzer las "nicht
    # bestaetigt", obwohl sein Stand gesichert war, und versuchte es erneut.
    # Hier gilt: nichts zu speichern ist kein Fehlschlag, sondern das Ziel --
    # es wird gar nicht erst gedrueckt.
    #
    # Nur `unsaved is False` zaehlt, nicht `not unsaved`: liefert der Merker
    # `None` (Knopf nicht im DOM, Lesefehler), ist der Zustand UNBEKANNT, und
    # dann wird regulaer gespeichert und belegt statt eine Zusicherung zu raten.
    if target_matches_binding:
        pre_state = await client.evaluate(SAVE_STATE_EXPRESSION)
        if pre_state.get("ok") and pre_state.get("unsaved") is False:
            names = await read_names(client)
            return build_result(
                True,
                "already_saved",
                data={
                    "name": name,
                    **names,
                    "saved": True,
                    "version": (revision_before or {}).get("version"),
                },
                warnings=[
                    "Der Editor trug keine ungespeicherten Aenderungen -- der Stand liegt "
                    "bereits in der Cloud. Es wurde KEIN Ctrl+S gedrueckt und keine neue "
                    "Version erzeugt. Haeufigste Ursache: ein vorangegangenes "
                    "tv_pine_compile_and_add_to_chart hat den Editor-Inhalt schon "
                    "mitgespeichert."
                ],
            )

    rect = await pine_common.container_rect(client)
    if not rect.get("ok"):
        return build_result(False, "editor_not_focusable", data={"detail": rect.get("reason", "")})

    await keyboard.click_at(client, rect["x"], rect["y"])
    await sleeper(0.3)
    await keyboard.press_save_shortcut(client)  # GEÄNDERT: Cmd+S auf macOS

    if target_matches_binding:
        # Erwarteter Direkt-Speichern-Pfad: kein Namensdialog noetig, das Ziel
        # ist bereits als dasselbe gebundene Skript bestaetigt. Gepollt wird
        # auf die CLOUD-REVISION (s. Kommentar an `REVISION_POLL_INTERVAL`).
        #
        # Der Save-State kommt je Runde weiterhin mit, aber nur noch fuer zwei
        # Dinge: den entgegen der Erwartung doch erscheinenden Namensdialog
        # sicher abzuschliessen statt ihn offen stehen zu lassen, und `unsaved`
        # als Diagnosewert in die Zeitreihe zu schreiben. Als Erfolgsnachweis
        # taugt er nicht mehr -- deshalb kippt ein Lesefehler dort den Vorgang
        # auch nicht mehr (frueher: `save_state_check_failed`). Was zaehlt,
        # steht in der Bibliothek.
        start = time.monotonic()
        timeline: list[dict] = []
        state: dict = {}
        revision_after = revision_before
        confirmed = False
        for _attempt in range(REVISION_POLL_ATTEMPTS):
            await sleeper(REVISION_POLL_INTERVAL)
            state = await client.evaluate(SAVE_STATE_EXPRESSION)
            if state.get("ok") and state.get("dialog_open"):
                return await complete_naming_dialog(client, name, sleep=sleep, status="saved_updated")
            revision_read, current = await _read_revision(client, script_id)
            timeline.append(
                {
                    "elapsed_seconds": round(time.monotonic() - start, 3),
                    "read_ok": revision_read,
                    "version": (current or {}).get("version"),
                    "modified": (current or {}).get("modified"),
                    # Der frueher allein entscheidende Merker steht als
                    # Diagnosewert daneben: laufen Knopf und Cloud kuenftig
                    # wieder auseinander, ist das am Ergebnis abzulesen statt
                    # eigens messen zu muessen.
                    "unsaved": state.get("unsaved"),
                }
            )
            if revision_read and current != revision_before:
                revision_after = current
                confirmed = True
                break

        if not confirmed:
            return build_result(
                False,
                "not_confirmed_saved_direct",
                data={
                    "name": name,
                    "title_button_text": state.get("title"),
                    "version": (revision_before or {}).get("version"),
                    "observe_timeline": timeline,
                },
                warnings=[
                    "Der Cloud-Stand des Skripts hat sich im Poll-Fenster NICHT geaendert "
                    "(Version und Aenderungszeitpunkt unveraendert) -- gemessen an der "
                    "Bibliothek, nicht am Speichern-Knopf. pine_save meldet den Vorgang "
                    "deshalb als nicht bestaetigt. Die rohe Zeitreihe steht in "
                    "observe_timeline."
                ],
            )

        names = await read_names(client)
        data = {
            "name": name,
            **names,
            "saved": True,
            "version": (revision_after or {}).get("version"),
        }
        warnings = []
        # Wie im Dialogpfad: die Zeitreihe nur mitgeben, wenn die Bestaetigung
        # NICHT in der ersten Runde stand -- dann ist sie ein Messwert.
        if len(timeline) > 1:
            data["observe_timeline"] = timeline
            data["confirmed_after_seconds"] = timeline[-1]["elapsed_seconds"]
            warnings.append(
                "Der Cloud-Stand aenderte sich erst nach "
                f"{timeline[-1]['elapsed_seconds']}s, nicht sofort -- die rohe Zeitreihe "
                "steht in observe_timeline."
            )
        return build_result(
            True,
            "saved_updated",
            data=data,
            warnings=warnings,
            side_effects=["pine_skript_in_cloud_gespeichert"],
        )

    # Ungebundener Zweig: Ctrl+S sollte den Namensdialog oeffnen. Gepollt
    # statt fest gewartet (s. POST_CTRL_S_POLL_ATTEMPTS-Kommentar).
    dialog_state = {"ok": True, "present": False}
    for _attempt in range(POST_CTRL_S_POLL_ATTEMPTS):
        await sleeper(POST_CTRL_S_POLL_INTERVAL)
        dialog_state = await client.evaluate(DIALOG_STATE_EXPRESSION)
        if not dialog_state.get("ok"):
            return build_result(False, "save_dialog_check_failed", data={"detail": dialog_state.get("error", "")})
        if dialog_state.get("present"):
            break

    if dialog_state.get("present"):
        result = await complete_naming_dialog(client, name, sleep=sleep, status="saved_new")
        # War die Session an einen ENTWURF gebunden, ist dieser
        # Weg eine bewusste Ausnahme vom Bindungs-Abbruch -- das gehoert ins
        # Ergebnis, nicht nur in den Quelltext. Der Nutzer soll sehen, dass
        # hier ein zuvor namenloser Entwurf zu einem Bibliothekseintrag
        # geworden ist.
        if binding_target == "draft" and result.get("ok"):
            result["warnings"] = list(result.get("warnings", [])) + [
                "Die Editor-Session war an einen nie gespeicherten Entwurf gebunden "
                f"(script_id {binding.get('script_id')!r}, nicht in der Bibliothek). "
                "Da kein Cloud-Skript ueberschrieben werden konnte, wurde regulaer neu "
                "angelegt statt mit bound_to_different_script abzubrechen."
            ]
        return result

    # Bleibt der Dialog aus, greift weiterhin die alte Grenze -- jetzt als
    # Sicherheitsnetz fuer den Fall, dass die Bindungspruefung oben
    # falsch lag, nicht mehr als Hauptpfad (s. Moduldocstring).
    return build_result(
        False,
        "saved_without_naming_dialog",
        data={"name": name},
        warnings=[
            "Ctrl+S hat ohne Namensdialog direkt gespeichert, obwohl die Session vorher "
            "als ungebunden galt -- pine_save wurde NICHT bestaetigt und meldet ok:false, "
            "um ein moegliches Ueberschreiben eines bestehenden Skripts nicht "
            "stillschweigend zu behaupten.",
            # In einer lange laufenden Tab-Sitzung blieb der Namensdialog
            # einmal aus, OHNE dass gespeichert wurde -- ein Page.reload
            # des Chart-Tabs behob es. Der Ausloeser blieb trotz
            # gezielter Reproduktion unbekannt, deshalb steht der Hinweis
            # hier statt einer Automatik.
            "Kommt das in einer lange laufenden Browser-Tab-Sitzung vor, kann auch der "
            "Tastendruck selbst wirkungslos geblieben sein (gemessen: nichts "
            "gespeichert). Vor der Fehlersuche den Chart-Tab neu laden.",
        ],
    )
