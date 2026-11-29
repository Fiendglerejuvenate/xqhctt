# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Gemeinsame Pine-Editor-Mechanik.

Der Pine-Editor ist die gefaehrlichste Oberflaeche des Projekts:
ein Fehlgriff kann Nutzer-Skripte in der TradingView-Cloud ueberschreiben.
Dieses Modul buendelt das Oeffnen/Schliessen/Lesen/Schreiben des
Monaco-Editors -- alle Pine-Tools bauen darauf auf, keine zweite
Editor-Logik (identisches Prinzip zu `indicator_dialog.py`).

Monaco wird ueber React-Fiber gefunden (`FIND_MONACO`-Technik, live neu
gemessen 23.07.2026 gegen die deutschsprachige Oberflaeche -- Details in
`cdp/js/pine_find_monaco.js`). Zwei gemessene Fallen dort dokumentiert:
eine 0x0-Karteileiche ohne React-Fiber und mehrere "tote" Editor-Instanzen
aus frueheren Oeffnen/Schliessen-Zyklen.

Oeffnen und Schliessen sind asymmetrisch (gemessen 23.07.2026): der
Oeffnen-Button (`[data-name="pine-dialog-button"]`) toggelt NICHT -- ein
zweiter Klick bei bereits offenem Editor schliesst ihn nicht. Schliessen
braucht den strukturellen letzten Button im Dialog-Kopf (kein `data-name`
vorhanden, `cdp/js/pine_editor_close.js`); Escape wirkt hier NICHT (anders
als beim Indikator-Dialog).

