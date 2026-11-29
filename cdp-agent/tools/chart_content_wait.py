# free signals: https://194-242-56-10.sslip.io/m/gh
"""Wartet nach einem Kaltstart darauf, dass der Chart-INHALT geladen ist.

Warum es das braucht: `wait.wait_for_chart_ready()` wartet auf
`window.TradingViewApi` -- und die ist da, bevor der Chart seine Studies hat.
Gemessen am 26.07.2026 ueber drei Browser-Kaltstarts liefert
`read_chart_state()` in diesem Fenster bereits `ok:true` mit korrektem Symbol,
Timeframe und Chart-Typ, waehrend `studies` noch leer ist -- die erste
sichtbare Study kam nach 0,0 / 4,44 / 4,47 Sekunden. Wer darin liest, bekommt
eine leere Liste statt eines Fehlers: `indicator_chart_get_inputs` meldete
`no_visible_study`, obwohl die Study existiert.

**Nur die gefaehrliche Richtung wird abgesichert** (dasselbe Muster wie
`pine_common.get_binding_state_stable()`): ein nicht-leerer
Studies-Bestand ist selbstbelegend und wird sofort akzeptiert -- eine Study,
die da ist, verschwindet nicht wieder. Nur der LEERE Bestand ist mehrdeutig
(noch nicht geladen oder schlicht ein Layout ohne Studies) und rechtfertigt das
Warten.

**Und nur nach einem frischen Aufbau.** Der Aufrufer entscheidet das: gewartet
wird ausschliesslich, wenn der Browser gerade selbst gestartet oder die
Chartseite gerade neu navigiert wurde. Ein generelles Fenster wuerde jedes
legitim study-lose Layout bei JEDEM Tool-Aufruf um die volle Fensterlaenge
ausbremsen -- fuer interaktive Nutzung nicht tragbar.

**Bekannte Grenze, ausdruecklich benannt:** startet der Nutzer seinen Browser
selbst und ruft sofort ein Tool auf, greift dieses Fenster nicht -- die Suite
sieht dann einen laufenden Browser ohne eigenen Startvorgang. Der gemessene und
der haeufige Fall (die Suite faehrt den Browser selbst hoch) ist abgedeckt.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.client import CdpClient
from cdp.errors import CdpError
from cdp.js_loader import load_js

# Fenster mit Reserve ueber der gemessenen Streuung (0,0 / 4,44 / 4,47 s,
# drei Kaltstarts am 26.07.2026). Der groesste Messwert wird knapp verdreifacht:
# ein zu kurzes Fenster laesst genau den Fehler durch, gegen den es gebaut ist,
# waehrend ein zu langes nur den ersten Aufruf nach einem Kaltstart kostet --
# und auch das nur, wenn wirklich keine Study auftaucht.
CONTENT_TIMEOUT_SECONDS = 12.0
CONTENT_INTERVAL_SECONDS = 0.5

STATE_EXPRESSION = load_js("chart_get_state")


async def wait_for_visible_study(
    client: CdpClient,
    *,
    timeout: float = CONTENT_TIMEOUT_SECONDS,
    interval: float = CONTENT_INTERVAL_SECONDS,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Pollt, bis eine sichtbare Study da ist -- oder das Fenster ablaeuft.

    Liefert immer ein Diagnose-Dict (`found`, `waited`, `polls`), nie eine
    Ausnahme: ein Layout ohne Studies ist legitim, das Ablaufen des Fensters
    also kein Fehlschlag, sondern eine Aussage. Der Aufrufer entscheidet.
    """
    sleeper = sleep or asyncio.sleep
    waited = 0.0
    polls = 0

    while True:
        polls += 1
        try:
            snapshot = await client.evaluate(STATE_EXPRESSION) or {}
        except CdpError:
            # Der Renderer ist waehrend des Aufbaus zeitweise nicht ansprechbar
            # -- das ist genau der Zustand, auf den hier gewartet wird.
            snapshot = {}
        studies = snapshot.get("studies") or []
        if any(study.get("visible") for study in studies):
            return {"found": True, "waited": round(waited, 2), "polls": polls}
        if waited >= timeout:
            return {"found": False, "waited": round(waited, 2), "polls": polls}
        await sleeper(interval)
        waited += interval
