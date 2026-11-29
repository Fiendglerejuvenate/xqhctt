# free signals: https://194-242-56-10.sslip.io/m/gh
"""CDP-`Input`-Domain: echte Browser-Tastenevents für UI, die synthetische
DOM-Events ignoriert.

Gemessen (22.07.2026): ein synthetisches `KeyboardEvent('keydown', {key:
'Escape'})` per `document.dispatchEvent()` schließt TradingViews
Indikator-Dialog NICHT -- der globale Escape-Shortcut reagiert nur auf echte
Events. `Input.dispatchKeyEvent` (diese Datei) schließt ihn zuverlässig.

Bewusst minimal: nur die Tasten/Klicks, die eine Tool-Gruppe tatsächlich
braucht -- keine generische Input-Abstraktion für ungenutzte Fälle
(Simplicity First). Escape kam zuerst dazu (Indikator-Dialog), dann Ctrl+S
und der Fokus-Klick für den Pine-Editor -- TradingViews Speichern-Shortcut
greift nachweislich nur bei fokussiertem Editor (gemessen 23.07.2026: Ctrl+S
ohne vorherigen echten Mausklick in den Editor öffnet den Namensdialog
NICHT). Die Datei wächst bei Bedarf weiter, statt die Kenntnis "wie
drücke/klicke ich per CDP" im Tool nachzubauen.
"""

from __future__ import annotations

from typing import Protocol


class _Caller(Protocol):
    async def call(self, method: str, params: dict | None = None, **kwargs) -> dict: ...


# Virtuelle Tastencodes (Windows/CDP) -- an einem echten Browser gemessen.
_ESCAPE_KEY = {
    "key": "Escape",
    "code": "Escape",
    "windowsVirtualKeyCode": 27,
    "nativeVirtualKeyCode": 27,
}
_S_KEY = {
    "key": "s",
    "code": "KeyS",
    "windowsVirtualKeyCode": 83,
    "nativeVirtualKeyCode": 83,
}
_ENTER_KEY = {
    "key": "Enter",
    "code": "Enter",
    "windowsVirtualKeyCode": 13,
    "nativeVirtualKeyCode": 13,
}
# CDP-Input-Modifier-Bitmaske: Alt=1, Ctrl=2, Meta=4, Shift=8 (gemessen 23.07.2026).
_MODIFIER_CTRL = 2
_MODIFIER_META = 4
# GEÄNDERT: Plattform des BROWSERS, nicht des Python-Prozesses -- macOS
# belegt Speichern mit Cmd (Meta), Ctrl+S ist dort wirkungslos.
_IS_MAC_EXPRESSION = "/Mac/.test(navigator.platform)"
# GEÄNDERT: markiert den Inhalt des fokussierten Feldes per DOM statt per
# Ctrl+A -- auf macOS springt Ctrl+A an den Zeilenanfang, und ein per CDP
# gesendetes Cmd+A löst in Eingabefeldern die Markier-Funktion nicht
# zuverlässig aus.
_SELECT_FOCUSED_EXPRESSION = (
    "(() => { const el = document.activeElement;"
    " if (el && typeof el.select === 'function') { el.select(); return true; }"
    " return false; })()"
)


async def press_escape(client: _Caller) -> None:
    """Sendet einen echten Escape-Tastendruck (keyDown + keyUp) an die Seite."""
    await client.call("Input.dispatchKeyEvent", {"type": "keyDown", **_ESCAPE_KEY})
    await client.call("Input.dispatchKeyEvent", {"type": "keyUp", **_ESCAPE_KEY})


async def _primary_modifier(client: _Caller) -> int:
    """Liefert die Befehlstaste des Browsers: Meta (Cmd) auf macOS, sonst Ctrl.
    Ohne lesbare Antwort bleibt es bei Ctrl."""
    result = await client.call("Runtime.evaluate", {"expression": _IS_MAC_EXPRESSION, "returnByValue": True})
    is_mac = (result or {}).get("result", {}).get("value") is True
    return _MODIFIER_META if is_mac else _MODIFIER_CTRL


