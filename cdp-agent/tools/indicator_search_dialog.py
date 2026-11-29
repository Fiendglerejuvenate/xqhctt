"""Der Research-Weg durch den Indikator-Dialog -- Dialog offen stehen lassen.

`tv_indicator_search_add_chart` hinterlaesst den Dialog IMMER geschlossen
(`finally` dort). Fuer "mach die Indikatorsuche auf,
filtere nach RSI und lass sie offen -- ich suche mir selbst einen aus" gab es
deshalb keinen Weg. Die Bausteine waren vorhanden, nur nicht als Tool
registriert; dieses Modul ist reine Fassade ueber `indicator_dialog.py`. Das
Anklicken einer Zeile lebt in `indicator_search_dialog_add.py`.

**Die Trefferliste ist immer nur ein Ausschnitt** (gemessen 02.08.2026): die
Ergebnisspalte ist virtualisiert und laedt beim Scrollen nach -- eine Suche
nach "RSI" zeigte zuerst 32 Zeilen, nach dem Herunterscrollen 37 voellig
andere, insgesamt mindestens 68 verschiedene. `dialog_find` scrollt bewusst
NICHT durch: der Nutzer scrollt selbst, genau dafuer bleibt der Dialog offen.
Die Rueckgabe ist als Ausschnitt gekennzeichnet (`visible_only`).

**Chart-Lock**: nur waehrend des jeweiligen Aufrufs gehalten -- der Dialog ist
gemeinsame Chart-UI, zwei gleichzeitige Zugriffe stoeren sich. Darueber hinaus
geht es nicht: der Dialog bleibt ja absichtlich offen stehen.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from . import indicator_dialog as dialog
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, SmokeSkip, tool

# Der Dialog ist Teil der bereits geladenen Chart-UI -- kein Nachladen wie bei
# einem Community-Skript. Knapper Deckel genuegt, gemessen wurde das Suchfeld
# bisher deutlich innerhalb einer Sekunde.
OPEN_POLL_INTERVAL = 0.15
OPEN_POLL_TIMEOUT = 3.0
CLOSE_POLL_INTERVAL = 0.15
CLOSE_POLL_TIMEOUT = 2.0

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Der Ausschnitts-Hinweis geht als `note` mit, nicht nur in den Docstring --
# wer die Rueckgabe liest, muss sehen, dass `count` kein Gesamtergebnis ist.
VISIBLE_ONLY_NOTE = (
    "Nur die aktuell sichtbaren Zeilen: die Ergebnisspalte des Dialogs ist "
    "virtualisiert und laedt beim Scrollen nach. Weiter unten stehen in der "
    "Regel weitere Treffer, die hier nicht aufgefuehrt sind."
)


@tool(
    name="tv_indicator_search_dialog_find",
    description=(
        "Öffnet TradingViews Indikator-Dialog, tippt den Suchbegriff ein und "
        "lässt den Dialog OFFEN stehen -- der Research-Weg: der Nutzer "
        "scrollt selbst durch die gefilterte Liste und sucht sich einen "
        "Indikator aus. Meldet standardmäßig nur, wie viele Treffer sichtbar "
        "sind; die Trefferliste selbst kommt NUR mit include_matches=True -- "
        "sonst ist sie Ballast, der Nutzer schaut ja auf den Bildschirm. Mit "
        "include_matches=True liefert sie Position (wie am Bildschirm von oben "
        "gezählt), Titel, Entity-ID und Herkunft -- für Rückfragen wie "
        "'such mir davon einen von Anbieter X'. ACHTUNG: auch dann ist es ein "
        "AUSSCHNITT, keine vollständige Trefferliste -- die Ergebnisspalte ist "
        "virtualisiert und lädt beim Scrollen nach (visible_only:true). Einen "
        "dialogfreien Weg zur Trefferliste gibt es nicht -- die Liste entsteht "
        "erst im geoeffneten Dialog. Zum Schließen: tv_indicator_search_dialog_close."
    ),
    side_effects=(
        "öffnet den Indikator-Dialog und lässt ihn mit eingetipptem "
        "Suchbegriff offen -- der Dialog verdeckt einen Teil des Charts, bis "
        "er geschlossen wird; kein Chart-Zustand betroffen (weder "
        "Symbol/Timeframe noch die Indikator-Liste)"
    ),
    smoke=SmokeCall(params={"query": "RSI"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt query, count, visible_only, note, "
        "matches_included sowie before_open/applied -- matches "
        "(position/id/title/source) nur bei include_matches=True"
    ),
    params=(
        Param("query", str, required=True, description="Suchbegriff, z. B. 'RSI', 'supertrend', 'order block'"),
        Param(
            "include_matches",
            bool,
            description=(
                "Trefferliste mitschicken (Vorgabe False -- nur auf ausdrückliche "
                "Ansage, sonst genügt der offene Dialog am Bildschirm)"
            ),
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_search_dialog_find(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}
    query = overrides.get("query")
    if not isinstance(query, str) or not query.strip():
        return build_result(False, "invalid_parameter", data={"detail": "query ist Pflicht (nicht-leerer str)"})
    query = query.strip()
    include_matches = bool(overrides.get("include_matches"))

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before = await dialog.read_dialog_state(client)
        if not before.get("ok"):
            return build_result(
                False, "dialog_state_unavailable", data={"detail": before.get("reason", "")}
            )
        before_open = bool(before.get("open"))

        opened = await dialog.open_dialog(client)
        if not opened.get("ok"):
            return build_result(
                False, "dialog_open_failed", data={"detail": opened.get("reason", "")}
            )
        state = await dialog.wait_for_dialog_open(
            client, timeout=OPEN_POLL_TIMEOUT, interval=OPEN_POLL_INTERVAL, sleep=sleep
        )
        if not (state.get("ok") and state.get("open")):
            return build_result(
                False, "dialog_not_open", data={"before_open": before_open, "applied": False}
            )

        found = await dialog.search_dialog(client, query, sleep=sleep)
        if not found.get("ok"):
            # Der Dialog ist waehrend des Tippens zugegangen -- kein stiller
            # Teilerfolg, der Nutzer haette sonst nichts vor sich.
            return build_result(
                False,
                "dialog_closed_unexpectedly",
                data={"query": query, "detail": found.get("reason", "")},
            )

    matches = [
        {
            "position": position,
            "id": item["id"],
            "title": item.get("title"),
            "source": dialog.classify_source(item["id"]),
        }
        for position, item in enumerate(
            [i for i in found.get("items", []) if i.get("id")], start=1
        )
    ]

    warnings = []
    if not matches:
        # Kein ok:false: der bestellte Zustand ist hergestellt -- der Dialog
        # steht offen und zeigt dem Nutzer selbst, dass nichts gefunden wurde.
        warnings.append(f"Keine sichtbaren Treffer fuer {query!r} -- der Dialog steht offen.")

    data = {
        "query": query,
        "count": len(matches),
        "visible_only": True,
        "note": VISIBLE_ONLY_NOTE,
        "matches_included": include_matches,
        "before_open": before_open,
        "applied": not before_open,
    }
    if include_matches:
        # Nur auf ausdrueckliche Ansage -- der Regelfall ist "der Nutzer sieht
        # den offenen Dialog selbst", da waere die Liste unnoetiger Ballast.
        data["matches"] = matches

    return build_result(
        True,
        "ok",
        data=data,
        warnings=warnings,
        side_effects=(
            ["indikator_dialog_geoeffnet"] if not before_open else []
        )
        + ["suchbegriff_im_dialog_getippt"],
    )


@tool(
    name="tv_indicator_search_dialog_scroll",
    description=(
        "Blättert die Trefferliste des OFFENEN Indikator-Dialogs um ein "
        "Sichtfenster weiter -- für 'der, den ich suche, ist nicht dabei, "
        "scroll mal runter'. Ein Fenster je Aufruf, KEIN eigenständiges "
        "Durchscrollen bis zum Ende: geblättert wird nur auf Ansage. Meldet "
        "mit at_end/at_start, ob es weitergeht. Die Trefferliste kommt wie bei "
        "tv_indicator_search_dialog_find nur mit include_matches=True. "
        "ACHTUNG: nach dem Blättern bezieht sich die position von "
        "tv_indicator_search_dialog_add auf die JETZT sichtbaren Zeilen, nicht "
        "mehr auf den Anfang der Liste -- nach dem Scrollen sicherer über "
        "title adressieren. Ist der Dialog zu, kommt ok:false mit "
        "'dialog_not_open'."
    ),
    side_effects=(
        "scrollt die Ergebnisspalte des Indikator-Dialogs -- der Nutzer sieht "
        "danach andere Zeilen; kein Chart-Zustand betroffen, es wird nichts "
        "angeklickt"
    ),
    smoke=SmokeSkip(reason="setzt einen offenen Dialog mit Trefferliste voraus -- der Rauchtest öffnet keinen"),
    returns=(
        "Kontrakt-Ergebnis; data trägt direction, moved, at_start, at_end, count, "
        "matches_included -- matches (position/id/title/source) nur bei include_matches=True"
    ),
    params=(
        Param("direction", str, description="'down' (Vorgabe) oder 'up'"),
        Param(
            "include_matches",
            bool,
            description="Trefferliste der jetzt sichtbaren Zeilen mitschicken (Vorgabe False)",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_search_dialog_scroll(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}
    direction = overrides.get("direction") or "down"
    if direction not in ("down", "up"):
        return build_result(
            False, "invalid_parameter", data={"detail": "direction muss 'down' oder 'up' sein"}
        )
    include_matches = bool(overrides.get("include_matches"))

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        state = await dialog.read_dialog_state(client)
        if not state.get("ok"):
            return build_result(
                False, "dialog_state_unavailable", data={"detail": state.get("reason", "")}
            )
        if not state.get("open"):
            return build_result(
                False, "dialog_not_open", data={"detail": "erst tv_indicator_search_dialog_find"}
            )

        scrolled = await dialog.scroll_results(client, direction)
        if not scrolled.get("ok"):
            return build_result(
                False, "scroll_failed", data={"detail": scrolled.get("reason", "")}
            )

        # Die Liste laedt beim Blaettern nach -- dieselbe Wartelogik wie nach
        # dem Tippen, sonst wird ein Zwischenstand als fertig gelesen.
        listed = await dialog.wait_for_stable_results(client, sleep=sleep)

    if not listed.get("ok"):
        return build_result(
            False, "dialog_closed_unexpectedly", data={"detail": listed.get("reason", "")}
        )

    matches = [
        {
            "position": position,
            "id": item["id"],
            "title": item.get("title"),
            "source": dialog.classify_source(item["id"]),
        }
        for position, item in enumerate(
            [i for i in listed.get("items", []) if i.get("id")], start=1
        )
    ]

    warnings = []
    if not scrolled.get("moved"):
        # Kein ok:false: der Aufruf ist sauber durchgelaufen, es gibt in diese
        # Richtung nur nichts mehr.
        warnings.append(
            "Die Liste hat sich nicht bewegt -- in dieser Richtung ist das Ende bereits erreicht."
        )

    data = {
        "direction": direction,
        "moved": bool(scrolled.get("moved")),
        "at_start": bool(scrolled.get("at_start")),
        "at_end": bool(scrolled.get("at_end")),
        "count": len(matches),
        "visible_only": True,
        "note": VISIBLE_ONLY_NOTE,
        "matches_included": include_matches,
    }
    if include_matches:
        data["matches"] = matches

    return build_result(
        True,
        "ok",
        data=data,
        warnings=warnings,
        side_effects=["trefferliste_gescrollt"] if scrolled.get("moved") else [],
    )
