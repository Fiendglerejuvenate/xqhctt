"""Die Lesevorgaenge des Kontostands -- alles, was `tv_system_get_object_
inventory` an Zustand einsammelt, samt der Messungen, die den jeweiligen Weg
begruenden. Die Bewertung dieser Werte liegt in `inventory_checks.py`, die
Tool-Definition in `inventory.py`.

**Kein zweiter Leseweg.** Fuer die Bestaende ruft dieses Modul ausschliesslich
die bereits registrierten Lese-Tools der jeweiligen Gruppe auf
(`pine_list_scripts`, `alert_list_definitions`, `draw_list_drawings`,
`watchlist_list_all_lists`, `chart_get_state`) und liest deren `data` aus --
keine eigene JS-Injektion, kein eigener CDP-Zugriff. Alle fuenf nehmen
denselben `config` entgegen; `resolve_chart_client()` (in jedem der fuenf
Tools) loest Browser/Chartseite/Client dadurch nur beim ersten Aufruf wirklich
neu auf -- `connection.get_client()` liefert fuer die Folgeaufrufe den bereits
verbundenen, gecachten Client zurueck (`cdp/connection.py`). Genau deshalb
laeuft der Kontostand in Sekunden, nicht in Minuten.

**"Watchlist-Zeilen" zaehlt die Beobachtungslisten, nicht die Symbole der
aktiven Liste** -- live gemessen (28.07.2026): die aktive Liste "Krypto USDT"
traegt 210 Symbole, waehrend der dokumentierte Vergleichsstand "12
Watchlist-Zeilen" nennt. Aufgeloest: die 12 sind die Zeilen des
"Watchlisten"-Dialogs (11 Listen des Nutzers + der Systemeintrag
`deleted_symbols_list_id`), gelesen ueber `tv_watchlist_list_all_lists`, nicht
die Symbolzahl der aktiven Liste (`tv_watchlist_get_active_list_symbols`).

**Die Widgetbar wird so hinterlassen, wie sie vorgefunden wurde.** Watchlist-
und Alarm-Leseweg stellen ihre Panel-Vorbedingung selbst her, schliessen ihr
Panel danach aber nicht wieder -- das ist ihre bestehende, unveraenderte
Vorbedingung, kein Nachbau. Live gemessen (28.07.2026): weil BEIDE Panels
nacheinander gelesen werden, endet die Widgetbar danach IMMER auf "Alarme",
unabhaengig davon, was vorher offen war -- ein generischer Konformitaetslauf,
der den Kontostand blind aufrief, schaltete dadurch mitten im Vollauf die
Watchlist-Seite weg und liess einen NACHFOLGENDEN Watchlist-Test mit einer
falschen aktiven Ansicht zurueck (roter Live-Vollauf, zweimal reproduziert;
ein Kontrolllauf ohne dieses Tool blieb gruen). Deshalb `read_widgetbar_page()`
vor den fuenf Lesevorgaengen und `restore_widgetbar_page()` danach -- ueber
dieselben Bausteine, die `tools/ui_panel.py` dafuer bereits mitbringt
(`_toggle_widgetbar_panel`/`_WIDGETBAR_STATE_EXPRESSION`, Vorbild
`alert_read.py`s Import), kein Nachbau. Eine dritte, hier nicht modellierte
Widgetbar-Seite (weder "watchlist" noch "alerts") kann nicht wiederhergestellt
werden -- das meldet eine Warnung, statt es zu verschweigen.

**Der Bindungszustand der Pine-Editor-Session gehoert dazu, seit er einen
ganzen Live-Lauf gekippt hat, ohne im Kontostand sichtbar zu sein.** Am
01.08.2026 liefen 14 von 27 Pine-Tests rot, waehrend der Kontostand vorher wie
nachher `clean: true` meldete (zweimal gemessen). Gebunden war ein
serverseitig persistierter ENTWURF (`USER;11111111...`), den
`tv_pine_list_scripts` per Konstruktion nicht fuehrt (`?filter=saved`) -- ueber
die Skriptliste war der Zustand also gar nicht zu bemerken, er braucht eine
eigene Auskunft.

**Gelesen wird ueber `pine_common.get_binding_state_stable()`, nicht ueber
`tv_pine_get_editor_name`** -- die eine Stelle, an der dieses Modul kein
registriertes Tool ruft. Der Grund ist nicht Bequemlichkeit, sondern der
Widerspruch: jenes Tool OEFFNET den Editor bei Bedarf, weil der Bindungszeiger
nur im geoeffneten Editor lesbar ist. Der Kontostand darf keine Oberflaeche
aufklappen, die der Nutzer geschlossen hat. `pine_common` ist dabei kein
zweiter Leseweg, sondern DERSELBE -- es ist der Baustein, auf dem auch jenes
Tool aufsetzt; hier wird nur seine Oeffnen-Nebenwirkung weggelassen. Die
`_stable`-Fassung deshalb, weil ihre asymmetrische Absicherung genau die
gefaehrliche Richtung deckt: ein verfrueht gelesenes `bound:false` waere hier
dieselbe falsche Entwarnung, die dieses Feld ueberhaupt erst noetig gemacht
hat. Bei tatsaechlich gebundener Session (Regelfall) kostet das nichts, bei
ungebundener bis zu 2 Sekunden.

**Bei geschlossenem Editor steht ein ausdrueckliches "nicht geprueft" im
Ergebnis, kein geratenes `false`** (`checked: false` mit `reason:
"editor_closed"`). Dieselbe Ueberlegung wie bei `clean: null`: ein Bool kennt
zwei Zustaende, "nicht gemessen" ist der dritte und braucht ein eigenes
Zeichen. Ein `bound: false` waere hier sogar besonders teuer -- es ist genau
die Aussage, auf die sich jemand verlassen wuerde, bevor er einen Live-Lauf
startet.

**Bei ungebundener Session traegt `script_name` einen Anzeigetext, keinen
Namen.** Live gemessen (02.08.2026): der Bindungszustand meldet dort
`"Unbenanntes Skript"` -- TradingViews lokalisierten Platzhalter. Ein
Aufrufer, der das Feld fuer einen Skriptnamen haelt und an `tv_pine_save`
weiterreicht, legt ein Skript namens "Unbenanntes Skript" an.
`script_name`/`script_title` bleiben deshalb bei `bound: false` leer, und der
Text steht unter `unbound_placeholder` -- dieselbe Trennung, die
`tv_pine_get_editor_name` bereits vornimmt.

**`script_title` ist ausserdem nicht in jedem gebundenen Zustand befuellt:**
nach TradingViews "Kopie erstellen" ist es leer, waehrend `script_name` den
Editor-Namen traegt (gemessen 02.08.2026). Wer die Bindung
identifizieren will, nimmt `script_id` oder `script_name`.
"""