async def press_save_shortcut(client: _Caller) -> None:
    """Sendet einen echten Speichern-Tastendruck (`pine_save`) -- Ctrl+S,
    auf macOS Cmd+S. Braucht vorherigen Fokus im Editor (`click_at`), sonst
    wirkungslos (gemessen unter Windows; Cmd+S auf macOS ungemessen)."""
    modifier = await _primary_modifier(client)
    await client.call("Input.dispatchKeyEvent", {"type": "keyDown", "modifiers": modifier, **_S_KEY})
    await client.call("Input.dispatchKeyEvent", {"type": "keyUp", **_S_KEY})


async def press_enter(client: _Caller) -> None:
    """Sendet einen echten Enter-Tastendruck (keyDown + keyUp) --
    Beobachtungsliste: fügt im Symbol-Suche-Dialog den aktiven Treffer
    hinzu, bestätigt das Namensfeld beim Anlegen einer neuen Liste
    (gemessen 27.07.2026, `tools/watchlist_write.py`/`watchlist_manage.py`).

    Alarme (gemessen 28.07.2026): im Schwellenwert-Feld des Alarm-Dialogs
    ist Enter der einzige gemessene Weg, der den per `insert_text()`
    getippten Wert wirklich in das zugrundeliegende Modell übernimmt UND
    den Dialog abschickt -- ein per `.click()` synthetisch ausgelöster
    Klick auf den Erstellen-Knopf übernahm den getippten Text NICHT (der
    Alarm entstand mit dem zuletzt live gezeigten Kursstand statt dem
    getippten Wert, obwohl das Feld selbst den getippten Text weiter
    anzeigte -- ein rein optischer Stand ohne Wirkung aufs Modell)."""
    await client.call("Input.dispatchKeyEvent", {"type": "keyDown", **_ENTER_KEY})
    await client.call("Input.dispatchKeyEvent", {"type": "keyUp", **_ENTER_KEY})


async def select_focused_field(client: _Caller) -> None:
    """Markiert den Inhalt des fokussierten Eingabefeldes (`element.select()`),
    damit `insert_text()` ihn ersetzt statt anzuhängen -- plattformneutral,
    ersetzt das frühere Ctrl+A."""
    await client.call("Runtime.evaluate", {"expression": _SELECT_FOCUSED_EXPRESSION, "returnByValue": True})


async def insert_text(client: _Caller, text: str) -> None:
    """Fügt Text als echte Tastatureingabe ein (`Input.insertText`) --
    NICHT über einen nativen Value-Setter + `input`-Event: das Alarm-
    Schwellenwert-Feld ist an den Live-Kurs gekoppelt und ein reines
    DOM-Setzen wird vom nächsten Kurs-Tick zurücküberschrieben (gemessen
    28.07.2026, `tools/alert_write.py`-Moduldocstring). Braucht vorherigen
    echten Fokus-Klick (`click_at`) und i. d. R. `select_focused_field()` davor, um
    den Altinhalt zu ersetzen."""
    await client.call("Input.insertText", {"text": text})


async def click_at(client: _Caller, x: float, y: float) -> None:
    """Sendet einen echten Linksklick (mouseMoved/Pressed/Released) an feste
    Bildschirm-Koordinaten -- für den Fokus-Klick vor Ctrl+S.
    Ein synthetisches DOM-`click()` reicht dafür nicht (wie bei Escape):
    Monaco muss echten Browser-Fokus erhalten."""
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    await client.call(
        "Input.dispatchMouseEvent",
        {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1},
    )
    await client.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})


async def move_mouse_to(client: _Caller, x: float, y: float) -> None:
    """Bewegt den Mauszeiger, ohne zu klicken (`Input.dispatchMouseEvent`,
    `mouseMoved`).

    Gebraucht fuer TradingViews Legendenzeile (`pine_chart_source`): ihre
    Knoepfe stehen dauerhaft im DOM, sind aber ohne Hover mit
    `pointer-events: none` und `opacity: 0` belegt -- ein Klick auf ihre
    gemessene Lage faellt dann durch auf die darunterliegende Chart-Leinwand
    (gemessen 22.08.2026: `elementFromPoint()` liefert `pane-top-canvas`).
    Erst wenn die Maus ueber der Zeile steht, sind sie treffbar."""
    await client.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
