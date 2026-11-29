# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Zustandsschutz für die Tool-Gruppe Beobachtungsliste -- eigene,
dedizierte Fixture statt einer Erweiterung von `chart_state_guard.py`: die
Beobachtungsliste hängt nicht am Chart-Zustand (kein Chart-Lock, s.
`tools/watchlist_read.py`-Moduldocstring), sondern an einer selbst benannten
Testliste (`zz_test_watchlist`) -- ein eigenständiges Konzept, keine
Erweiterung der bestehenden Symbol/Timeframe/Pane-Wiederherstellung.

Anders als bei Zeichnungen (`draw_state_guard.py`) gibt es hier keinen
Chart-Lock-Reentranz-Konflikt -- dieser Wächter ruft deshalb direkt die
echten, registrierten Tool-Funktionen auf (`tools.watchlist_delete.
watchlist_delete_entire_list`), keinen Nachbau der JS-Bausteine.

Zwei Richtungen, beide über `test_watchlist_live_smoke.py` rot->grün
belegt:
    (a) eine selbst angelegte Testliste verschwindet auch bei
        Testabbruch -- `remove_test_watchlist_if_present()` im Teardown.
    (b) eine fremde Liste bleibt unangetastet -- `other_lists()` vor und
        nach dem Testlauf roh verglichen (Namen, IDs, Symbolzahlen UND
        Aktiv-Status), AUSSER der Testliste selbst. Anders als beim
        generischen Dialog-Wächter (`dialog_guard.py`, "Wächter, nicht
        Ankläger") ist eine veränderte fremde Liste ein echter Datenschaden,
        kein kosmetischer Rest -- die Fixture WIRFT deshalb, statt nur zu
        warnen (Präzedenzfall: der `unsaved_dialog_left_open`-Zweig in
        `chart_state_guard.py`).

**Aktiv-Status gehört zum Unversehrtheits-Vergleich dazu** (gemessen):
`tv_watchlist_new` aktiviert die neue Liste automatisch, und nach
`tv_watchlist_delete_entire_list` wählt TradingView selbst irgendeine verbleibende Liste
als neue aktive -- ohne Gegenmaßnahme bliebe
nach jedem Testlauf eine ANDERE fremde Liste aktiv als vorher, ein echter,
bleibender Fußabdruck. `_restore_active_list()` im Teardown aktiviert
deshalb wieder die Liste, die vor dem Testlauf aktiv war.

**Das Ziel wird gesichert, bevor irgendetwas es verändern kann.** Die
Fixture liest das Vorher-Inventar EIN Mal, ganz am Anfang -- welche Liste
dabei aktiv war, wird sofort gemerkt, und der Wiederherstellungs-Zyklus
läuft seither in einem `try`/`finally`, das direkt danach beginnt, nicht
erst am `yield`. Bricht der weitere Aufbau selbst ab (z. B. weil
`zz_test_watchlist` schon vorher im Inventar stand), läuft die
Wiederherstellung trotzdem. `_restore_active_list()` meldet einen
Fehlschlag außerdem sichtbar zurück (Rückgabe-Dict statt stillem
`except: pass`) -- ein Wächter, der bei einem Lesefehlschlag einfach
nichts tut, ist von einem funktionierenden nicht unterscheidbar.

**Der Klick-Rücklaufwert selbst ist kein Wirkungsnachweis:** `ok: true` vom
Zeilenklick heißt nur "Zeile gefunden und `.click()` ausgeführt", nicht "die
Liste ist jetzt aktiv" -- dieselbe Regel wie bei
`tools/watchlist_manage.py`/`tools/watchlist_delete.py` (Erfolg über
den zurückgelesenen Endzustand, nie über den Rücklaufwert des Eingriffs).
`_restore_active_list()` liest deshalb nach dem Klick den Kopfzeilen-Titel
zurück und pollt, bis er auf den Zielnamen umspringt (gemessene Zeiten und
Herleitung des Poll-Fensters bei `ACTIVE_LIST_VERIFY_ATTEMPTS`) -- bleibt er
unverändert, meldet die Funktion `click_without_effect`, nicht `ok: true`.
"""

from __future__ import annotations

import asyncio
import pprint
from typing import Awaitable, Callable, Iterator, Optional

import pytest

from cdp import connection
from cdp.js_loader import render_js
from cdp.sanitize import safe_string
from tools import watchlist_clear, watchlist_delete, watchlist_get, watchlist_read
from tools.chart_common import resolve_chart_client
from tools.watchlist_lists import SYSTEM_LIST_IDS

TEST_WATCHLIST_NAME = "zz_test_watchlist"

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def snapshot_inventory(client) -> Optional[list]:
    """Liest das vollständige Watchlist-Inventar (Name, ID, Symbol- und
    Abschnittszahl, aktiv) über den bereits produktiven Baustein aus
    `tools/watchlist_read.py` -- `None` bei einem Lesefehlschlag."""
    opened = await watchlist_read._open_lists_dialog(client)
    if not opened.get("ok"):
        return None
    rows_result = await watchlist_read._read_dialog_rows(client)
    await watchlist_read._close_lists_dialog(client)
    if not rows_result.get("ok"):
        return None
    return rows_result.get("rows", [])


def other_lists(rows: list) -> list:
    """Alle Inventar-Zeilen außer der Testliste selbst UND dem System-Eintrag
    "Gelöschte Symbole" (`tools.watchlist_lists.SYSTEM_LIST_IDS`), sortiert
    nach ID -- die Bezugsgröße für den Unversehrtheits-Vergleich (Richtung
    b). Der System-Eintrag ist keine fremde Nutzerliste: er wächst durch
    JEDES entfernte Symbol in JEDER Liste von selbst (Plattformverhalten),
    ein Test dieser Datei, der ein neues Symbol entfernt, würde die
    byte-genaue Gleichheit sonst verlässlich verletzen, ohne dass irgendeine
    fremde Liste tatsächlich verändert wurde."""
    return sorted(
        (
            r
            for r in rows
            if (r.get("title") or "").strip().lower() != TEST_WATCHLIST_NAME.lower()
            and r.get("id") not in SYSTEM_LIST_IDS
        ),
        key=lambda r: str(r.get("id")),
    )


def _active_list_id(rows: list) -> Optional[str]:
    active = next((r for r in rows if r.get("active")), None)
    return active.get("id") if active else None


# Gemessen (27.07.2026, Testlayout, sieben Runden, real zwischen Krypto USDT
# und einer eigens angelegten Testliste hin- und hergeklickt): ein
# Zeilenklick im "Watchlisten"-Dialog SCHLIESST den Dialog sofort (ein
# erneuter Dialog-Read direkt danach liefert durchgehend "dialog_not_open") --
# die Wirkung ist deshalb nicht über einen erneuten Dialog-Read sichtbar,
# sondern über den Kopfzeilen-Titel (`_read_active_list_name`, dialogfrei;
# passt zum Docstring von `cdp/js/watchlist_dialog_row_click.js`: "Header-
# Titel wechselt sofort"). Zeit vom `ok:true` des Klicks bis der
# Header-Titel auf den Zielnamen umspringt, sieben Einzelwerte: 0.097s,
# 0.056s, 0.104s, 0.050s, 0.098s, 0.053s, 0.102s (Min 0.050s, Max 0.104s).
# 0.05s/20 Versuche = 1.0s-Deckel, rund das 10-fache des gemessenen Maximums --
# dieselbe Größenordnung Sicherheitsabstand wie bei `watchlist_read.py`s
# DIALOG_ROWS_POLL_ATTEMPTS/_INTERVAL (dort rund das 12-fache).
ACTIVE_LIST_VERIFY_ATTEMPTS = 20
ACTIVE_LIST_VERIFY_INTERVAL = 0.05


async def _restore_active_list(client, target_id: Optional[str], *, sleep: _Sleep = None) -> dict:
    """Aktiviert wieder die Liste, die vor dem Testlauf aktiv war:
    `tv_watchlist_new` aktiviert die neue Liste automatisch, TradingView
    wählt nach `tv_watchlist_delete_entire_list` selbst eine neue aktive Liste. Meldet
    einen Fehlschlag sichtbar im Rückgabe-Dict statt ihn still zu
    verschlucken (s. Moduldocstring).

    Der Rücklaufwert des Klicks selbst ist KEIN Wirkungsnachweis (dieselbe
    Regel wie bei `tools/watchlist_manage.py`/`tools/watchlist_delete.py`:
    UI-Eingriffe werden über den zurückgelesenen Endzustand nachgewiesen,
    nicht über ihren eigenen Rücklaufwert) -- nach dem Klick wird deshalb
    der Kopfzeilen-Titel zurückgelesen und gepollt, bis er auf den Zielnamen
    umspringt oder das Poll-Fenster (s. Modulkonstanten) abläuft. Bleibt der
    Titel unverändert, meldet die Funktion `click_without_effect` statt
    `ok: True` -- ein wirkungsloser Klick ist ein stiller No-op, kein
    Fehlerfall, den TradingView selbst meldet."""
    if target_id is None:
        return {"ok": True, "reason": "no_target"}
    sleeper = sleep or asyncio.sleep
    try:
        opened = await watchlist_read._open_lists_dialog(client)
        if not opened.get("ok"):
            return {"ok": False, "reason": "dialog_open_failed", "detail": opened}
        rows_result = await watchlist_read._read_dialog_rows(client)
        if not rows_result.get("ok"):
            await watchlist_read._close_lists_dialog(client)
            return {"ok": False, "reason": "rows_unreadable", "detail": rows_result}
        rows = rows_result.get("rows", [])
        target_row = next((r for r in rows if r.get("id") == target_id), None)
        if target_row is None:
            await watchlist_read._close_lists_dialog(client)
            return {"ok": False, "reason": "target_missing", "detail": target_id}
        if _active_list_id(rows) == target_id:
            await watchlist_read._close_lists_dialog(client)
            return {"ok": True, "reason": "already_active"}

        target_title = (target_row.get("title") or "").strip().lower()
        await client.evaluate(render_js("watchlist_dialog_row_click", ROW_ID=safe_string(target_id)))

        observed_name: Optional[str] = None
        for attempt in range(ACTIVE_LIST_VERIFY_ATTEMPTS):
            observed_name = await watchlist_read._read_active_list_name(client)
            if observed_name is not None and observed_name.strip().lower() == target_title:
                await watchlist_read._close_lists_dialog(client)
                return {"ok": True, "reason": "restored"}
            if attempt + 1 < ACTIVE_LIST_VERIFY_ATTEMPTS:
                await sleeper(ACTIVE_LIST_VERIFY_INTERVAL)

        await watchlist_read._close_lists_dialog(client)
        return {
            "ok": False,
            "reason": "click_without_effect",
            "detail": {"expected": target_row.get("title"), "observed": observed_name},
        }
    except Exception as exc:  # noqa: BLE001 -- Fehlschlag wird gemeldet, nicht verschluckt
        return {"ok": False, "reason": "exception", "detail": str(exc)}


async def remove_test_watchlist_if_present(client) -> dict:
    """Löscht `zz_test_watchlist`, falls vorhanden -- über den echten,
    registrierten Löschweg (`tv_watchlist_delete_entire_list`). Best-effort: ein
    Teardown, der selbst wirft, würde eine bereits geworfene
    Test-Ausnahme verdecken (Vorbild `draw_state_guard`/`dialog_guard`:
    Wächter, nicht Ankläger -- gilt für das AUFRÄUMEN selbst, nicht für
    den Unversehrtheits-Vergleich fremder Listen, s. Moduldocstring)."""
    try:
        return await watchlist_delete.watchlist_delete_entire_list({"name": TEST_WATCHLIST_NAME, "confirm": True})
    except Exception as exc:  # noqa: BLE001 -- best-effort, s. Docstring
        return {"ok": False, "reason": "exception", "detail": str(exc)}


async def _snapshot_cycle() -> Optional[list]:
    """Ein vollständiger Zyklus: Client holen, Inventar lesen, Verbindungen
    schließen -- selbstständig statt clientübergreifend gehalten, weil ein
    Websocket-Client an die `asyncio`-Schleife gebunden ist, in der er
    entstand (Vorbild `chart_state_guard._snapshot_scenario`)."""
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Watchlist-Inventar nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        return await snapshot_inventory(client)
    finally:
        await connection.close_all()


async def _teardown_cycle(target_active_id: Optional[str], *, remove_test_list: bool) -> dict:
    """Ein vollständiger Zyklus: Testliste entfernen (falls gewünscht),
    ursprünglich aktive Liste wiederherstellen, Inventar erneut lesen,
    Verbindungen schließen. `remove_test_list=False`, wenn `zz_test_
    watchlist` schon VOR dem Testlauf im Inventar stand (dieser Fall bleibt
    bewusst unangetastet, s. `protected_test_watchlist`) -- die
    Aktiv-Zeiger-Wiederherstellung läuft davon unabhängig immer."""
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Watchlist-Inventar nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        delete_result = None
        if remove_test_list:
            delete_result = await remove_test_watchlist_if_present(client)
        restore = await _restore_active_list(client, target_active_id)
        after_rows = await snapshot_inventory(client)
        return {"after_rows": after_rows, "restore": restore, "delete_result": delete_result}
    finally:
        await connection.close_all()


@pytest.fixture
def protected_test_watchlist() -> Iterator[list]:
    """Sichert das Fremd-Inventar vor dem Test und stellt es nach dem Test
    sicher: entfernt `zz_test_watchlist`, falls sie noch existiert (Richtung
    a), stellt die vorher aktive Liste wieder her, und prüft danach, dass
    alle ÜBRIGEN Listen unverändert sind (Richtung b) -- auch wenn der Test
    mittendrin mit einer Ausnahme abbricht ODER schon der eigene Aufbau
    abbricht (z. B. weil `zz_test_watchlist` schon VOR diesem Testlauf im
    Inventar stand). Ziel und Zustand werden direkt nach dem einzigen Lese-
    zugriff auf das Vorher-Inventar erfasst, und der Wiederherstellungs-
    Zyklus läuft in einem `try`/`finally`, das ab dort gilt -- nicht erst am
    `yield` --, damit er nicht mehr daran hängt, dass der übrige Aufbau
    durchkommt.

    Liefert das Vorher-Inventar als Liste, falls ein Test es selbst braucht.
    """
    before_rows = asyncio.run(_snapshot_cycle())
    if before_rows is None:
        pytest.skip("Watchlist-Inventar vor dem Test nicht lesbar -- Live-Voraussetzung fehlt")

    target_active_id = _active_list_id(before_rows)
    before_other = other_lists(before_rows)
    preexisting_test_list = any(
        (r.get("title") or "").strip().lower() == TEST_WATCHLIST_NAME.lower() for r in before_rows
    )

    try:
        if preexisting_test_list:
            pytest.skip(
                f"'{TEST_WATCHLIST_NAME}' stand schon VOR diesem Testlauf im Inventar -- "
                "vermutlich Rest eines vorigen Abbruchs, von Hand prüfen statt automatisch anzufassen."
            )
        yield before_rows
    finally:
        teardown = asyncio.run(
            _teardown_cycle(target_active_id, remove_test_list=not preexisting_test_list)
        )

        assert teardown["restore"].get("ok"), (
            "Aktive Watchlist nach dem Testlauf NICHT wiederhergestellt",
            teardown["restore"],
        )

        after_rows = teardown["after_rows"]
        assert after_rows is not None, "Watchlist-Inventar nach dem Testlauf nicht lesbar"

        if not preexisting_test_list:
            # Ein Tupel als Assertion-Meldung wird von pytest ueber `saferepr()`
            # gekuerzt (~240 Zeichen) -- bei einem `delete_result` mit Zeitreihe
            # bliebe davon nur ein abgeschnittenes "...". Ein bereits fertig
            # formatierter String umgeht das und bleibt vollstaendig lesbar.
            assert not any(
                (r.get("title") or "").strip().lower() == TEST_WATCHLIST_NAME.lower() for r in after_rows
            ), (
                f"'{TEST_WATCHLIST_NAME}' nach dem Testlauf NICHT entfernt\n"
                f"{pprint.pformat(teardown['delete_result'], width=100)}"
            )  # Richtung (a)

        after_other = other_lists(after_rows)
        assert after_other == before_other, (
            "Fremde Watchlists wurden durch den Testlauf verändert",
            before_other,
            after_other,
        )  # Richtung (b)


# -- Vorhandene Liste des Entwicklungskontos -----------------------------------
#
# Der Free-Plan des Entwicklungskontos laesst keine weitere Beobachtungsliste
# zu (gemessen 16.09.2026) -- `zz_test_watchlist` ist dort nicht anlegbar.
# Getestet wird deshalb auf der aktiven, bereits vorhandenen Liste. Sie ist
# Testkulisse des Entwicklungskontos: sie wird vor dem Test geleert und danach
# nicht zurueckgestellt (Ansage des Kontoinhabers: im Dev-Account darf
# Angelegtes liegen bleiben).


async def _clear_active_list_cycle() -> dict:
    """Liest den Namen der aktiven Liste und leert sie ueber den echten,
    registrierten Weg (`tv_watchlist_remove_all_symbols`)."""
    try:
        active = await watchlist_get.watchlist_get_active_list_symbols({})
        if not active.get("ok"):
            return {"ok": False, "detail": active}
        name = active["data"]["list_name"]
        if not active["data"]["symbols"]:
            return {"ok": True, "name": name}
        cleared = await watchlist_clear.watchlist_remove_all_symbols({"name": name, "confirm": True})
        return {"ok": bool(cleared.get("ok")), "name": name, "detail": cleared}
    finally:
        await connection.close_all()


@pytest.fixture
def active_dev_watchlist() -> str:
    """Name der aktiven Liste des Entwicklungskontos -- zu Testbeginn leer."""
    result = asyncio.run(_clear_active_list_cycle())
    if not result.get("ok"):
        pytest.fail(f"Aktive Beobachtungsliste nicht lesbar oder nicht leerbar: {result}")
    return result["name"]
