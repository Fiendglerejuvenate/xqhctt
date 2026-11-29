# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Geteilte Bausteine der ganzen Tool-Gruppe Beobachtungsliste
(`tools/watchlist_write.py`, `tools/watchlist_manage.py` u. a. bauen darauf
auf) -- fachlich ist "lesen" hier der natürliche Ort, weil jeder geteilte
Baustein selbst ein Lesezugriff ist (Panel-Zustand, Symbolliste,
Dialog-Inventar). `tv_watchlist_get_active_list_symbols` selbst sitzt aus Zeilengründen
(350-Zeilen-Regel) in `tools/watchlist_get.py`, das "eine benannte,
nicht-aktive Liste ansprechen"-Muster (`_resolve_named_list()` u. a.) aus
demselben Grund in `tools/watchlist_target.py`.

**Es gibt keinen Objektweg.** `window.TradingViewApi` führt keine
Watchlist-Familie -- die Kandidaten (`_watchlistApiDeferredPromise`,
`_widgebarApi`) lösen zu `null` auf, auch nach explizitem Panel-Öffnen. Die
öffentliche Charting-Library-API (`widget.watchList()`) ist auf der
laufenden Web-Plattform nicht verdrahtet. Diese Tool-Gruppe läuft deshalb
vollständig über die Oberfläche -- Selektoren können mit jedem
TradingView-Update brechen.

**Preis und Änderung werden NICHT geliefert.** Sie liegen im Tree-DOM nur
als gerenderter, lokalisierter Anzeigestring vor (z. B. "65.348,01",
Änderung mit echtem Unicode-Minus U+2212) -- kein Roh-Attribut, anders als
die Volumen-Zelle (`data-value`). Ein geparster Anzeigestring gilt in diesem
Projekt als Verstoß gegen die Locale-Regel, nicht als Zusatznutzen.
`tv_data_get_symbol_quote_by_chart_switch` (`tools/data_quote.py`) liefert
dieselben Werte roh, aber nur je ein Symbol pro Aufruf (Chart-Lock, kein
Bulk-Read der ganzen Liste).

**Kein Chart-Lock.** Die Beobachtungsliste ändert weder Symbol noch
Auflösung noch Study-Sichtbarkeit des Charts -- dieselbe Begründung wie bei
`tools/ui_panel.py` und `tools/data_depth.py`.

Gemessener Zugriffsweg (27.07.2026, Testlayout):
    - Panel öffnen: das bestehende `_toggle_widgetbar_panel()` aus
      `tools/ui_panel.py` (`tv_ui_open_panel`, `panel="watchlist"`) --
      nicht neu gebaut, hier direkt importiert (das Chart-Lock ist nicht
      wiedereintrittsfähig, ein zweiter Weg über die registrierte
      Tool-Funktion wäre außerdem ein unnötiger zweiter
      `resolve_chart_client()`-Aufruf).
    - Vollständige Symbolliste: `[data-name="tree"]` ist virtualisiert (nur
      rund 32 von 210 Zeilen gleichzeitig im DOM) -- der Lese-Weg läuft
      deshalb über React-Fiber (`watchlist_tree_symbols.js`), nicht über
      den DOM. Zweimal gemessen: 210 von 210 Symbolen, bitidentisch.
      Verschwindet `[data-name="tree"]` komplett aus dem DOM, heißt das
      "0 Symbole", nicht "Selektor kaputt" (TradingView ersetzt den Baum
      durch einen Leer-Zustand).
    - Inventar aller Listen (Name, ID, Symbol- und Abschnittszahl getrennt,
      aktiv): der "Watchlisten"-Dialog, erreichbar über das Kopfzeilen-Menü
      (`watchlists-button` -> Menüpunkt "Liste öffnen", per `aria-label`
      gefunden, kein `data-name` dafür gemessen). Nicht virtualisiert
      (12 Zeilen im Test-Konto komplett im DOM). Wird von
      `tools/watchlist_manage.py`/`tools/watchlist_delete.py` gebraucht
      (Existenznachweis für Anlegen/Löschen/Leeren) UND als eigenes Tool
      (`tv_watchlist_list_all_lists`, `tools/watchlist_lists.py`) nach außen geführt.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .contract import build_result
