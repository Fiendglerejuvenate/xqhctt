"""Erfolgsprüfung für Anlegen und Löschen von Alarmen -- gegen den SERVER,
das Panel nur als Rückfall.

**Warum nicht allein das Panel:** die Alarm-Collection des Panels kann
veralten (gemessen 24.09.2026: Panel drei Alarme, Server keinen, erst ein
Neuladen glich es an). Ein Löschen wurde dann als `delete_failed` gemeldet,
obwohl der Server den Alarm gar nicht mehr führte. Maßgeblich ist deshalb die
Serverliste (`cdp/js/alert_server_list.js`). Ist sie nicht lesbar, urteilt das
Panel wie bisher -- mit Warnung, damit der schwächere Nachweis sichtbar bleibt.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from .alert_read import _read_alerts_collection

SERVER_LIST_EXPRESSION = load_js("alert_server_list")

STALE_PANEL_WARNING = (
    "Das Alarm-Panel weicht vom Server ab und zeigt einen veralteten Stand -- "
    "maßgeblich ist der Server. Ein Neuladen der Seite gleicht das Panel an."
)
PANEL_ONLY_WARNING = "Serverliste nicht lesbar -- Erfolg nur am Alarm-Panel geprüft, das veralten kann."


async def read_server_alert_ids(client) -> Optional[set]:
    """Kennungen aller Alarme, die der Server führt; `None`, wenn nicht lesbar."""
    result = await client.evaluate(SERVER_LIST_EXPRESSION, await_promise=True)
    if isinstance(result, dict) and result.get("ok"):
        return set(result.get("alert_ids", []))
    return None


def _panel_ids(panel: Optional[list]) -> Optional[set]:
    return None if panel is None else {a.get("alertId") for a in panel}


async def _await_panel(client, panel: Optional[set], agrees, remaining: int, interval: float, sleeper) -> Optional[set]:
    """Gibt dem Panel die restlichen Runden, um dem Server nachzuziehen --
    es hinkt gemessen rund eine Sekunde hinterher (24.09.2026), ohne dieses
    Nachwarten meldete jeder Erfolg fälschlich ein veraltetes Panel."""
    for _ in range(remaining):
        if panel is not None and agrees(panel):
            break
        await sleeper(interval)
        panel = _panel_ids(await _read_alerts_collection(client))
    return panel


async def poll_created(
    client,
    panel_before: set,
    server_before: Optional[set],
    *,
    attempts: int,
    interval: float,
    sleeper: Callable[[float], Awaitable[None]],
) -> dict:
    """Pollt, bis ein neuer Alarm auftaucht. Liefert `new_ids`, `readable`
    (False: weder Server noch Panel lesbar) und `warnings`."""
    new_ids: set = set()
    panel_after: Optional[set] = None
    server_after: Optional[set] = None
    for attempt in range(attempts):
        panel_after = _panel_ids(await _read_alerts_collection(client))
        server_after = await read_server_alert_ids(client)
        if server_before is not None and server_after is not None:
            new_ids = server_after - server_before
        elif panel_after is not None:
            new_ids = panel_after - panel_before
        if new_ids:
            break
        if attempt + 1 < attempts:
            await sleeper(interval)

    by_server = server_before is not None and server_after is not None
    if by_server and new_ids:
        panel_after = await _await_panel(
            client, panel_after, lambda p: (p - panel_before) == new_ids, attempts - attempt - 1, interval, sleeper
        )
    warnings: list[str] = []
    if not by_server:
        warnings.append(PANEL_ONLY_WARNING)
    elif panel_after is not None and (panel_after - panel_before) != new_ids:
        warnings.append(STALE_PANEL_WARNING)
    return {"new_ids": new_ids, "readable": by_server or panel_after is not None, "warnings": warnings}


async def poll_deleted(
    client,
    alert_id: int,
    *,
    attempts: int,
    interval: float,
    sleeper: Callable[[float], Awaitable[None]],
) -> dict:
    """Pollt, bis der Alarm verschwunden ist. Liefert `gone`, `readable`,
    `after_count` und `warnings`."""
    gone = False
    panel_after: Optional[set] = None
    server_after: Optional[set] = None
    for attempt in range(attempts):
        panel_after = _panel_ids(await _read_alerts_collection(client))
        server_after = await read_server_alert_ids(client)
        reference = server_after if server_after is not None else panel_after
        gone = reference is not None and alert_id not in reference
        if gone:
            break
        if attempt + 1 < attempts:
            await sleeper(interval)

    if server_after is not None and gone:
        panel_after = await _await_panel(
            client, panel_after, lambda p: alert_id not in p, attempts - attempt - 1, interval, sleeper
        )
    reference = server_after if server_after is not None else panel_after
    warnings: list[str] = []
    if server_after is None:
        warnings.append(PANEL_ONLY_WARNING)
    elif gone and panel_after is not None and alert_id in panel_after:
        warnings.append(STALE_PANEL_WARNING)
    return {
        "gone": gone,
        "readable": reference is not None,
        "after_count": None if reference is None else len(reference),
        "warnings": warnings,
    }
