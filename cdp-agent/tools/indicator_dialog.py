# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Gemeinsame Interaktion mit dem Indikator-Dialog.

Erste ueberwiegend UI-getriebene Tool-Gruppe: es gibt keine JS-API, die
TradingViews gesamten Indikator-Katalog (eingebaut + Community-Skripte) per
Stichwort durchsucht -- nur der Dialog selbst kann das (gemessen 22.07.2026:
`chart.createStudy()` lehnt jede `PUB;...`-Community-ID mit "unexpected
study id" ab -- gemessen 22.07.2026). Dieses Modul buendelt
das Oeffnen, Tippen, Lesen, Klicken und Schliessen -- `indicator_add.py`
und die `indicator_search_dialog*`-Module bauen alle direkt darauf auf,
keine zweite Dialog-Logik.

Elemente werden ausschliesslich ueber `data-name`/`data-role`/`data-id`
angesprochen -- die Abschnitts-Ueberschriften im Dialog ("Meine
Scripts", "Editors' Picks", ...) sind de_DE-Text und werden deshalb bewusst
NICHT gelesen. Herkunft (`classify_source`) kommt stattdessen aus dem
`data-id`-Praefix (`STD;`/`PUB;`/`USER;`), das ist locale-frei.

Schliessen braucht die CDP-`Input`-Domain: ein synthetisches
`KeyboardEvent('keydown', {key:'Escape'})` schliesst den Dialog NICHT
(gemessen 22.07.2026), ein echter `Input.dispatchKeyEvent` (`cdp/keyboard.py`)
schliesst ihn zuverlaessig.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

DIALOG_OPEN_EXPRESSION = load_js("indicator_dialog_open")
READ_RESULTS_EXPRESSION = load_js("indicator_dialog_read_results")
# NEU: eigener Zustands-Leser -- `_read_results()` beantwortet "offen?" nur
# nebenbei (ok:false = zu) und sagt nichts ueber das Suchfeld.
DIALOG_STATE_EXPRESSION = load_js("indicator_dialog_state")

# Gemessen (22.07.2026): TradingViews Trefferliste rendert in mehreren
# Wellen -- ein erster (lokaler/eingebauter) Treffersatz steht sofort, die
# Community-Suche laeuft debounced im Hintergrund nach und KANN den bereits
# "stabilen" Zwischenstand bis zu ~0.6-0.8s spaeter noch einmal korrigieren
# (wiederholt gemessen an identischen Suchbegriffen, keine feste Verzoegerung).
# Ein reiner Zaehl-Poller wuerde den Zwischenstand faelschlich als fertig
# akzeptieren -- deshalb zusaetzlich eine Bestaetigungsrunde nach einer
# laengeren Pause, statt dem ersten stabilen Stand sofort zu vertrauen.
SEARCH_POLL_INTERVAL = 0.15
SEARCH_STABLE_ROUNDS = 2
SEARCH_CONFIRM_DELAY = 0.5
SEARCH_POLL_TIMEOUT = 6.0

# Gemessen (22.07.2026, live-Konformitaetslauf gegen alle Tool-Gruppen in
# einer Sitzung): der Dialog meldet `opened: "clicked"`, bevor React das
# Suchfeld tatsaechlich gemountet hat -- unter Last (nach vielen
# vorangegangenen Chart-Operationen derselben Sitzung) kann das erste
# `_type_query()` deshalb einmalig `search_input_not_found` liefern, obwohl
# der Dialog Sekundenbruchteile spaeter laengst da ist. Ein einzelner
# Tipp-Fehlschlag darf `search_dialog()` deshalb nicht sofort aufgeben lassen
# -- ein kurzer Retry (Altcode-Vorbild `openDialog()`: pollt bis zu 20x auf
# das Suchfeld) faengt genau dieses Fenster ab.
TYPE_RETRY_ATTEMPTS = 5

_Sleep = Optional[Callable[[float], Awaitable[None]]]


def classify_source(study_id: Optional[str]) -> str:
    """Leitet die Herkunft eines Treffers aus dem `data-id`-Praefix ab --
    locale-frei, anders als die Abschnitts-Ueberschriften des Dialogs.

    Gemessen (22.07.2026): `STD;...` = eingebaut/Strategie, `PUB;...` =
    Community-Skript, `USER;...` = eigenes gespeichertes Skript. Ein paar
    eingebaute Basis-Studien (z. B. "Volume@tv-basicstudies") tragen kein
    `STD;`-Praefix, sondern ein `@`-Suffix -- ebenfalls eingebaut.
    """
    if not study_id:
        return "unknown"
    if study_id.startswith("STD;"):
        return "built_in"
    if study_id.startswith("PUB;"):
        return "community"
    if study_id.startswith("USER;"):
        return "saved_script"
    if "@" in study_id:
        return "built_in"
    return "unknown"


async def open_dialog(client) -> dict:
    """Oeffnet den Dialog -- No-op, wenn er schon offen ist."""
    return await client.evaluate(DIALOG_OPEN_EXPRESSION)


async def read_dialog_state(client) -> dict:
    """NEU: liest, ob der Dialog offen ist und ob sein Suchfeld schon steht.

    Reiner Lesezugriff. Getrennt von `_read_results()`, weil dort "offen"
    nur ein Nebenprodukt der Trefferliste ist -- hier ist es die Frage.
    """
    return await client.evaluate(DIALOG_STATE_EXPRESSION)


async def wait_for_dialog_open(client, *, timeout: float, interval: float, sleep: _Sleep = None) -> dict:
    """NEU: pollt, bis Dialog UND Suchfeld stehen.

    Der Klick eilt dem DOM voraus: `open_dialog()` meldet `opened:"clicked"`,
    bevor React das Suchfeld gemountet hat (gemessen 22.07.2026, deshalb
    existiert auch TYPE_RETRY_ATTEMPTS). Ein Tool, das den Dialog OFFEN
    stehen laesst, darf sich darauf nicht verlassen -- es hat keinen
    nachfolgenden Tippversuch, der den Fehlstand noch aufdecken wuerde.
    """
    sleeper = sleep or asyncio.sleep
    deadline_rounds = max(1, int(timeout / interval))
    state = await read_dialog_state(client)
    for _round_index in range(deadline_rounds):
        if state.get("ok") and state.get("open") and state.get("search_input_ready"):
            return state
        await sleeper(interval)
        state = await read_dialog_state(client)
    return state


async def wait_for_dialog_closed(client, *, timeout: float, interval: float, sleep: _Sleep = None) -> dict:
    """NEU: pollt, bis der Dialog aus dem DOM verschwunden ist.

    Gegenstueck zu `wait_for_dialog_open()`. Der Escape-Tastendruck wirkt
    nicht zwingend im selben Tick -- ein einzelner Nachlesevorgang koennte
    einen noch vorhandenen Dialog sehen und faelschlich Misserfolg melden.
    """
    sleeper = sleep or asyncio.sleep
    deadline_rounds = max(1, int(timeout / interval))
    state = await read_dialog_state(client)
    for _round_index in range(deadline_rounds):
        if state.get("ok") and not state.get("open"):
            return state
        await sleeper(interval)
        state = await read_dialog_state(client)
    return state


async def _read_results(client) -> dict:
    return await client.evaluate(READ_RESULTS_EXPRESSION)


async def _type_query(client, query: str) -> dict:
    expression = render_js("indicator_dialog_type_query", QUERY=safe_string(query))
    return await client.evaluate(expression)


async def search_dialog(client, query: str, *, sleep: _Sleep = None) -> dict:
    """Tippt den Suchbegriff und wartet, bis die Trefferliste stabil UND
    bestaetigt ist -- setzt einen bereits GEOEFFNETEN Dialog voraus
    (`open_dialog()` zuerst). Liefert `{"ok": False, ...}`, wenn der Dialog
    waehrenddessen verschwunden ist (z. B. extern geschlossen), sonst
    `{"ok": True, "count": int, "items": [{"id":..., "title":...}, ...]}` --
    ein leeres Ergebnis (`count: 0`) ist ein gueltiger, stabiler Zustand,
    kein Fehler.

    Zwei Stufen, weil ein reiner Zaehl-Poller hier nachweislich zu frueh
    zuschlaegt (s. Modul-Konstanten): `SEARCH_STABLE_ROUNDS`x dieselbe
    Trefferzahl gilt nur als KANDIDAT; erst eine zweite Lesung nach
    `SEARCH_CONFIRM_DELAY` entscheidet, ob es dabei bleibt. Weicht die
    Bestaetigung ab, laeuft das Stabilitaets-Zaehlen mit dem neuen Stand
    weiter, statt den falschen Kandidaten zurueckzugeben.
    """
    sleeper = sleep or asyncio.sleep
    typed: dict = {"ok": False}
    for attempt in range(TYPE_RETRY_ATTEMPTS):
        typed = await _type_query(client, query)
        if typed.get("ok"):
            break
        if attempt + 1 < TYPE_RETRY_ATTEMPTS:
            await sleeper(SEARCH_POLL_INTERVAL)
    if not typed.get("ok"):
        return {"ok": False, "reason": typed.get("reason", "type_failed")}

    return await wait_for_stable_results(client, sleep=sleep)


async def wait_for_stable_results(client, *, sleep: _Sleep = None) -> dict:
    """Wartet, bis die Trefferliste stabil UND bestaetigt ist.

    Aus `search_dialog()` herausgeloest, weil das Scrollen
    (`scroll_results()`) dieselbe Wartelogik braucht -- die Liste laedt beim
    Scrollen ebenso nach wie beim Tippen. Kein zweiter Nachbau.
    """
    sleeper = sleep or asyncio.sleep
    # Rundenbasiert statt wall-clock-Deadline (wie `cdp/wait.py`) -- ein
    # injizierter No-op-Sleep in Tests durchlaeuft so eine feste,
    # vorhersagbare Rundenzahl statt einer realen Zeitspanne.
    rounds = max(1, int(SEARCH_POLL_TIMEOUT / SEARCH_POLL_INTERVAL) + 1)
    stable_count = 0
    last_count: Optional[int] = None
    snapshot: dict = {"ok": False}
    for _round_index in range(rounds):
        snapshot = await _read_results(client)
        if snapshot.get("ok"):
            count = snapshot.get("count")
            if count == last_count:
                stable_count += 1
            else:
                stable_count = 1
                last_count = count
            if stable_count >= SEARCH_STABLE_ROUNDS:
                await sleeper(SEARCH_CONFIRM_DELAY)
                confirmed = await _read_results(client)
                if confirmed.get("ok") and confirmed.get("count") == count:
                    return confirmed
                # Korrektur eingetroffen (oder Dialog inzwischen zu) --
                # mit dem neuen Stand weiterzaehlen statt zurueckzugeben.
                snapshot = confirmed
                if confirmed.get("ok"):
                    last_count = confirmed.get("count")
                    stable_count = 1
                else:
                    last_count = None
                    stable_count = 0
                continue
        else:
            stable_count = 0
            last_count = None
        if _round_index + 1 < rounds:
            await sleeper(SEARCH_POLL_INTERVAL)
    return snapshot


async def scroll_results(client, direction: str) -> dict:
    """NEU: blaettert die Ergebnisspalte um ein Sichtfenster weiter.

    Nur auf Ansage -- eigenstaendiges Durchscrollen ist ausdruecklich nicht
    gewollt (so festgelegt seit 02.08.2026). Setzt einen offenen Dialog voraus.
    """
    expression = render_js("indicator_dialog_scroll", DIRECTION=safe_string(direction))
    return await client.evaluate(expression)


async def click_result(client, study_id: str) -> dict:
    """Klickt die Ergebniszeile mit der gegebenen `data-id`."""
    expression = render_js("indicator_dialog_click_result", STUDY_ID=safe_string(study_id))
    return await client.evaluate(expression)


async def close_dialog(client) -> dict:
    """Schliesst den Dialog per echtem Escape-Tastendruck (CDP-Input-Domain,
    Stufe 3) und bestaetigt das Schliessen am DOM. Best-effort: wirft nie,
    damit ein Aufrufer im `finally` nicht seinerseits eine Ausnahme fangen
    muss -- Kriterium ist "Dialog danach zu", nicht "close() darf nicht
    scheitern"."""
    try:
        await keyboard.press_escape(client)
    except Exception:  # noqa: BLE001 -- best-effort, s. Docstring
        pass
    check = await _read_results(client)
    return {"ok": True, "closed": not bool(check.get("ok"))}
