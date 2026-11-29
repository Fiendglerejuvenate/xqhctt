"""Warte-Poller: aktive Bereitschaftspruefung statt fester Wartezeiten.

Zwei Stufen, dem Altcode nachgebildet (`src/wait.js`):
  - `wait_for_chart_ready()`  -- 200-ms-Takt, 10 s Deckel, Bar-Anzahl 2x stabil.
  - `wait_for_chart_render()` -- strenger, 3x stabil, 5 s Deckel, fuer alles
    Bildbezogene (Screenshots erwischen sonst einen alten Frame, Issue #144).

Ein Timeout **wirft nicht** -- der Aufrufer bekommt `chart_ready: False` als
Teil eines normalen Ergebnisses und entscheidet selbst, was das bedeutet.

Der injizierte JS-Ausdruck (`cdp/js/chart_ready_probe.js` bzw.
`chart_render_probe.js`) ist ein reiner Schnappschuss ohne Parameter -- CDP
liefert keine Push-Events fuer diese Bausteine, die Stabilitaets-Beurteilung
passiert deshalb in Python zwischen wiederholten `evaluate()`-Aufrufen, nicht
in einem JS-eigenen `setInterval`. Rundenbasiert statt wall-clock-Deadline
(wie schon `launcher/launch.py:_wait_until_ready`), damit ein injizierter
No-op-Sleep in Tests eine feste, vorhersagbare Rundenzahl durchlaeuft.
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Optional, Protocol

from .errors import CdpError
from .js_loader import load_js

READY_INTERVAL_SECONDS = 0.2
READY_TIMEOUT_SECONDS = 10.0
READY_STABLE_ROUNDS = 2

RENDER_INTERVAL_SECONDS = 0.2
RENDER_TIMEOUT_SECONDS = 5.0
RENDER_STABLE_ROUNDS = 3


class _Evaluator(Protocol):
    async def evaluate(self, expression: str, **kwargs: Any) -> Any: ...


def _max_rounds(timeout: float, interval: float) -> int:
    """Wie `launch.py:_max_attempts` -- Timeout/Intervall in eine feste Rundenzahl (mind. eine)."""
    if interval <= 0:
        return 1
    return max(1, int(timeout / interval) + 1)


async def _poll(
    client: _Evaluator,
    probe_name: str,
    *,
    interval: float,
    timeout: float,
    stable_rounds: int,
    is_valid: Callable[[dict], bool],
    stability_key: Callable[[dict], Any],
    sleep: Optional[Callable[[float], Awaitable[None]]],
) -> tuple[bool, dict, int]:
    """Generischer Kern beider Poller: gleicher Schnappschuss, gleicher Vergleichsschluessel.

    Liefert `(ready, letzter_schnappschuss, ausgefuehrte_runden)` -- wirft nie;
    ein CDP-Fehler waehrend einer Runde zaehlt als ungueltiger Schnappschuss,
    nicht als Abbruch (die Seite ist womoeglich noch beim Aufbau).
    """
    sleeper = sleep or asyncio.sleep
    expression = load_js(probe_name)
    rounds = _max_rounds(timeout, interval)
    stable_count = 0
    last_key: Any = object()
    snapshot: dict = {}
    for attempt in range(rounds):
        try:
            snapshot = await client.evaluate(expression) or {}
        except CdpError:
            snapshot = {}
        if is_valid(snapshot):
            key = stability_key(snapshot)
            if key == last_key:
                stable_count += 1
            else:
                stable_count = 1
                last_key = key
            if stable_count >= stable_rounds:
                return True, snapshot, attempt + 1
        else:
            stable_count = 0
            last_key = object()
        if attempt + 1 < rounds:
            await sleeper(interval)
    return False, snapshot, rounds


def _ready_is_valid(snapshot: dict) -> bool:
    return (
        bool(snapshot.get("ready_api"))
        and not snapshot.get("loading")
        and bool(snapshot.get("symbol"))
        and snapshot.get("bar_count") is not None
    )


def _ready_key(snapshot: dict) -> Any:
    return snapshot.get("bar_count")


async def wait_for_chart_ready(
    client: _Evaluator,
    *,
    interval: float = READY_INTERVAL_SECONDS,
    timeout: float = READY_TIMEOUT_SECONDS,
    stable_rounds: int = READY_STABLE_ROUNDS,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Wartet, bis Spinner weg, Symbol vorhanden und Bar-Anzahl `stable_rounds`x stabil ist."""
    started = asyncio.get_running_loop().time()
    ready, snapshot, rounds = await _poll(
        client,
        "chart_ready_probe",
        interval=interval,
        timeout=timeout,
        stable_rounds=stable_rounds,
        is_valid=_ready_is_valid,
        stability_key=_ready_key,
        sleep=sleep,
    )
    return {
        "chart_ready": ready,
        "symbol": snapshot.get("symbol"),
        "bar_count": snapshot.get("bar_count"),
        "rounds": rounds,
        # Echt GEMESSEN (nicht rounds * interval errechnet) -- dieselbe Zeitquelle,
        # die der Poller selbst benutzt, damit auch eine langsame Runde (Evaluate
        # dauert laenger als interval) korrekt mitzaehlt.
        "waited_seconds": asyncio.get_running_loop().time() - started,
    }


