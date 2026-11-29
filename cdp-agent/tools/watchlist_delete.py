# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_watchlist_delete_entire_list` -- löscht eine Beobachtungsliste SAMT Inhalt.
`tv_watchlist_remove_all_symbols` (nur leeren) sitzt in `tools/watchlist_clear.py`,
`tv_watchlist_new` (Anlegen) in `tools/watchlist_manage.py` -- reine
Zeilengrenze (350-Zeilen-Regel), keine fachliche Trennung (Vorbild
`draw_write.py`/`draw_remove.py`).

**Leeren und Löschen sind zwei verschiedene Wege, keine Parametrisierung
desselben Wegs** (Entscheidung vom 27.07.2026). TradingViews
eigene Oberfläche vermischt beides: der Menüpunkt "Liste löschen" im
Kopfzeilen-Menü öffnet einen Bestätigungsdialog "Alle Symbole löschen?"
und LEERT NUR -- die Liste bleibt danach unverändert im Inventar (zweimal
gemessen, s. `tools/watchlist_clear.py`). Der echte Löschweg liegt im
"Watchlisten"-Dialog am Zeilenende: ein eigenes Aktions-Icon (`action-4`,
`[data-name="remove-button"]`) öffnet einen ZWEITEN, anders formulierten
Bestätigungsdialog ("Diese Watchlist löschen?"). Beide Bestätigungsdialoge
teilen sich Struktur und Button-Kennung (`[data-name="confirm-dialog"]`,
`data-qa-id="yes-btn"`/`"no-btn"`) -- die Zuordnung, welcher Dialog gerade
offen ist, läuft deshalb ausschließlich über den AUSLÖSER (welcher Weg
gerade eingeschlagen wurde), nie über eine Suche quer durch mehrere offene
Dialoge.

`_click_confirm_dialog()` (echter CDP-Mausklick -- ein synthetisches
`.click()` blieb hier gemessen wirkungslos) sitzt in `tools/watchlist_read.
py`, geteilt mit `tools/watchlist_manage.py` (dort ungenutzt: Anlegen
braucht keinen Bestätigungsdialog).

`tv_watchlist_delete_entire_list` verlangt `confirm=True` (Präzedenzfall `tv_draw_remove_all_drawings`:
nicht rückholbar, trifft ohne Bestätigung Nutzerdaten). Der `name`-Parameter
ist optional -- ohne Angabe trifft die Aktion die aktive Liste. Anders als
`tv_watchlist_remove_all_symbols` braucht das KEINEN Aktivwechsel: die Lösch-Aktion
(Zeilen-Icon im "Watchlisten"-Dialog) wirkt über die Zeilen-ID, unabhängig
vom Aktivzustand -- ohne `name` wählt `_find_target_row()`
(`tools/watchlist_target.py`) stattdessen die aktuell aktive Zeile aus dem
Inventar.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable, Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool
from .watchlist_read import _BROWSER_PARAMS, _click_confirm_dialog, _close_lists_dialog, _open_lists_dialog, _read_dialog_rows
from .watchlist_target import _find_target_row

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Feldauswahl.
# `before_count`/`after_count` bleiben FACHDATUM im Standard-Set, nicht
# Diagnose: bei einem Loeschtool IST der Nachweis "wirklich weg, nicht nur
# geleert" das Ergebnis selbst, keine Nebenbeobachtung (Gegenprobe aus
# `field_selection.py`s Modulkopf -- ihr Fehlen wuerde `ok:true` zu einer
# unbelegten Behauptung machen). `verify_timeline`/`verify_elapsed_total`
# dagegen sind das Lehrbuchbeispiel fuer Diagnose: Wartezeiten und
# Poll-Verlauf ueber eine verzoegerte Bestaetigung, nicht Eigenschaften der
# gelöschten Liste.
WATCHLIST_DELETE_FIELDS = FieldSpec(
    fields=(
        Field("name", standard=True),
        Field("before_count", standard=True),
        Field("after_count", standard=True),
        Field("verify_timeline", kind=DIAGNOSTIC),
        Field("verify_elapsed_total", kind=DIAGNOSTIC),
    ),
)

