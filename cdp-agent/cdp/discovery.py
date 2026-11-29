# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""HTTP-Seite des Debug-Ports: `/json/version` und `/json/list`.

Der reine Port- und Verbindungscheck kommt ohne CDP-Handshake aus —
erst wer JavaScript ausfuehren will, braucht den WebSocket-Client.
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from typing import Any

from .errors import CdpConnectionError

DEFAULT_HTTP_TIMEOUT = 3.0

# Der Debug-Port lauscht ausschliesslich auf localhost — nie ins Netz.
DEBUG_HOST = "127.0.0.1"


def _get_json(url: str, timeout: float) -> Any:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except (urllib.error.URLError, OSError) as exc:
        raise CdpConnectionError(f"{url} nicht erreichbar: {exc}") from exc
    try:
        return json.loads(payload)
    except ValueError as exc:
        raise CdpConnectionError(f"{url} lieferte kein JSON: {exc}") from exc


async def fetch_version(port: int, *, timeout: float = DEFAULT_HTTP_TIMEOUT) -> dict:
    """`/json/version` — Browser-Kennung und `webSocketDebuggerUrl` des Browsers."""
    url = f"http://{DEBUG_HOST}:{port}/json/version"
    return await asyncio.to_thread(_get_json, url, timeout)


async def fetch_targets(port: int, *, timeout: float = DEFAULT_HTTP_TIMEOUT) -> list[dict]:
    """`/json/list` — alle offenen Targets (Tabs, Worker, Erweiterungen)."""
    url = f"http://{DEBUG_HOST}:{port}/json/list"
    targets = await asyncio.to_thread(_get_json, url, timeout)
    if not isinstance(targets, list):
        raise CdpConnectionError(f"{url} lieferte keine Liste")
    return targets


def find_page_targets(targets: list[dict], url_fragment: str) -> list[dict]:
    """Filtert Seiten-Targets, deren URL das Fragment enthaelt."""
    fragment = url_fragment.lower()
    return [
        target
        for target in targets
        if target.get("type") == "page" and fragment in (target.get("url") or "").lower()
    ]