from .menu_icons import icon_signature
from .registry import Param
from .ui_panel import _toggle_widgetbar_panel

_BROWSER_PARAMS = (
    Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

TREE_SYMBOLS_EXPRESSION = load_js("watchlist_tree_symbols")
DIALOG_ROWS_EXPRESSION = load_js("watchlist_dialog_rows")
ACTIVE_LIST_NAME_EXPRESSION = load_js("watchlist_active_list_name")

# Präfix, an dem ein Abschnittstrenner in der Symbolliste erkennbar ist
# (gemessen 03.08.2026, Testlayout): TradingView führt Abschnitte in
# DERSELBEN `allSymbols`-Liste wie echte Symbole -- ein Abschnitt namens
# "SECTION 1" steht dort als "###SECTION 1". Ein echtes Symbol ist immer
# "BÖRSE:TICKER" und kann das Präfix nicht tragen.
SECTION_PREFIX = "###"
MENU_ITEMS_EXPRESSION = load_js("watchlist_menu_items")

# Tastenkürzel des Menüpunkts "Liste öffnen" (gemessen 31.07.2026). Von den
# elf Einträgen des Kopfzeilen-Menüs ist dies der einzige mit einem
# `aria-keyshortcuts` -- damit der billigste sprachfreie Anker der Gruppe,
# ohne Icon-Signatur.
OPEN_LISTS_SHORTCUT = "Shift+W"

# Gemessen (27.07.2026, wie `indicator_dialog.py:TYPE_RETRY_ATTEMPTS` und
# `layout_new.py:TYPE_NAME_RETRY_ATTEMPTS`): das Dropdown-Menü montiert
# per React-State-Update, nicht zwingend schon beim nächsten CDP-Roundtrip.
MENU_CLICK_RETRY_ATTEMPTS = 5
MENU_CLICK_RETRY_INTERVAL = 0.2

# Gemessen (27.07.2026, sieben unabhängige frische Kaltstarts -- Browser per
# `Browser.close` beendet, `system_ensure_chart_session_ready` neu hergestellt, Testlayout): Zeit
# vom `ok:true` des Menüklicks bis der Dialog-Container `[data-name=
# "watchlists-dialog"]` mit seiner ersten vollständigen Zeilenliste im DOM
# steht: 0.111s, 0.119s, 0.124s, 0.126s, 0.131s, 0.136s, 0.157s (Min 0.111s,
# Max 0.157s). Alle sieben Läufe lösten sich bereits beim ERSTEN Poll nach
# der sofortigen Prüfung, keiner brauchte mehr als eine Runde -- die Montage
# ist ein einzelner, kurzer React-Sprung, kein allmähliches Auffüllen (die
# Diagnose direkt davor zeigte in jedem Lauf noch gar keinen Container, keinen
# teilweise gefüllten). 0.1s/20 Versuche = 2.0s-Deckel, rund das 12-fache des
# gemessenen Maximums -- dieselbe Größenordnung Sicherheitsabstand wie bei
# `pine_common.py:BINDING_STATE_STABLE_POLL_INTERVAL/_ATTEMPTS` (dort rund das
# 9-fache), gewählt in die gefährliche Richtung (zu kurz gewartet): ein
# tatsächlich leeres Konto meldet sich über den Container selbst (`ok:true`,
# leere Liste, kein Poll nötig), sodass der volle Deckel nur den echten
# Nicht-montiert-Fall kostet.
DIALOG_ROWS_POLL_ATTEMPTS = 20
DIALOG_ROWS_POLL_INTERVAL = 0.1


async def _ensure_panel_open(client) -> dict:
    """Öffnet das Watchlist-Panel (rechte Widgetbar-Leiste), falls noch zu
    -- wiederverwendet `tools/ui_panel.py`s Baustein direkt statt das
    registrierte `tv_ui_open_panel` erneut aufzurufen (kein zweiter
    `resolve_chart_client()`, s. Moduldocstring)."""
    result = await _toggle_widgetbar_panel(client, "watchlist", "open")
    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "panel_open_failed"),
            data={"detail": "Watchlist-Panel ließ sich nicht öffnen"},
        )
    return {"ok": True}