# Bounded Retry für den Bestätigungsdialog (montiert per React-State-Update,
# analog `watchlist_read.MENU_CLICK_RETRY_ATTEMPTS`). Dieselben Werte gelten
# in `tools/watchlist_clear.py` -- beide Werkzeuge bedienen denselben
# Dialogtyp, unabhängig voneinander gemessen mit demselben Ergebnis.
CONFIRM_RETRY_ATTEMPTS = 5
CONFIRM_RETRY_INTERVAL = 0.3

# Rundenbasiertes Nachlesen des Inventars nach einem Bestätigungsklick,
# statt eines einzelnen Lesevorgangs.
VERIFY_ATTEMPTS = 10
VERIFY_INTERVAL = 0.3

# Gemessen (Live-Lauf, Testlayout): eine einzelne Nachbeobachtung lag nur
# rund 60ms hinter dem Ende der zehnrundigen Verify-Schleife oben (2.819s ->
# 2.879s) -- die Zeile stand da noch, unmittelbar danach war sie weg. Die
# Wirkung tritt also ein, nur später als die kurze Schleife oben hinsieht;
# deshalb hier ein deutlich größeres Fenster, das MITENTSCHEIDET.
#
# Der Deckel ist bewusst großzügig statt genau: TradingView ist eine stark
# belastete Fremdplattform, ihre Antwortzeit schwankt und laesst sich aus
# einem einzelnen Messwert nicht ableiten. Gewartet wird deshalb auf die
# Bestaetigung des Zustands, nicht auf den Ablauf einer geschaetzten Frist --
# der Deckel begrenzt nur, wie lange erfolglos gewartet wird.
#
# Zyklusdauer (schließen, öffnen, lesen, schließen) separat gemessen
# (Testlayout, acht Runden aus geschlossenem Dialogzustand): 0.062s-0.101s,
# kein Ausreißer über 0.11s -- naeher an den ~60ms oben als an den 0.6s, die
# `tools/watchlist_read.py`s `ACTIVATE_SETTLE_SECONDS` fuers AKTIVIEREN einer
# Zeile nennt (andere Aktion). Mit dem 1.0s-Abstand macht das rund 1.1s/Runde,
# bei 30 Runden rund 33s gesamt. Im Normalfall kostet das nichts: die Schleife
# bricht ab, sobald die Zeile weg ist, und laeuft ueberhaupt nur, wenn die
# kurze Verify-Schleife oben die Wirkung nicht schon gesehen hat.
REOPEN_FOLLOWUP_ATTEMPTS = 30
REOPEN_FOLLOWUP_INTERVAL = 1.0


async def _reopened_inventory_wait(
    client, row_id: str, confirm_time: float, *, sleep: _Sleep = None
) -> tuple[list[dict], Optional[list]]:
    """Wartet weiter auf die Wirkung, nachdem die kurze Verify-Schleife sie
    nicht gesehen hat: je Runde Dialog schließen, neu öffnen, Inventar lesen
    -- ein echt unabhängiger Lesevorgang je Runde, kein Poll auf offen
    gehaltenem Dialog.

    Bricht ab, sobald die Zeile verschwindet; dann ist die Wirkung bestaetigt
    und `elapsed_seconds` der letzten Runde nennt die Dauer. Bleibt sie ueber
    das ganze Fenster, ist die Wirkung unbestaetigt -- auch das ein Messwert.

    Gibt die Zeitreihe zurueck und die Zeilen des Lesevorgangs, in dem die
    Zeile verschwunden war; letztere sind `None`, solange das nicht eintrat."""
    sleeper = sleep or asyncio.sleep
    entries: list[dict] = []
    gone_rows: Optional[list] = None
    for attempt in range(REOPEN_FOLLOWUP_ATTEMPTS):
        await _close_lists_dialog(client)
        reopened = await _open_lists_dialog(client, sleep=sleep)
        read_ok = False
        still_present: Optional[bool] = None
        if reopened.get("ok"):
            rows_result = await _read_dialog_rows(client, sleep=sleep)
            read_ok = bool(rows_result.get("ok"))
            if read_ok:
                rows = rows_result.get("rows", [])
                still_present = any(r["id"] == row_id for r in rows)
                if not still_present:
                    gone_rows = rows
        await _close_lists_dialog(client)
        entries.append(
            {
                "phase": "reopened_dialog",
                "elapsed_seconds": round(time.monotonic() - confirm_time, 3),
                "read_ok": read_ok,
                "still_present": still_present,
            }
        )
        if read_ok and still_present is False:
            break
        if attempt + 1 < REOPEN_FOLLOWUP_ATTEMPTS:
            await sleeper(REOPEN_FOLLOWUP_INTERVAL)
    return entries, gone_rows


