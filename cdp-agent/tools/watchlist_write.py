# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_add` -- das hinzufügende Werkzeug der Tool-Gruppe
Beobachtungsliste, nimmt ein Symbol ODER ein JSON-Array (dieselbe Staffelung
wie `tv_watchlist_remove_symbols`, s. dort). `tv_watchlist_remove_symbols` (Entfernen) sitzt
in `tools/watchlist_remove.py`, dort auch dessen gemessener Weg -- reine
Zeilengrenze (350-Zeilen-Regel), keine fachliche Trennung (Vorbild
`draw_write.py`/`draw_remove.py`). Lesen (`tv_watchlist_get_active_list_symbols`, geteilte
Bausteine) sitzt in `tools/watchlist_read.py`, das `name`-Wechsel-Arbeit-
Zurückstellen-Muster in `tools/watchlist_target.py`, Listenverwaltung
(neu/leeren/löschen) in `tools/watchlist_manage.py`.

Gemessener Weg (27.07.2026, Testlayout): `[data-name="add-symbol-button"]`
öffnet den Symbolsuche-Dialog, Text per nativem Value-Setter ins Suchfeld
(`input.search-k2RBvLVM`). FALLE (bei einer Nachpruefung entdeckt): ein normaler,
echter Enter-Tastendruck fügt NICHT nur den aktiven Treffer hinzu, sondern
-- ohne jeden Treffer -- auch den roh getippten Suchstring selbst als
Symbol, obwohl die Ergebnisliste 0 Treffer zeigt (TradingView validiert das
nicht). Der Weg läuft deshalb über einen direkten Klick auf die
Ergebniszeile mit exakt passendem `data-symbol-name`
(`watchlist_add_symbol_click_result.js`): kein Treffer -> kein Klick ->
nichts hinzugefügt, ohne Enter zu benutzen. Dialog bleibt offen (kein Shift
nötig), damit `tv_watchlist_add` bei mehreren Symbolen alle nacheinander im
selben Dialog klicken kann. Wirkt SYNCHRON (gemessen, kein
Promise-Nachzügler wie beim Zeichnen) -- Erfolg wird trotzdem
ausschließlich über die Symbolliste vor/nach dem Eingriff festgestellt
(Regel 1 der Zeichen-Gruppe: der Rückgabewert eines Klicks ist kein
Nachweis).