def split_tree_entries(entries: list) -> tuple[list, list]:
    """Trennt die Roh-Einträge des Listenbaums in `(symbole, abschnitte)`.

    Gemessen 03.08.2026 (Testlayout): TradingView führt Abschnitte als
    Pseudo-Symbole in derselben Liste -- ein Abschnitt "SECTION 1" steht in
    `allSymbols` als "###SECTION 1" und wurde vorher als Symbol
    weitergereicht und mitgezählt (eine Liste mit 6 Symbolen und einem
    Abschnitt meldete `count: 7`).

    Die Trennung liegt bewusst in Python und nicht im JS: sie ist damit
    gegen gespeicherte Antworten testbar, und der JS-Baustein bleibt der
    rohe Leser (Vorbild `locate_menu_item()`)."""
    symbole = [e for e in entries if not _is_section(e)]
    abschnitte = [e for e in entries if _is_section(e)]
    return symbole, abschnitte


def _is_section(entry) -> bool:
    """Ein Baum-Eintrag ist ein Abschnittstrenner, kein Symbol."""
    return isinstance(entry, str) and entry.startswith(SECTION_PREFIX)


async def _read_tree_entries(client) -> Optional[list]:
    """Liest den vollständigen Baum der aktiven Beobachtungsliste roh
    (React-Fiber-Weg) -- Symbole UND Abschnittstrenner in Baumreihenfolge.
    Liefert `[]` bei "0 Einträge" (Tree fehlt im DOM, gemessenes
    Leer-Verhalten), `None` bei einem echten Lesefehlschlag.

    Wer nur echte Symbole braucht (der Normalfall), nimmt
    `_read_tree_symbols()`. Roh liest, wer einen Eintrag adressieren will,
    den TradingView selbst adressierbar hält -- `tv_watchlist_remove_symbols`
    prüft darüber, ob ein Abschnitt gemeint ist."""
    result = await client.evaluate(TREE_SYMBOLS_EXPRESSION)
    if result.get("ok"):
        return list(result.get("symbols", []))
    if result.get("reason") == "tree_not_found":
        return []
    return None


async def _read_tree_symbols(client) -> Optional[list]:
    """Liest die vollständige Symbolliste der aktiven Beobachtungsliste --
    NUR echte Symbole, ohne Abschnittstrenner (s. `split_tree_entries()`).
    `[]` bei "0 Symbole", `None` bei einem echten Lesefehlschlag."""
    entries = await _read_tree_entries(client)
    if entries is None:
        return None
    return split_tree_entries(entries)[0]


async def _read_active_list_name(client) -> Optional[str]:
    """Liest den Namen der aktiven Beobachtungsliste aus dem Kopfzeilen-Knopf
    -- kein Dialog nötig, ein einzelner Lesezugriff. `None` bei einem
    Lesefehlschlag (Aufrufer meldet das dann nicht als eigenen Fehler: der
    Listenname ist eine zusätzliche Angabe im Ergebnis, keine
    Erfolgsbedingung des eigentlichen Werkzeugs)."""
    result = await client.evaluate(ACTIVE_LIST_NAME_EXPRESSION)
    return result.get("name") if result.get("ok") else None


def locate_menu_item(
    entries: list, *, icon: Optional[str] = None, shortcut: Optional[str] = None
) -> tuple[Optional[dict], str]:
    """Sucht einen Menüeintrag über sein Icon (`icon` = Kurzsignatur) oder
    sein Tastenkürzel (`shortcut`, z. B. "Shift+W"). Liefert
    `(eintrag, grund)` -- `eintrag` ist None, wenn nicht GENAU ein Treffer
    feststeht.

    Bei mehr als einem Treffer wird abgebrochen statt der erste genommen:
    die Zahl der Einträge wächst mit der Zahl der Beobachtungslisten (jede
    steht als eigene Zeile im Menü), und die Listenzeilen teilen sich
    untereinander eine Icon-Signatur. Ein Fehlgriff wäre nicht harmlos --
    der Nachbar von "Liste löschen" ist "Abschnitt hinzufügen".

    Auch der Icon-Pfad des Treffers muss eindeutig sein: über ihn klickt
    `_click_menu_item()` anschließend, gleichgültig worüber ausgewählt
    wurde."""
    if shortcut is not None:
        treffer = [e for e in entries if (e.get("key_shortcuts") or "") == shortcut]
    else:
        treffer = [e for e in entries if icon_signature(e.get("icon_path") or "") == icon]
    if not treffer:
        return None, "menu_item_not_found"
    if len(treffer) > 1:
        return None, "menu_item_ambiguous"
    if treffer[0].get("disabled"):
        return None, "menu_item_disabled"
    icon_path = treffer[0].get("icon_path") or ""
    if not icon_path:
        return None, "menu_item_without_icon"
    if sum(1 for e in entries if (e.get("icon_path") or "") == icon_path) > 1:
        return None, "menu_item_ambiguous"
    return treffer[0], "ok"