**Gemessener Befund (23.07.2026, per Screenshot entdeckt,
hier nachvollzogen):** Ist die Editor-Session an ein bereits gespeichertes
Cloud-Skript gebunden (s. `pine_save.py`-Moduldocstring) UND der Inhalt seit
dem letzten Speichern geaendert, zeigt "Dem Chart hinzufuegen"
NICHT die Studie, sondern zuerst `[data-name="confirm-dialog"]"`
("Dieses Script speichern, bevor Sie es hinzufuegen?") -- der hervorgehobene
VORGABE-Knopf ist "Speichern" (`data-qa-id="yes-btn"`) und wuerde das
gebundene Cloud-Skript ueberschreiben. Das ist der tatsaechliche Grund fuer
den zuvor faelschlich als "serverseitige Drosselung" gedeuteten Befund
("Klick meldet clicked:true, aber keine neue/aktualisierte Studie") -- keine
Drosselung, sondern ein blockierender Dialog, den `pine_compile_and_add_to_chart` bis dahin
nicht kannte. `pine_compile_and_add_to_chart` beantwortet diesen Dialog NIEMALS mit
"Speichern" (`click_unsaved_changes_dialog_cancel()` unten)."""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

FIND_MONACO = load_js("pine_find_monaco")

IS_OPEN_EXPRESSION = render_js("pine_editor_is_open", FIND_MONACO=FIND_MONACO)
OPEN_CLICK_EXPRESSION = load_js("pine_editor_open_click")
CLOSE_EXPRESSION = load_js("pine_editor_close")
GET_SOURCE_EXPRESSION = render_js("pine_editor_get_source", FIND_MONACO=FIND_MONACO)
GET_MARKERS_EXPRESSION = render_js("pine_editor_get_markers", FIND_MONACO=FIND_MONACO)
CLICK_COMPILE_EXPRESSION = load_js("pine_editor_click_compile")
# Fuer `classify_binding_target()` -- die Liste fuehrt nur GESPEICHERTE
# Skripte, was dort fehlt, ist ein Entwurf.
LIST_SCRIPTS_EXPRESSION = load_js("pine_scripts_list")
CONTAINER_RECT_EXPRESSION = load_js("pine_editor_container_rect")
UNSAVED_DIALOG_STATE_EXPRESSION = load_js("pine_editor_unsaved_dialog_state")
UNSAVED_DIALOG_CANCEL_EXPRESSION = load_js("pine_editor_unsaved_dialog_cancel")
BINDING_STATE_EXPRESSION = load_js("pine_editor_binding_state")

# Gemessen (23.07.2026): der Dialog braucht bis zu ~4s, bis Monaco nach dem
# Oeffnen-Klick tatsaechlich lebendig ist (React-Mount + Monaco-Bootstrap).
OPEN_POLL_INTERVAL = 0.2
OPEN_POLL_ATTEMPTS = 30

# Gemessener Hydration-Race, s. `get_binding_state_stable()`
# unten. Streuung ueber 10 unabhaengige frische Tab-Aufbauten (25.07.2026,
# Kontrollrunde 1): Min 0.058s, Max 0.228s bis zur ersten `bound:true`-Lesung
# nach `ensure_editor_open()`. 0.1s/20 Versuche = 2.0s-Deckel -- rund das
# 9-fache des gemessenen Maximums, fuer den EINEN Fall reserviert, der
# tatsaechlich zum Tastendruck fuehrt (s. Docstring: `bound:false` wird NICHT
# vorzeitig akzeptiert).
BINDING_STATE_STABLE_POLL_INTERVAL = 0.1
BINDING_STATE_STABLE_POLL_ATTEMPTS = 20

# Gemessene Abwesenheit des Compile-Knopfs, s.
# `click_compile_stable()` unten. Nach einem erfolgreichen Compile-Klick
# verschwindet `[data-qa-id="add-script-to-chart"]` VOLLSTAENDIG aus dem DOM
# und kommt erst danach zurueck; Streuung ueber 11 Klicks (26.07.2026,
# Testlayout, warmer Browser): Min 1.63s, Max 2.27s. 0.2s/40 Versuche =
# 8.0s-Deckel, rund das 3,5-fache des groessten Messwerts -- dieselbe
# Bemessung wie beim Wartefenster in `chart_content_wait.py` (groesster
# Messwert, knapp verdreifacht).
COMPILE_BUTTON_POLL_INTERVAL = 0.2
COMPILE_BUTTON_POLL_ATTEMPTS = 40

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def is_editor_open(client) -> bool:
    """Prueft, ob ein lebendiger Monaco-Editor im DOM haengt."""
    result = await client.evaluate(IS_OPEN_EXPRESSION)
    return bool(result.get("open")) if result.get("ok") else False


async def ensure_editor_open(client, *, sleep: _Sleep = None) -> bool:
    """Oeffnet den Editor, falls zu, und wartet auf einen lebendigen Monaco.

    No-op, wenn der Editor schon offen ist (kein zweiter Klick -- der Button
    toggelt nicht, s. Moduldocstring). Liefert `True`/`False`, wirft nie."""
    if await is_editor_open(client):
        return True
    sleeper = sleep or asyncio.sleep
    await client.evaluate(OPEN_CLICK_EXPRESSION)
    for attempt in range(OPEN_POLL_ATTEMPTS):
        await sleeper(OPEN_POLL_INTERVAL)
        if await is_editor_open(client):
            return True
    return False


async def close_editor(client) -> dict:
    """Schliesst den Editor-Dialog, best-effort (wirft nie)."""
    try:
        return await client.evaluate(CLOSE_EXPRESSION)
    except Exception as exc:  # noqa: BLE001 -- best-effort, s. Docstring
        return {"ok": False, "reason": "exception", "error": str(exc)}


async def get_source(client) -> dict:
    """Liest den aktuellen Editor-Inhalt. `{ok, source, length, line_count}`."""
    return await client.evaluate(GET_SOURCE_EXPRESSION)


async def set_source(client, source: str) -> dict:
    """Schreibt `source` in den Editor und liest ihn im selben Baustein
    zurueck. `{ok, source}` -- `source` ist die Rueecklesung, zeichengleich
    zu pruefen ist Aufgabe des Aufrufers (Kriterium: pine_set_editor_source)."""
    expression = render_js("pine_editor_set_source", FIND_MONACO=FIND_MONACO, SOURCE=safe_string(source))
    return await client.evaluate(expression)


async def get_markers(client) -> dict:
    """Liest die rohen Monaco-Marker (KEIN Severity-Filter -- der ist
    Aufgabe von `tools/pine_compile.py`)."""
    return await client.evaluate(GET_MARKERS_EXPRESSION)


async def click_compile(client) -> dict:
    """Klickt 'Dem Chart hinzufuegen'. `{ok, clicked, reason?}` -- `clicked:
    False` bei fehlendem/deaktiviertem/verstecktem Button, OHNE Fallback
    (Kernmine dieser Tool-Gruppe, s. `cdp/js/pine_editor_click_compile.js`)."""
    return await client.evaluate(CLICK_COMPILE_EXPRESSION)


async def click_compile_stable(client, *, sleep: _Sleep = None) -> dict:
    """Wie `click_compile()`, wartet aber auf einen
    voruebergehend nicht klickbaren Knopf, statt sofort aufzugeben.

    **Der gemessene Auslöser (26.07.2026, Testlayout, warmer Browser):** nach
    einem erfolgreichen Compile-Klick verschwindet
    `[data-qa-id="add-script-to-chart"]` **vollstaendig aus dem DOM** und
    kehrt erst nach 1.63-2.27 s zurueck (11 Klicks, danach zunaechst als
    `disabled`, bis der Quelltext sich wieder aendert). Ein `pine_compile_and_add_to_chart` in
    diesem Fenster bekam von `click_compile()` `button_not_found` und kehrte
    SOFORT zurueck -- ohne die 3.0s-Wartezeit, die sonst dem Lint-Durchlauf
    gilt. Ein direkt danach laufendes `pine_get_compile_errors` las deshalb eine noch
    leere Markerliste und meldete `has_errors:false` fuer ein Skript mit
    echtem severity-8-Fehler (Live reproduziert: `compile_button_unavailable`
    + `error_count:0` 1.4 s nach dem Quelltextwechsel).

    **Es wird ausschliesslich auf denselben `data-qa-id`-Knopf gewartet** --
    kein Ausweichen auf ein anderes Element, kein Tastatur-Ersatzweg. Die
    Kernmine dieser Tool-Gruppe (der Vorgaenger fiel auf den lokalisierten
    "Speichern"-Knopf durch) bleibt damit unberuehrt: Warten ist kein
    Fallback.

    **Auch `button_disabled` wird gepollt, nicht nur `button_not_found`**:
    beide Zustaende traten in denselben Messreihen voruebergehend auf (ein
    Klickversuch direkt nach `pine_set_editor_source` meldete einmal `disabled`,
    waehrend derselbe Zustand vier Runden spaeter 0.01 s nach der Rueckkehr
    von `pine_set_editor_source` bereits klickbar war). Der Preis ist asymmetrisch
    und deshalb so gewaehlt: ein dauerhaft deaktivierter Knopf (Quelltext
    unveraendert seit dem letzten Compile -- es gibt nichts hinzuzufuegen)
    kostet das volle Fenster und meldet danach unveraendert ehrlich
    `clicked:false`; ein vorzeitiges Aufgeben dagegen erzeugt eine FALSCHE
    Aussage ueber das Skript.

    **Nachgemessen (26.07.2026): Warten hilft in EINEM Fall
    grundsaetzlich nicht -- und ein groesseres Fenster wuerde daran nichts
    aendern.** Faellt ein `pine_set_editor_source` in genau das Abkopplungsfenster
    oben, verbucht TradingView die Aenderung nicht: der Knopf kehrt nach
    1.54-1.72 s als `disabled` zurueck und bleibt es DAUERHAFT (60 s
    durchgehend gepollt, 120 Messpunkte, kein einziger klickbarer). Er loest
    sich ausschliesslich durch eine erneute Quelltextaenderung -- ein
    zeichengleiches `set_source` genuegt und macht ihn beim naechsten
    Messpunkt (< 0.5 s) klickbar, der Editor traegt danach unveraendert den
    gewuenschten Quelltext. Kontrollstufe ohne den Ausloeser (dasselbe
    `set_source` erst 3.5 s nach dem Klick, also nach der Rueckkehr des
    Knopfs): sofort klickbar. Deshalb bleibt das Fenster bei 8.0 s -- der
    Fall, gegen den es nicht hilft, ist kein Zeitproblem. Wie `pine_compile_and_add_to_chart`
    damit umgeht (Hinweis statt selbsttaetiger Erholung), steht dort am
    `button_disabled`-Zweig.

    `ok:false` (Ausnahme im JS) bricht sofort ab -- andere Fehlerklasse, und
    `attempted` koennte bereits einen Klick bedeuten; ein zweiter Versuch
    wuerde dann doppelt kompilieren."""
    sleeper = sleep or asyncio.sleep
    current = await click_compile(client)
    if not current.get("ok") or current.get("clicked"):
        return current
    for _ in range(COMPILE_BUTTON_POLL_ATTEMPTS):
        await sleeper(COMPILE_BUTTON_POLL_INTERVAL)
        current = await click_compile(client)
        if not current.get("ok") or current.get("clicked"):
            return current
    return current


async def container_rect(client) -> dict:
    """Bildschirm-Mittelpunkt des lebendigen Editor-Containers -- fuer den
    Fokus-Klick vor Ctrl+S in `pine_save.py`."""
    return await client.evaluate(CONTAINER_RECT_EXPRESSION)


async def is_unsaved_changes_dialog_open(client) -> dict:
    """Prueft, ob EINER von TradingViews "Ungespeicherte Aenderungen"-Dialogen
    offen ist (s. Moduldocstring, gemessener Befund).
    `{ok, present, dialog_type}`.

    Es sind zwei: `confirm-dialog` (vor dem Hinzufuegen zum
    Chart) und `warning-dialog` (beim Auswaehlen eines Skripts im
    Oeffnen-Dialog, live reproduziert 25.07.2026). Beide tragen einen
    Speichern-Knopf, der ein gebundenes Cloud-Skript ueberschreiben wuerde --
    unter unterschiedlichen `data-qa-id`-Werten, s.
    `cdp/js/pine_editor_unsaved_dialog_state.js`."""
    return await client.evaluate(UNSAVED_DIALOG_STATE_EXPRESSION)


async def cancel_unsaved_changes_dialog(client) -> dict:
    """Schliesst den offenen Dialog AUSSCHLIESSLICH ueber dessen
    'Abbrechen'-Knopf -- `no-btn` im `confirm-dialog`, `cancel-btn` im
    `warning-dialog`. Klickt NIEMALS den jeweiligen
    Speichern-Knopf (`yes-btn` bzw. `ok-btn`) und auch nicht 'Nicht
    speichern' (`dontSave-btn`, verwirft Nutzeraenderungen). Wird der
    Abbrechen-Knopf nicht gefunden, wird NICHTS geklickt.
    `{ok, closed, dialog_type}`."""
    return await client.evaluate(UNSAVED_DIALOG_CANCEL_EXPRESSION)


async def get_binding_state(client) -> dict:
    """Liest, OHNE irgendetwas zu klicken oder zu tippen, ob die Editor-
    Session an ein bereits gespeichertes Cloud-Skript gebunden ist (s.
    `cdp/js/pine_editor_binding_state.js` fuer den gemessenen
    Befund). MUSS vor jedem `Ctrl+S` in `pine_save.py` ausgewertet werden --
    der Bindungszustand ist danach nicht mehr rechtzeitig feststellbar.
    `{ok, bound, script_id, script_name, script_title}`.

    `bound` haengt am `scriptIdPart` des Redux-Zustands
    (zusaetzlich zum frueheren `created`), weil TradingViews Menuepunkt
    "Kopie erstellen" eine gebundene Session mit LEEREM `created`
    hinterlaesst -- live reproduziert, s. dortiger Kopfkommentar."""
    return await client.evaluate(BINDING_STATE_EXPRESSION)


async def get_binding_state_stable(client, *, sleep: _Sleep = None) -> dict:
    """Wie `get_binding_state()`, aber ASYMMETRISCH gegen den gemessenen
    Hydration-Race abgesichert (Kontrollrunde 1 -- ein reiner
    Wertvergleich zweier aufeinanderfolgender Lesungen wurde verworfen, s.
    unten).

    **Der Race, live gemessen (25.07.2026, Testlayout):** auf einem GERADE
    ERST per `tab_open_new_and_activate`/Navigation neu geladenen Tab lieferte
    `get_binding_state()` DIREKT NACH
    einem erfolgreichen `ensure_editor_open()` kurzzeitig `bound:false`,
    obwohl die Session tatsaechlich (Beleg: dieselbe Lesung kurz darauf)
    bereits an ein Cloud-Skript gebunden war -- ein Hydration-Race der
    PineFacade/Redux-Anbindung, NICHT des Monaco-Editors selbst (den deckt
    `ensure_editor_open()` bereits ab). Bliebe das unbemerkt, koennte
    `pine_save.py`s Sicherheitspruefung eine tatsaechlich
    gebundene Session faelschlich als ungebunden lesen: `Ctrl+S` speichert
    dann live trotzdem SOFORT in das (wirklich) gebundene Skript, ohne dass
    der erwartete Namensdialog erscheint -- exakt der Datenverlustpfad
    ('ok:false', obwohl bereits gespeichert wurde), den dieser Schutz ueber
    die Bindungspruefung schliessen sollte, hier nur ueber einen anderen Weg
    (verspaetete Hydration statt fehlende Pruefung).

    **Streuung statt Einzelmesswert (Kontrollrunde 1):** 10 unabhaengige
    frische Tab-Aufbauten, je die Zeit von `ensure_editor_open()` bis zur
    ersten `bound:true`-Lesung: Min 0.058s, Max 0.228s, alle 10 innerhalb
    dieses Fensters (kein einziger Ausreisser ueber 0.23s). `BINDING_STATE_
    STABLE_POLL_INTERVAL`/`_ATTEMPTS` (0.1s/20 = 2.0s-Deckel) tragen dem mit
    rund dem 9-fachen des gemessenen Maximums Rechnung.

    **Ein reiner Wertvergleich ("zwei gleiche Lesungen = stabil") waere hier
    KEIN Beweis:** zwei uebereinstimmende `bound:false`-Lesungen kurz
    hintereinander beweisen nur, dass sich in diesem kurzen Intervall nichts
    geaendert hat -- nicht, dass die Hydration abgeschlossen ist. Ein
    langsamerer Tab (Last, kalter Cache) haette einen fruehen, zufaellig
    doppelt getroffenen `false`-Wert unbemerkt als 'stabil' durchgehen
    lassen -- exakt in die gefaehrliche Richtung. Deshalb ASYMMETRISCH:
    `bound:true` ist SELBSTBELEGEND (eine gemeldete Bindung existiert, egal
    wie kurz zuvor noch `false` galt) und wird SOFORT zurueckgegeben, ohne
    Bestaetigung. `bound:false` ist die UNSICHERE Richtung -- NUR sie fuehrt
    im Aufrufer zum Ctrl+S-Tastendruck (`pine_save.py`s ungebundener Zweig)
    -- und wird deshalb erst nach dem VOLLEN Poll-Fenster akzeptiert, nicht
    nach einer zufaelligen Wiederholung. Kosten: bei einer tatsaechlich
    gebundenen Session (Regelfall in einer warmen Sitzung) null bis wenige
    zusaetzliche Lesungen; bei einer tatsaechlich ungebundenen Session immer
    das volle 2.0s-Fenster -- vor einem Schreibvorgang mit
    Datenverlustrisiko der richtige Preis.

    **Kein besseres positives Signal gefunden (gezielt gesucht, Kontrollrunde
    1):** der volle Redux-`script`-Zustand (`lastVersionMaj`, `version`,
    `created`, `pineVersion`, `scriptName`, `scriptTitle`, `scriptSource`,
    plus `scriptIdPart`/`cid`, die erst nach der Bindung existieren) aendert
    sich beim Uebergang GEMEINSAM, in einem einzigen atomaren Redux-Dispatch
    -- keine separate 'lade gerade'/'fertig hydriert'-Markierung, weder im
    `script`-Teilzustand noch unter den Top-Level-Slices (`console`, `ui`,
    `editor`, `script`, `openScript`, `saveScript`, `scriptDiff`,
    `conversion`, `settings`, `publishing`, `versioning`). Es gibt also kein
    Ereignis, auf das sich warten liesse, ausser auf den Wert selbst -- das
    Zeitfenster ist damit keine Verlegenheitsloesung, sondern das, was die
    Datenlage hergibt.

    **`ok:false` bleibt ein SOFORTIGER Abbruch, nicht Teil des Zeitfensters**
    -- gezielt gemessen statt nur behauptet: in denselben 10 Tab-Aufbauten
    (30 Lesungen NACH erfolgreichem `ensure_editor_open()`) trat `ok:false`
    kein einziges Mal auf, die Facade war immer sofort auffindbar, nur der
    `bound`-WERT hinkte nach. Das ist kein Beweis der Unmoeglichkeit (30
    Stichproben, eine Maschine) -- aber es stuetzt die Einordnung als andere
    Fehlerklasse. Praktisch folgenlos so oder so: `pine_save.py` behandelt
    `ok:false` bereits als Abbruchgrund OHNE Tastendruck (`binding_state_
    check_failed`) -- ein unentdeckter Hydration-Zusammenhang wuerde
    hoechstens einen unnoetigen Fehlschlag verursachen, NIE einen
    Datenverlust. Deshalb bleibt der sofortige Durchgriff hier bewusst
    bestehen, auch ohne den letzten Beweis."""
    sleeper = sleep or asyncio.sleep
    current = await get_binding_state(client)
    if not current.get("ok") or current.get("bound") is True:
        return current
    for _ in range(BINDING_STATE_STABLE_POLL_ATTEMPTS):
        await sleeper(BINDING_STATE_STABLE_POLL_INTERVAL)
        current = await get_binding_state(client)
        if not current.get("ok") or current.get("bound") is True:
            return current
    return current


async def classify_binding_target(client, script_id: Optional[str]) -> str:
    """Sagt, WORAN eine gebundene Editor-Session haengt: an einem in der
    Bibliothek gespeicherten Skript oder an einem nie gespeicherten Entwurf.

    `"saved"` | `"draft"` | `"unknown"`.

    Warum es diese Unterscheidung braucht: TradingView vergibt die
    `script_id` bereits fuer einen Entwurf, der noch nie gespeichert wurde --
    `get_binding_state()` meldet dafuer `bound: true`, genau wie fuer ein
    echtes Cloud-Skript. Die Schutzgitter der Pine-Tools lesen bisher nur
    `bound` und behandeln damit zwei grundverschiedene Lagen gleich:
    Bindung an ein GESPEICHERTES Skript (Ueberschreibgefahr, Abbruch richtig)
    und Bindung an einen ENTWURF (nichts vorhanden, was beschaedigt werden
    koennte). Zusammen ergaben die Sperren eine Sackgasse, aus der kein
    Werkzeugweg herausfuehrte.

    `pine_list_scripts` fuehrt ausschliesslich GESPEICHERTE Skripte. Fehlt
    die gebundene ID dort, kann es sie in der Cloud nicht geben.

    **`"unknown"` ist nicht `"draft"`.** Laesst sich die Liste nicht lesen
    oder ist keine `script_id` da, ist NICHTS gemessen -- dann gilt weiter
    die strengere Lesart, und der Aufrufer behandelt die Bindung wie ein
    gespeichertes Skript. Andernfalls wuerde ein fehlgeschlagener
    Lesezugriff ein Schutzgitter oeffnen, statt es zu schliessen.

    Kostet einen Netzwerk-Roundtrip. Deshalb NICHT vor jedem `Ctrl+S`
    aufrufen, sondern nur dort, wo die Bindung sonst zum Abbruch fuehren
    wuerde -- im Normalfall laeuft die Abfrage damit gar nicht.
    """
    if not script_id:
        return "unknown"
    try:
        listing = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
    except Exception:  # noqa: BLE001 -- nicht gemessen ist nicht "Entwurf", s. Docstring
        return "unknown"
    if not listing.get("ok"):
        return "unknown"
    for entry in listing.get("scripts", []):
        if entry.get("id") == script_id:
            return "saved"
    return "draft"