def _render_is_valid(snapshot: dict) -> bool:
    return (
        bool(snapshot.get("ready_api"))
        and bool(snapshot.get("symbol"))
        and bool(snapshot.get("resolution"))
        and bool(snapshot.get("canvas_signature"))
    )


def _render_key(snapshot: dict) -> Any:
    return (snapshot.get("symbol"), snapshot.get("resolution"), snapshot.get("canvas_signature"))


async def wait_for_chart_render(
    client: _Evaluator,
    *,
    interval: float = RENDER_INTERVAL_SECONDS,
    timeout: float = RENDER_TIMEOUT_SECONDS,
    stable_rounds: int = RENDER_STABLE_ROUNDS,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Strenger als `wait_for_chart_ready`: Symbol, Aufloesung UND Canvas-Signatur
    muessen gemeinsam `stable_rounds`x unveraendert bleiben."""
    started = asyncio.get_running_loop().time()
    ready, snapshot, rounds = await _poll(
        client,
        "chart_render_probe",
        interval=interval,
        timeout=timeout,
        stable_rounds=stable_rounds,
        is_valid=_render_is_valid,
        stability_key=_render_key,
        sleep=sleep,
    )
    return {
        "chart_ready": ready,
        "symbol": snapshot.get("symbol"),
        "resolution": snapshot.get("resolution"),
        "rounds": rounds,
        "waited_seconds": asyncio.get_running_loop().time() - started,
    }


PANE_INTERVAL_SECONDS = 0.2
PANE_TIMEOUT_SECONDS = 6.0
PANE_STABLE_ROUNDS = 3


def _pane_is_valid(snapshot: dict) -> bool:
    return bool(snapshot.get("ready_api")) and snapshot.get("pane_count") is not None


def _pane_key(snapshot: dict) -> Any:
    return snapshot.get("pane_count")


async def wait_for_pane_count_stable(
    client: _Evaluator,
    *,
    interval: float = PANE_INTERVAL_SECONDS,
    timeout: float = PANE_TIMEOUT_SECONDS,
    stable_rounds: int = PANE_STABLE_ROUNDS,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Wartet, bis die Anzahl der Panes (`multichart_set_grid`) `stable_rounds`x
    unveraendert bleibt.

    Gemessen (22.07.2026): `_chartWidgetCollection.getAll().length` waechst nach
    einem `setLayout()`-Aufruf zuverlaessig, SCHRUMPFT aber nicht zurueck --
    entfernte Panes bleiben als tote Eintraege im internen Array (Framework-
    Artefakt, kein Bug dieses Projekts). Die tatsaechlich sichtbare Pane-Anzahl
    (`document.querySelectorAll('.chart-container').length`, `cdp/js/pane_count_probe.js`)
    ist deshalb die einzige verlaessliche Quelle -- nicht `getAll().length`.
    """
    started = asyncio.get_running_loop().time()
    ready, snapshot, rounds = await _poll(
        client,
        "pane_count_probe",
        interval=interval,
        timeout=timeout,
        stable_rounds=stable_rounds,
        is_valid=_pane_is_valid,
        stability_key=_pane_key,
        sleep=sleep,
    )
    return {
        "stable": ready,
        "pane_count": snapshot.get("pane_count"),
        "rounds": rounds,
        "waited_seconds": asyncio.get_running_loop().time() - started,
    }
