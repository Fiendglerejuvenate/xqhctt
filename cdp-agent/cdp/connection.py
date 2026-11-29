# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Connection-Singleton: je Target-URL genau ein Client, mit Liveness-Ping.

Ein toter Client wird nicht weitergereicht — der Ping vor der Rueckgabe ist die
Stelle, an der ein abgebrochener Socket auffliegt und der Reconnect anlaeuft.

**`get_client()` nimmt das Cross-Prozess-Chart-Zustands-Schloss** (`run_lock`):
dies ist die eine Stelle, an der ueberhaupt eine echte
CDP-Verbindung entsteht, egal ob CLI, MCP oder ein Live-Test sie ausloeste —
ein hier genommenes Schloss sieht deshalb jeder echte Zugriff, ohne dass beide
Huellen es separat pruefen muessten. Haelt ein anderer Prozess das Schloss
(typischerweise eine laufende `-m live`-Session), bricht der Aufruf mit
`run_lock.RunLockHeld` ab, statt den Chart-Zustand unbemerkt zu ueberlagern —
`tools/registry_adapters.py` faengt das fuer beide Huellen zu einem
regulaeren `chart_locked`-Ergebnis ab. Die Mock-Suite ersetzt `get_client()`
selbst durch eine Attrappe (s. `cdp/run_lock.py`-Modulkopf) und bleibt davon
unberuehrt.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from . import run_lock
from .client import BROWSER_PING, CdpClient

_clients: dict[str, CdpClient] = {}
_registry_lock = asyncio.Lock()


async def get_client(
    ws_url: str,
    *,
    ping: tuple[str, Optional[dict]] = BROWSER_PING,
    **client_options,
) -> CdpClient:
    """Liefert den verbundenen Client zu `ws_url` — vorhandenen oder neuen.

    Wirft `run_lock.RunLockHeld`, wenn ein anderer Prozess das
    Chart-Zustands-Schloss gerade haelt.
    """
    run_lock.acquire()
    try:
        async with _registry_lock:
            client = _clients.get(ws_url)
            if client is None:
                client = CdpClient(ws_url, ping=ping, **client_options)
                _clients[ws_url] = client
            elif client.connected and not await client.ping():
                await client.close()
            await client.connect()
            return client
    finally:
        run_lock.release()


async def close_all() -> None:
    """Schliesst alle Verbindungen — fuer Programmende und Tests."""
    async with _registry_lock:
        clients = list(_clients.values())
        _clients.clear()
    for client in clients:
        await client.close()