**Eintragslimit (live gemessen 29.07.2026, `zz_test_grosse_liste`, 1000
Einträge -- Symbole UND Trennzeichen zusammengezählt):** ist die aktive
Liste voll, öffnet ein erfolgreicher Ergebniszeilen-Klick statt einer
Aufnahme TradingViews Warnung `[data-name="warning-dialog"]` ("Die
Watchlist kann keine weiteren Einträge mehr aufnehmen [...]"). Der Dialog
ist modal -- ohne Erkennung liefe jeder weitere Klick ins Leere, während
das Ergebnis weiter `ok:true` meldet. `_add_symbols()` prüft deshalb nach
JEDEM erfolgreichen Klick per `watchlist_limit_dialog_close.js`, ob der
Dialog jetzt steht: steht er, wird er dort sofort geschlossen (gemessen:
ein synthetisches `element.click()` auf `[data-qa-id="ok-btn"]` genügt,
DOM-Scan danach 0 Treffer -- anders als der Bestätigungsdialog derselben
Gruppe, der Rect + CDP-Maus braucht, s. `watchlist_confirm_dialog_button_
rect.js`), und die Zugabeschleife bricht ab. `warning-dialog` ist ein
generischer Anker (auch vom Pine-Editor benutzt, s.
`pine_editor_unsaved_dialog_state.js`) -- dieser Check läuft deshalb NUR
innerhalb dieses Zugabezyklus, nicht standalone.

**Der Dialog-Rückgabewert selbst entscheidet NICHTS** -- er liefert nur die
Kandidatenmenge (das auslösende Symbol und alle danach nicht mehr
versuchten). Ob ein Kandidat tatsächlich `list_full` zugerechnet wird,
entscheidet wie überall in dieser Gruppe der zurückgelesene Endzustand
(`after_set`): ein Kandidat, der trotz offenstehendem Dialog doch noch in
der Symbolliste auftaucht (Race zwischen Bestandssprung und Dialog-Aufbau),
zählt als `added`, nicht als `list_full`.

`_add_symbols()` ist der Kern von `tv_watchlist_add`, gleichgültig ob ein
Symbol oder mehrere übergeben wurden: überspringt bereits enthaltene Symbole
VOR jedem UI-Zugriff -- das verhindert den Doppeleintrag strukturell, statt
sich auf TradingViews eigenes (ungemessenes) Dedup-Verhalten zu verlassen.
`_parse_symbols_flexible()` gehört fachlich zu `tv_watchlist_remove_symbols`, bleibt
aber hier (bei `_parse_symbol_list()`, dem sie ihr Parsing unterstellt),
damit `tools/watchlist_remove.py` sie importieren kann, ohne eine
Zirkelabhängigkeit zu riskieren.
"""

from __future__ import annotations

import asyncio
import json
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .watchlist_read import _BROWSER_PARAMS, _ensure_panel_open, _read_active_list_name, _read_tree_symbols
from .watchlist_target import _apply_restore_outcome, _resolve_named_list, _restore_previous_list

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Entfernen wirkt gemessen synchron (0,003-0,107 s). Die Suchergebnisliste
# im "Symbol hinzufügen"-Dialog debounced dagegen (vergleichbar dem
# Indikator-Dialog, `indicator_dialog.py`) -- der Klick auf die passende
# Ergebniszeile wird deshalb bounded wiederholt statt eines festen Sleeps.
ADD_RESULT_RETRY_ATTEMPTS = 6
ADD_RESULT_RETRY_INTERVAL = 0.2


def _parse_symbol_list(raw) -> tuple[Optional[list], Optional[dict]]:
    """Hausmuster für Listen-Parameter (Vorbild `indicator_settings.
    _parse_inputs()`, `draw_write._parse_points()`): nimmt einen JSON-String
    (CLI/MCP) oder eine bereits geparste Liste (direkte Python-Aufrufer/
    Tests) entgegen. Liefert bei Fehlschlag ein fertiges `build_result`-
    Ergebnis als zweites Tupel-Element."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"symbols ist kein gültiges JSON: {exc}"}
            )
    elif isinstance(raw, list):
        parsed = raw
    else:
        return None, build_result(
            False,
            "invalid_parameter",
            data={"detail": "symbols ist Pflicht (JSON-Array von Symbol-Strings, oder derselbe Array als String)"},
        )
    if not isinstance(parsed, list) or not parsed:
        return None, build_result(False, "invalid_parameter", data={"detail": "symbols muss ein nicht-leeres Array sein"})

    cleaned: list = []
    for index, entry in enumerate(parsed):
        if not isinstance(entry, str) or not entry.strip():
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"symbols[{index}] muss ein nicht-leerer String sein"}
            )
        cleaned.append(entry.strip())
    return cleaned, None