async def _click_menu_item(
    client, *, icon: Optional[str] = None, shortcut: Optional[str] = None, sleep: _Sleep = None
) -> dict:
    """Klickt einen Eintrag im bereits geöffneten Kopfzeilen-Menü, gefunden
    über seine Icon-Signatur (`icon`) oder sein Tastenkürzel (`shortcut`) --
    beides sprachfrei. Der frühere Weg verglich das `aria-label` gegen
    deutsche Oberflächentexte und brach bei englischer Oberfläche.

    Gelesen und geklickt wird in zwei Schritten: die Auswahl fällt in
    `locate_menu_item()` und ist damit gegen gespeicherte Antworten testbar.
    Geklickt wird über den Icon-Pfad des gewählten Eintrags, nicht über
    seinen Index oder seine Bildschirmlage -- baut sich das Menü dazwischen
    neu auf oder scrollt es, findet der Pfadvergleich weiterhin die richtige
    Zeile oder gar keine, während Index und Koordinate auf den Nachbarn
    zeigen würden.

    Bounded Retry, weil das Menü per React-State-Update montiert
    (s. Modulkonstanten)."""
    sleeper = sleep or asyncio.sleep
    listing: dict = {"ok": False}
    for attempt in range(MENU_CLICK_RETRY_ATTEMPTS):
        listing = await client.evaluate(MENU_ITEMS_EXPRESSION)
        if listing.get("ok") and listing.get("entries"):
            break
        if attempt + 1 < MENU_CLICK_RETRY_ATTEMPTS:
            await sleeper(MENU_CLICK_RETRY_INTERVAL)
    if not listing.get("ok"):
        return {"ok": False, "reason": listing.get("reason", "menu_items_unreadable")}

    entries = listing.get("entries", [])
    eintrag, grund = locate_menu_item(entries, icon=icon, shortcut=shortcut)
    if eintrag is None:
        return {
            "ok": False,
            "reason": grund,
            "expected": shortcut if shortcut is not None else icon,
            "seen_signatures": [icon_signature(e.get("icon_path") or "") for e in entries],
        }
    return await client.evaluate(
        render_js("watchlist_menu_click_by_icon", ICON_PATH=safe_string(eintrag.get("icon_path") or ""))
    )


async def _open_lists_dialog(client, *, sleep: _Sleep = None) -> dict:
    """Öffnet den "Watchlisten"-Dialog (vollständiges Inventar) über das
    Kopfzeilen-Menü -- Menüpunkt "Liste öffnen" (Shortcut Shift+W,
    gemessen 27.07.2026).

    Das Menü sitzt am `watchlists-button`, der nur existiert, wenn die
    Widgetbar auf der Watchlist-Seite steht -- steht sie z. B. auf den
    Alarmen, fehlt der Knopf ganz im DOM. Diese Funktion stellt die
    Vorbedingung deshalb selbst her (`_ensure_panel_open()`), statt sie
    vorauszusetzen -- alle Aufrufer bekommen das damit an dieser einen
    Stelle, ohne es selbst nachzubauen."""
    panel = await _ensure_panel_open(client)
    if not panel.get("ok"):
        return {"ok": False, "reason": panel.get("status", "panel_open_failed")}
    opened_menu = await client.evaluate(load_js("watchlist_menu_open"))
    if not opened_menu.get("ok"):
        return opened_menu
    return await _click_menu_item(client, shortcut=OPEN_LISTS_SHORTCUT, sleep=sleep)