@tool(
    name="tv_watchlist_delete_entire_list",
    description=(
        "Löscht eine Beobachtungsliste SAMT Inhalt -- über den echten "
        "Löschweg im 'Watchlisten'-Dialog (Zeilen-Aktion 'Entfernen'), "
        "NICHT über das Kopfzeilen-Menü (das leert nur, s. "
        "tv_watchlist_remove_all_symbols). Ohne 'name' die aktive Liste -- die Aktion trifft die "
        "Zeile über ihre ID, ohne sie zur aktiven zu machen, ein "
        "Aktivwechsel entfällt deshalb ganz. Nachgewiesen über das "
        "Inventar: die Liste steht danach nicht mehr darin, nicht nur "
        "leer. Greift nur mit confirm=True; ohne Bestätigung wird nichts "
        "angefasst. Die Rückgabe nennt die tatsächlich gelöschte Liste "
        "(name), nicht zwingend den angeforderten. Bleibt die Zeile nach "
        "der Bestätigung im Inventar, wird auf ihr Verschwinden gewartet "
        "(rund 33 s Deckel, Abbruch sobald sie weg ist) -- TradingView "
        "quittiert unter Last verzögert. Status 'delete_not_confirmed' "
        "heißt deshalb NICHT 'fehlgeschlagen', sondern 'ausgelöst und "
        "bestätigt, Wirkung nicht nachweisbar': dann das Inventar prüfen "
        "(tv_watchlist_list_all_lists), nicht erneut löschen."
    ),
    side_effects="löscht eine Beobachtungsliste unwiderruflich (nur mit confirm=True) -- kein Aktivwechsel nötig",
    smoke=SmokeCall(params={"name": "NICHT_VORHANDENE_LISTE_XYZ123", "confirm": False}),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, before_count, after_count -- "
        "bei verzögerter Bestätigung zusätzlich verify_timeline und "
        "verify_elapsed_total (rohe Zeitreihe), dann auch bei ok=True. "
        "Standard-Set: name, before_count, after_count -- das ist bei einem "
        "Löschtool der Wirkungsnachweis selbst, kein Beiwerk. Diagnosefelder "
        "(nur auf Anforderung): verify_timeline, verify_elapsed_total"
    ),
    params=(
        Param("name", str, description="Zielliste -- ohne Angabe die aktive Liste"),
        Param("confirm", bool, default=False, description="Muss explizit True sein, sonst wird nichts gelöscht"),
        *_BROWSER_PARAMS,
    ),
    fields=WATCHLIST_DELETE_FIELDS,
)
async def watchlist_delete_entire_list(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            return build_result(
                False, "invalid_parameter", data={"detail": "name muss, wenn angegeben, ein nicht-leerer str sein"}
            )
        name = name.strip()
    if overrides.get("confirm") is not True:
        return build_result(
            False,
            "confirm_required",
            data={"detail": "confirm=True ist Pflicht, um eine Watchlist zu löschen -- nichts wurde gelöscht"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure
    sleeper = sleep or asyncio.sleep

    opened = await _open_lists_dialog(client, sleep=sleep)
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "dialog_open_failed"), data={})

    row, rows_before = await _find_target_row(client, name)
    if row is None:
        await _close_lists_dialog(client)
        return build_result(False, "watchlist_not_found", data={"name": name})
    target_name = row.get("title") or name
    before_count = len(rows_before)

    clicked = await client.evaluate(render_js("watchlist_dialog_row_delete_click", ROW_ID=safe_string(row["id"])))
    if not clicked.get("ok"):
        await _close_lists_dialog(client)
        return build_result(False, clicked.get("reason", "delete_click_failed"), data={"name": target_name})

    confirmed: dict = {"ok": False}
    for attempt in range(CONFIRM_RETRY_ATTEMPTS):
        confirmed = await _click_confirm_dialog(client, confirm=True)
        if confirmed.get("ok"):
            break
        if attempt + 1 < CONFIRM_RETRY_ATTEMPTS:
            await sleeper(CONFIRM_RETRY_INTERVAL)
    if not confirmed.get("ok"):
        return build_result(False, "confirm_dialog_not_found", data={"name": target_name})

    confirm_time = time.monotonic()
    verify_timeline: list[dict] = []
    after_rows: Optional[list] = None
    for attempt in range(VERIFY_ATTEMPTS):
        rows_result = await _read_dialog_rows(client, sleep=sleep)
        read_ok = bool(rows_result.get("ok"))
        still_present: Optional[bool] = None
        if read_ok:
            after_rows = rows_result.get("rows", [])
            still_present = any(r["id"] == row["id"] for r in after_rows)
        verify_timeline.append(
            {
                "phase": "verify",
                "elapsed_seconds": round(time.monotonic() - confirm_time, 3),
                "read_ok": read_ok,
                "still_present": still_present,
            }
        )
        if read_ok and still_present is False:
            break
        if attempt + 1 < VERIFY_ATTEMPTS:
            await sleeper(VERIFY_INTERVAL)
    await _close_lists_dialog(client)

    if after_rows is None:
        return build_result(
            False, "watchlist_unavailable", data={"name": target_name, "detail": "Inventar nach dem Löschen nicht lesbar"}
        )
    # Die Nachbeobachtung entscheidet mit, statt ein bereits
    # gefälltes Urteil nur noch zu protokollieren. Verschwindet die Zeile in
    # ihrem Fenster, ist das Löschen nachgewiesen -- nur später als früher
    # hingesehen wurde.
    warnings: list[str] = []
    timeline_data: dict = {}
    if any(r["id"] == row["id"] for r in after_rows):
        followup_entries, gone_rows = await _reopened_inventory_wait(client, row["id"], confirm_time, sleep=sleep)
        verify_timeline.extend(followup_entries)
        timeline_data = {
            "verify_timeline": verify_timeline,
            "verify_elapsed_total": verify_timeline[-1]["elapsed_seconds"],
        }
        if gone_rows is None:
            # `delete_not_confirmed` statt `delete_failed` -- gemessen
            # ist NICHT, dass das Löschen fehlschlug, sondern dass die Wirkung
            # im Fenster nicht nachweisbar war. Der Unterschied entscheidet,
            # was ein Aufrufer tut: nachsehen statt einen unwiderruflichen
            # Löschvorgang zu wiederholen.
            return build_result(
                False,
                "delete_not_confirmed",
                data={
                    "name": target_name,
                    "detail": (
                        "Löschen ausgelöst und bestätigt, Wirkung im Beobachtungsfenster "
                        "nicht nachweisbar -- Inventar prüfen statt den Löschvorgang zu wiederholen"
                    ),
                    **timeline_data,
                },
                warnings=[
                    "Der Bestätigungsklick ist erfolgt; ob die Liste gelöscht wurde, ist ungemessen",
                ],
            )
        after_rows = gone_rows
        warnings = [
            f"Wirkung erst nach {timeline_data['verify_elapsed_total']}s im Inventar bestätigt",
        ]

    return build_result(
        True,
        "ok",
        data={
            "name": target_name,
            "before_count": before_count,
            "after_count": len(after_rows),
            **timeline_data,
        },
        warnings=warnings,
        side_effects=["watchlist_gelöscht"],
    )