from __future__ import annotations

from typing import Optional

from . import pine_common
from .alert_read import alert_list_definitions
from .chart_state import chart_get_state
from .draw_read import draw_list_drawings
from .pine_scripts import pine_list_scripts
from .ui_panel import _WIDGETBAR_STATE_EXPRESSION, _toggle_widgetbar_panel
from .watchlist_lists import watchlist_list_all_lists

# Seiten, die dieses Projekt fuer die rechte Widgetbar kennt (s.
# `tools/ui_panel.py`) -- die einzigen, die `_toggle_widgetbar_panel()`
# ansteuern kann.
_RESTORABLE_PAGES = ("watchlist", "alerts")


async def read_pine_scripts(overrides: dict, config) -> tuple[dict, bool]:
    result = await pine_list_scripts(overrides, config=config)
    if not result.get("ok"):
        return {"error": result.get("status")}, False
    scripts = result["data"].get("scripts", [])
    # Feld heisst `editor_name` (vorher `name`) -- das Inventar
    # zaehlt Bibliothekseintraege, also Editor-Namen.
    return {"count": len(scripts), "names": [s.get("editor_name") for s in scripts]}, True


async def read_watchlist(overrides: dict, config) -> tuple[dict, bool]:
    """Liest die Beobachtungslisten selbst (`tv_watchlist_list_all_lists`), nicht die
    Symbole der aktiven Liste -- s. Modulkopf ("Watchlist-Zeilen")."""
    result = await watchlist_list_all_lists(overrides, config=config)
    if not result.get("ok"):
        return {"error": result.get("status")}, False
    lists = result["data"].get("lists", [])
    active = next((entry.get("name") for entry in lists if entry.get("active")), None)
    return {
        "count": len(lists),
        "names": [entry.get("name") for entry in lists],
        "active_list": active,
    }, True


async def read_alerts(overrides: dict, config) -> tuple[dict, bool]:
    result = await alert_list_definitions(overrides, config=config)
    if not result.get("ok"):
        return {"error": result.get("status")}, False
    alerts = result["data"].get("alerts", [])
    names = [a.get("name") or a.get("symbol") for a in alerts]
    return {"count": len(alerts), "names": names}, True