def _parse_symbols_flexible(raw) -> tuple[Optional[list], Optional[dict]]:
    """Wie `_parse_symbol_list()`, akzeptiert zusätzlich einen bloßen
    Symbol-String ohne JSON-Hülle (`tv_watchlist_remove_symbols`s "ein ODER
    mehrere") -- ein String, der kein gültiges JSON-Array ist, wird als
    genau ein Symbol behandelt statt abgelehnt."""
    if isinstance(raw, list):
        return _parse_symbol_list(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None, build_result(False, "invalid_parameter", data={"detail": "symbol ist Pflicht"})
    try:
        decoded = json.loads(raw.strip())
    except json.JSONDecodeError:
        return _parse_symbol_list([raw.strip()])
    if isinstance(decoded, list):
        return _parse_symbol_list(decoded)
    return _parse_symbol_list([raw.strip()])


def _dedupe_preserving_order(symbols: list) -> list:
    """Mehrfachnennungen desselben Symbols zusammenfassen, Reihenfolge des
    ersten Vorkommens behalten. Von `_add_symbols()` und `_remove_symbols()`
    gleichermaßen benutzt: beide klicken je Symbol EINMAL in TradingViews
    Oberfläche, und ein zweiter Klick auf dieselbe Zeile macht den ersten
    rückgängig (gemessen 21.08.2026 beim Hinzufügen)."""
    seen: set = set()
    unique: list = []
    for symbol in symbols:
        if symbol in seen:
            continue
        seen.add(symbol)
        unique.append(symbol)
    return unique


async def _add_symbols(client, symbols: list, *, sleep: _Sleep = None) -> dict:
    """Fügt Symbole zur aktiven Liste hinzu -- Kern von `tv_watchlist_add`,
    gleichgültig ob ein Symbol oder mehrere. Verifiziert ausschließlich
    über die Symbolliste vor/nach dem Eingriff. Liefert ein
    Kontrakt-Ergebnis mit `data.added`/`already_contained`/`not_found`/
    `list_full`/`list_name` -- Letzteres frisch zum Zeitpunkt des Eingriffs
    gelesen (nicht als Parameter durchgereicht), da die aktive Liste
    jederzeit eine der Listen des Nutzers sein kann und der Aufrufer sonst
    nicht erkennen könnte, worauf tatsächlich geschrieben wurde.

    `list_full` trägt die Symbole, die TradingViews Eintragslimit zum Opfer
    fielen (s. Moduldocstring) -- das auslösende Symbol UND alle danach noch
    nicht versuchten, getrennt von `not_found` ("gibt es nicht"). Symbole,
    die VOR dem Limit noch durchgingen, bleiben in `added`."""
    sleeper = sleep or asyncio.sleep

    # Mehrfachnennungen desselben Symbols im SELBEN
    # Aufruf werden zusammengefasst, bevor irgendetwas geklickt wird. Gemessen:
    # symbol=["BINANCE:XRPUSDT", "BINANCE:XRPUSDT"] gegen eine Liste ohne das
    # Symbol endete mit after_count == before_count und beiden Vorkommen in
    # `not_found` -- das Symbol war hinterher GAR NICHT in der Liste. Ursache:
    # die Ergebniszeile des Suchdialogs schaltet um, der zweite Klick auf
    # dieselbe Zeile nahm das gerade aufgenommene Symbol wieder heraus. Die
    # Ergebnislisten beschreiben Symbole, nicht Aufrufpositionen -- ein doppelt
    # genanntes Symbol steht darin deshalb genau einmal.
    symbols = _dedupe_preserving_order(symbols)

    panel = await _ensure_panel_open(client)
    if not panel.get("ok"):
        return panel

    list_name = await _read_active_list_name(client)

    before = await _read_tree_symbols(client)
    if before is None:
        return build_result(False, "watchlist_unavailable", data={"detail": "Symbolliste vor dem Hinzufügen nicht lesbar"})
    before_set = set(before)

    already_contained = [s for s in symbols if s in before_set]
    to_type = [s for s in symbols if s not in before_set]

    if not to_type:
        return build_result(
            True,
            "ok",
            data={
                "added": [],
                "already_contained": already_contained,
                "not_found": [],
                "list_full": [],
                "before_count": len(before_set),
                "after_count": len(before_set),
                "list_name": list_name,
            },
        )

    opened = await client.evaluate(load_js("watchlist_add_symbol_open"))
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "add_dialog_open_failed"), data={})

    list_full_candidates: list = []
    # Vorher aktiver Kategorie-Reiter des Suchdialogs, falls die Eingabe ihn
    # auf "Alle" zuruecksetzen musste (s. `watchlist_add_symbol_type.js`).
    previous_filter: Optional[str] = None
    for index, symbol in enumerate(to_type):
        typed = await client.evaluate(render_js("watchlist_add_symbol_type", QUERY=safe_string(symbol)))
        if previous_filter is None and typed.get("filter_reset_from"):
            previous_filter = typed["filter_reset_from"]
        if not typed.get("ok"):
            continue  # dieses Symbol landet unten in not_found, nächstes wird trotzdem versucht

        click_expression = render_js("watchlist_add_symbol_click_result", SYMBOL=safe_string(symbol))
        clicked = {"ok": False}
        for attempt in range(ADD_RESULT_RETRY_ATTEMPTS):
            clicked = await client.evaluate(click_expression)
            if clicked.get("ok"):
                break
            if attempt + 1 < ADD_RESULT_RETRY_ATTEMPTS:
                await sleeper(ADD_RESULT_RETRY_INTERVAL)
        # Kein Treffer nach allen Versuchen -> kein Klick ausgefuehrt, das
        # Symbol landet unten ueber den before/after-Vergleich in not_found.

        if clicked.get("ok"):
            # Ein erfolgreicher Klick kann statt einer Aufnahme TradingViews
            # Eintragslimit-Warnung geöffnet haben (s. Moduldocstring) --
            # modal, deshalb sofort prüfen und schließen statt weiter gegen
            # den Dialog zu klicken. Der Rückgabewert liefert nur die
            # Kandidatenmenge -- ob sie wirklich list_full zugerechnet wird,
            # entscheidet unten der zurückgelesene Endzustand.
            limit_check = await client.evaluate(load_js("watchlist_limit_dialog_close"))
            if limit_check.get("present"):
                list_full_candidates = to_type[index:]
                break

    await client.evaluate(
        render_js("watchlist_add_symbol_close", RESTORE_FILTER=safe_string(previous_filter or ""))
    )

    after = await _read_tree_symbols(client)
    if after is None:
        return build_result(False, "watchlist_unavailable", data={"detail": "Symbolliste nach dem Hinzufügen nicht lesbar"})
    after_set = set(after)

    # Endzustand entscheidet, nicht der Dialog-Rückgabewert (s. Moduldocstring):
    # ein Kandidat, der es trotz offenstehendem Dialog doch noch in die Liste
    # geschafft hat, zählt als added, nicht als list_full.
    added = [s for s in to_type if s in after_set]
    list_full = [s for s in list_full_candidates if s not in after_set]
    not_found = [s for s in to_type if s not in after_set and s not in list_full]

    warnings = []
    if not_found:
        warnings.append(f"Nicht gefunden: {', '.join(not_found)}")
    if list_full:
        warnings.append(f"Watchlist voll, nicht aufgenommen: {', '.join(list_full)}")

    # `ok` folgt dem Endzustand -- true genau dann, wenn JEDES
    # verlangte Symbol danach in der Liste steht (`already_contained` zaehlt
    # als Erfolg: das Ziel ist erreicht). Vorher meldete dieser Weg pauschal
    # `ok: true` und widersprach damit seiner eigenen Warnung. Der Grund steht
    # im Status, solange er eindeutig ist; bei gemischten Ursachen trennt ihn
    # `data` (not_found/list_full) auf, weil ein Feld nur einen Grund traegt.
    fehlend_beide = bool(not_found) and bool(list_full)
    if not not_found and not list_full:
        ok, status = True, "ok"
    elif fehlend_beide:
        ok, status = False, "incomplete"
    elif list_full:
        ok, status = False, "watchlist_full"
    else:
        ok, status = False, "symbols_not_found"

    return build_result(
        ok,
        status,
        data={
            "added": added,
            "already_contained": already_contained,
            "not_found": not_found,
            "list_full": list_full,
            "before_count": len(before_set),
            "after_count": len(after_set),
            "list_name": list_name,
        },
        side_effects=["symbole_hinzugefügt"] if added else [],
        warnings=warnings,
    )