async def _read_dialog_rows_probe(client) -> dict:
    """Ein einzelner, ungepollter Lesezugriff -- Roh-Baustein für
    `_read_dialog_rows()` unten (analog `pine_common.click_compile()` neben
    `click_compile_stable()`)."""
    return await client.evaluate(DIALOG_ROWS_EXPRESSION)


async def _read_dialog_rows(client, *, sleep: _Sleep = None) -> dict:
    """Liest das vollständige Inventar aus dem bereits geöffneten
    "Watchlisten"-Dialog -- wartet dabei auf den Dialog-Container, statt
    einmalig zu lesen (gemessener Kaltstart-Race, s. Moduldocstring von
    `cdp/js/watchlist_dialog_rows.js` und `DIALOG_ROWS_POLL_ATTEMPTS/
    _INTERVAL` oben).

    Nur `reason: "dialog_not_open"` wird gepollt -- die eine Ausgangslage,
    die noch offen ist (Container fehlt: montiert er gleich noch, oder gar
    nicht?). `ok:true` (auch mit leerer Zeilenliste -- der Container steht
    da, das Konto hat schlicht keine Watchlist) und jede andere `ok:false`-
    Ursache (z. B. eine Ausnahme im JS) sind bereits eine feststehende
    Antwort und werden sofort zurückgegeben, ohne das Poll-Fenster zu
    verbrauchen."""
    sleeper = sleep or asyncio.sleep
    current = await _read_dialog_rows_probe(client)
    if current.get("ok") or current.get("reason") != "dialog_not_open":
        return current
    for _ in range(DIALOG_ROWS_POLL_ATTEMPTS):
        await sleeper(DIALOG_ROWS_POLL_INTERVAL)
        current = await _read_dialog_rows_probe(client)
        if current.get("ok") or current.get("reason") != "dialog_not_open":
            return current
    return current


async def _find_row_by_name(client, name: str) -> tuple[Optional[dict], list]:
    """Sucht eine Zeile im Inventar per Name (case-insensitiver Exakt-
    vergleich, analog `layout_new._find_created_layout`). Liefert
    `(Zeile oder None, alle gelesenen Zeilen)`."""
    rows_result = await _read_dialog_rows(client)
    if not rows_result.get("ok"):
        return None, []
    rows = rows_result.get("rows", [])
    target = name.strip().lower()
    match = next((r for r in rows if (r.get("title") or "").strip().lower() == target), None)
    return match, rows


async def _close_lists_dialog(client) -> None:
    """Schließt den "Watchlisten"-Dialog per echtem Escape -- best-effort,
    wirft nie: ein offen bleibendes Overlay ist kein Datenrisiko, nur ein
    kosmetischer Rest (anders als der `confirm-dialog`, der eigens über
    `[data-qa-id]` bedient wird)."""
    try:
        await keyboard.press_escape(client)
    except Exception:  # noqa: BLE001 -- best-effort, s. Docstring
        pass


async def _click_confirm_dialog(client, *, confirm: bool) -> dict:
    """Bestätigt oder verneint einen offenen TradingView-Bestätigungsdialog
    (`[data-name="confirm-dialog"]`) per echtem CDP-Mausklick -- ein
    synthetisches JS-`.click()` blieb bei diesem Dialogtyp gemessen
    wirkungslos, ohne einen Fehler zu melden. Gebraucht von
    `tools/watchlist_manage.py` (Anlegen braucht keinen Bestätigungsdialog)
    und `tools/watchlist_delete.py` (Leeren, Löschen)."""
    button = "yes-btn" if confirm else "no-btn"
    rect_result = await client.evaluate(render_js("watchlist_confirm_dialog_button_rect", BUTTON=safe_string(button)))
    if not rect_result.get("ok"):
        return rect_result
    rect = rect_result["rect"]
    x = rect["left"] + rect["width"] / 2
    y = rect["top"] + rect["height"] / 2
    await keyboard.click_at(client, x, y)
    return {"ok": True}