async def read_drawings(overrides: dict, config) -> tuple[dict, bool]:
    result = await draw_list_drawings(overrides, config=config)
    if not result.get("ok"):
        return {"error": result.get("status")}, False
    shapes = result["data"].get("shapes", [])
    # Das Tool liefert den Zeichnungstyp als `type`,
    # nicht als `name` -- `name` gab es nie, der Typ war immer None.
    ids = [{"id": s.get("id"), "type": s.get("type")} for s in shapes]
    return {"count": len(shapes), "shapes": ids}, True


async def read_chart(overrides: dict, config) -> tuple[dict, bool]:
    result = await chart_get_state(overrides, config=config)
    if not result.get("ok"):
        return {"error": result.get("status")}, False
    data = result["data"]
    visible_indicators = sorted(s.get("name") for s in data.get("indicators", []) if s.get("visible"))
    return {
        "symbol": data.get("symbol"),
        "resolution": data.get("resolution"),
        "chart_type": data.get("chart_type"),
        "visible_indicators": visible_indicators,
    }, True


# Die fuenf Bestands-Lesewege in ihrer Aufrufreihenfolge, als (Sektion, Leser).
# Eine Liste statt fuenf einzelner Aufrufe im Tool-Rumpf: so steht die
# Reihenfolge an einer Stelle, und ein sechster Bestand kaeme hier dazu.
BESTAND_READERS = (
    ("pine_scripts", read_pine_scripts),
    ("watchlist", read_watchlist),
    ("alerts", read_alerts),
    ("drawings", read_drawings),
    ("chart", read_chart),
)


async def read_pine_editor_binding(client) -> tuple[dict, bool]:
    """Liest den Bindungszustand der Pine-Editor-Session, OHNE den Editor zu
    oeffnen (s. Modulkopf). Liefert `(sektion, ok)`.

    Drei Ausgaenge, bewusst unterschieden:

    - Editor zu -> `checked: False`, `reason: "editor_closed"`, `ok=True`. Das
      ist kein Fehler, sondern ein Zustand, in dem die Frage nicht
      beantwortbar ist.
    - Editor offen, Zustand nicht lesbar -> `checked: False` mit dem rohen
      Grund und `ok=False`. Hier IST etwas kaputt: die Facade muesste bei
      geoeffnetem Editor erreichbar sein.
    - Editor offen und gelesen -> die vollstaendige Auskunft, `ok=True`."""
    if not await pine_common.is_editor_open(client):
        return {"checked": False, "reason": "editor_closed"}, True

    state = await pine_common.get_binding_state_stable(client)
    if not state.get("ok"):
        return {"checked": False, "reason": state.get("reason", "binding_state_unreadable")}, False

    bound = bool(state.get("bound"))
    script_name = state.get("script_name")
    return {
        "checked": True,
        "bound": bound,
        "script_id": state.get("script_id"),
        # Beide Namen bei gebundener Session, weil `script_title` nach einem
        # Kopiervorgang leer bleibt; bei UNGEBUNDENER Session traegt
        # `script_name` nur TradingViews lokalisierten Anzeigetext und heisst
        # deshalb ehrlich `unbound_placeholder` -- s. Modulkopf.
        "script_name": script_name if bound else None,
        "script_title": state.get("script_title") if bound else None,
        "unbound_placeholder": None if bound else script_name,
    }, True


async def read_widgetbar_page(client) -> Optional[str]:
    """Liest die aktive Seite der rechten Widgetbar -- `None` heisst
    geschlossen. Ein Lesefehler wird ebenfalls als `None` behandelt
    (Bestwert: eine nicht pruefbare Ausgangslage ist besser unrestauriert
    belassen als aufgrund einer geratenen Annahme angefasst)."""
    state = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
    if not state.get("ok") or not state.get("open"):
        return None
    return state.get("active_page")


async def restore_widgetbar_page(client, original_page: Optional[str]) -> Optional[str]:
    """Stellt die Widgetbar-Seite wieder her, die vor den fuenf Lesevorgaengen
    aktiv war -- s. Modulkopf. Liefert eine Warnmeldung, wenn die
    Wiederherstellung nicht moeglich war, sonst `None`."""
    current_page = await read_widgetbar_page(client)
    if current_page == original_page:
        return None
    if original_page in _RESTORABLE_PAGES:
        await _toggle_widgetbar_panel(client, original_page, "open")
        return None
    if original_page is None and current_page in _RESTORABLE_PAGES:
        await _toggle_widgetbar_panel(client, current_page, "close")
        return None
    return (
        f"Widgetbar konnte nicht auf den urspruenglichen Zustand "
        f"('{original_page}') zurueckgestellt werden -- aktuell '{current_page}', "
        "nicht modellierte Seite"
    )