@tool(
    name="tv_watchlist_add",
    description=(
        "Fügt ein Symbol oder mehrere (JSON-Array) zu einer "
        "Beobachtungsliste hinzu, über tv_watchlist_get_active_list_symbols zurückgelesen "
        "verifiziert -- zählt den Endzustand je Symbol (added/"
        "already_contained/not_found/list_full), kein pauschaler Abbruch "
        "bei einem unbekannten Symbol dazwischen. ok ist true GENAU DANN, "
        "wenn jedes verlangte Symbol danach in der Liste steht "
        "(already_contained zählt als Erfolg -- das Ziel ist erreicht). "
        "Sonst ok:false mit dem Grund im Status: watchlist_full (Liste voll) "
        "oder symbols_not_found (Symbol gibt es nicht) -- bei beiden Ursachen "
        "zugleich incomplete, dann trennt data auf. Erneutes Aufrufen ist "
        "unschädlich: bereits enthaltene Symbole landen in already_contained. "
        "Ohne 'name' die aktive Liste, kein Wechsel. Mit 'name' wird die "
        "benannte Liste zuerst aktiviert und danach die vorher aktive "
        "Liste wiederhergestellt -- der tatsächliche Ablauf steht in "
        "side_effects des Ergebnisses. Wird die Zielliste während des "
        "Laufs voll (TradingViews Eintragslimit), landen das auslösende "
        "Symbol und alle noch nicht versuchten in list_full statt in "
        "not_found -- der Warndialog wird dabei erkannt und geschlossen, "
        "bevor das Tool zurückkehrt. Scheitert mit 'name' die Rückstellung "
        "der vorher aktiven Liste, meldet data.previous_list_restored das "
        "als False, zusätzlich eine Warnung -- die eigentliche Arbeit war "
        "davon unberührt."
    ),
    side_effects=(
        "fügt Symbol(e) zur Zielliste hinzu; mit 'name' zusätzlich: "
        "aktiviert die Zielliste und stellt danach die vorher aktive "
        "Liste wieder her"
    ),
    smoke=SmokeCall(params={"symbol": "NICHT_VORHANDENES_SYMBOL_XYZ123"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt added, already_contained, not_found, "
        "list_full, before_count, after_count, list_name, und -- nur mit "
        "'name' -- previous_list_restored"
    ),
    params=(
        Param(
            "symbol",
            str,
            required=True,
            description='Ein Symbol, oder ein JSON-Array mehrerer Symbol-Strings als String, z. B. \'["BINANCE:BTCUSDT","BINANCE:ETHUSDT"]\'',
        ),
        Param("name", str, description="Zielliste -- ohne Angabe die aktive Liste"),
        *_BROWSER_PARAMS,
    ),
)
async def watchlist_add(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    symbols, failure = _parse_symbols_flexible(overrides.get("symbol"))
    if failure is not None:
        return failure
    assert symbols is not None  # für Typprüfer -- failure wäre sonst gesetzt

    name = overrides.get("name")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "name muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        name = name.strip()

    client, _config, client_failure = await resolve_chart_client(overrides, config=config)
    if client_failure is not None:
        return client_failure

    context, resolve_failure = await _resolve_named_list(client, name, sleep=sleep)
    if resolve_failure is not None:
        return resolve_failure

    restored_ok = True
    try:
        result = await _add_symbols(client, symbols, sleep=sleep)
    finally:
        restored_ok = await _restore_previous_list(client, context, sleep=sleep)

    if not context["switched"]:
        return result
    side_effects = list(result.get("side_effects", [])) + ["liste_gewechselt_und_zurückgestellt"]
    result = build_result(
        result["ok"], result["status"], data=result["data"], warnings=result.get("warnings", []), side_effects=side_effects
    )
    return _apply_restore_outcome(result, context, restored_ok)

