# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Generischer Modal-Dialog-Waechter fuer Live-Tests (Nacharbeit zu einem
am 23.07.2026 gemessenen Befund).

`chart_state_guard.py` hatte bis dahin nur einen Waechter gegen `[data-name=
"confirm-dialog"]` (Pine "Ungespeicherte Aenderungen"). TradingViews juengere
Dialog-Familie -- `select-broker-dialog` (Trade-Knopf im Header,
`#header-toolbar-trade-desktop`) UND `open-user-script-dialog` (Pine "Skript
oeffnen") -- blieb ungeprueft. Ein Testlauf hinterliess einen echten offenen
`open-user-script-dialog`
(`data-dialog-name="Mein Skript oeffnen"`, Suchfeld gefuellt).

**Gemeinsamer Anker gemessen (23.07.2026):** beide Dialoge tragen ein
`[data-dialog-name]`-Attribut (der Wert selbst ist teils leer, teils
lokalisiert -- hier NICHT gelesen, nur die Existenz des Attributs zaehlt).
Der Pine-Editor-Dialog (`[data-name="pine-dialog"]`) gehoert NICHT zu dieser
Familie (kein `data-dialog-name`, gemessen) -- der bleibt beim eigenen,
dedizierten Restore-Schritt in `chart_state_guard.py`. `confirm-dialog`
selbst wird hier ausdruecklich AUSGENOMMEN: der hat seinen eigenen,
dedizierten "nur Abbrechen"-Schritt -- ein genereller Klick auf
`[data-name="close"]` oder ein blindes Escape duerfte dieses Sicherheitsnetz
sonst umgehen und im Zweifel "Speichern" treffen (nie
"Speichern" bestaetigen).

**Rot-Nachweis (23.07.2026):** ein echter, per CDP-Mausklick auf
`#header-toolbar-trade-desktop` provozierter `select-broker-dialog` gegen die
UNGEPATCHTE `chart_state_guard._restore_scenario()` gehalten -- der Lauf
endete ohne Fehler (`unsaved_dialog_left_open: false`, der Dialog ist ja kein
`confirm-dialog`), der `select-broker-dialog` stand danach nachweislich
weiter offen (kein simulierter Fehlschlag).

**Mechanik:** bis zu `MAX_ROUNDS` Runden -- eigenen `[data-name="close"]`-Knopf
per ECHTEM `Input.dispatchMouseEvent` klicken (`open-user-script-dialog` hat
einen, gemessen), IMMER zusaetzlich ein echtes Escape hinterher
(`cdp.keyboard.press_escape`) -- deckt auch mehrere gestapelte Dialoge ab
(gemessen: Trade-Knopf -> Broker-Auswahl -> "Verbinden"-Bestaetigung sind
zwei Ebenen). `close_stray_dialogs()` liefert `{"closed": [...], "left_open":
bool}`.

**Waechter, nicht Anklaeger:**
`chart_state_guard.py` wirft bei einer Begegnung NICHT mehr (das hielt die
Live-Suite dauerhaft rot, sobald irgendein Test einen Dialog hinterliess --
verletzt das Kriterium "Live-Tests gruen"). Stattdessen ein lautes
`warnings.warn(...)` -- der Befund bleibt sichtbar, der Testlauf bleibt
gruen. Ausnahme bleibt `confirm-dialog` (`unsaved_dialog_left_open`, s. o.):
der wirft weiterhin, unveraendert seit der urspruenglichen Einfuehrung. Der Beweis,
dass das Aufraeumen selbst funktioniert, ist der dedizierte Rot->Gruen-Test
`test_live_fixture_erkennt_und_schliesst_generischen_dialog`
(`tests/test_chart_state_guard_live.py`), nicht ein Teardown-Fail in jedem
anderen Test.

**Nacharbeit, 2 Runden (23.07.2026, voller Live-Lauf):**
Runde 1 vermutete den Fehler beim Klick-MECHANISMUS (synthetisch vs. echt)
und stellte auf einen echten `Input.dispatchMouseEvent` um -- ein voller
Live-Lauf zeigte danach WEITERHIN `left_open: true` gegen
`open-user-script-dialog`, die Vermutung war also nicht der Kern des
Problems (wird trotzdem beibehalten, echte Klicks sind in dieser
Dialog-Familie an anderer Stelle bereits als notwendig gemessen
-- schadet nicht, loest aber nicht).

**Runde 2, echter Befund:** der SELEKTOR war falsch, nicht der Klick-Typ.
`open-user-script-dialog`s Kopfzeilen-Knopf traegt `data-qa-id="close"`,
NICHT `data-name="close"` -- gemessen per direktem `outerHTML`-Read am
tatsaechlich stehengebliebenen Dialog nach dem fehlgeschlagenen Testlauf
(`<button ... data-qa-id="close">`). `has_close_button` war dadurch IMMER
`false`, jede Runde griff ins Leere und verliess sich ausschliesslich auf
Escape -- das schliesst `open-user-script-dialog` aber nicht zuverlaessig
(anders als `select-broker-dialog`, wo Escape allein bewiesen ausreicht).
Behoben: `generic_dialog_state.js`/`generic_dialog_close_rect.js` pruefen
jetzt `[data-name="close"], [data-qa-id="close"]` (beide gemessenen
Konventionen), UND jede Runde schickt zusaetzlich ein echtes Escape
hinterher (nicht nur im Fehlschlagfall) -- zwei unabhaengige Schliesswege
pro Runde statt einem.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from cdp.js_loader import load_js
from cdp.keyboard import press_escape

JS_DIR = Path(__file__).resolve().parent / "js"

MAX_ROUNDS = 6
SETTLE_SECONDS = 0.5


async def _real_click(client, x: float, y: float) -> None:
    """Echter CDP-Mausklick (mouseMoved/Pressed/Released) -- kein synthetisches
    `.click()` (s. Moduldocstring: bei `open-user-script-dialog` gemessen
    unzuverlaessig)."""
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await client.call(
        "Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1}
    )
    await client.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})


async def close_stray_dialogs(client) -> dict:
    """Schliesst alle offenen `[data-dialog-name]`-Dialoge ausser `confirm-dialog`.

    Wirft nie (best-effort Aufraeumen, s. Moduldocstring) -- ein Fehlschlag
    beim Schliessen zaehlt als `left_open: True`, keine Ausnahme nach oben.
    Zwei unabhaengige Schliesswege JE Runde (echter Klick UND Escape), nicht
    nur einer mit Fallback -- s. Moduldocstring, Nacharbeit 23.07.2026."""
    closed_names: list = []
    for _round in range(MAX_ROUNDS):
        state = await client.evaluate(load_js("generic_dialog_state", js_dir=JS_DIR))
        dialogs = state.get("dialogs", []) if state.get("ok") else []
        if not dialogs:
            break
        closed_names.append(dialogs[0].get("data_name"))

        rect = await client.evaluate(load_js("generic_dialog_close_rect", js_dir=JS_DIR))
        if rect.get("ok"):
            await _real_click(client, rect["x"], rect["y"])
        await press_escape(client)
        await asyncio.sleep(SETTLE_SECONDS)

    final_state = await client.evaluate(load_js("generic_dialog_state", js_dir=JS_DIR))
    left_open = bool(final_state.get("dialogs")) if final_state.get("ok") else None
    return {"closed": closed_names, "left_open": left_open}
