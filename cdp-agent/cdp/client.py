# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""CDP-Client: WebSocket, id<->response-Matching, Reconnect/Backoff.

Roher `websockets`-Client statt Playwright — entschieden und gemessen.
Der Reconnect haengt am Protokoll: bei CDP genuegt ein erneutes Verbinden an
dieselbe Target-URL (dreimal hintereinander gemessen), unter WebDriver BiDi
waere dasselbe nicht moeglich. Deshalb ist er hier ausgeschrieben und nicht
hinter eine Abstraktion geschoben.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Optional

import websockets

from .errors import (
    CdpConnectionError,
    CdpEvaluationError,
    CdpProtocolError,
    CdpTimeoutError,
)
from .retry import RetryPolicy

logger = logging.getLogger(__name__)

DEFAULT_RESPONSE_TIMEOUT = 10.0
DEFAULT_PING_TIMEOUT = 2.0

# CDP-Antworten sprengen den 1-MiB-Standarddeckel von `websockets` (Bar-Reihen,
# Pine-Quelltexte). Der Deckel bleibt, nur hoeher.
MAX_MESSAGE_BYTES = 32 * 1024 * 1024

# Liveness-Ping. Der Browser-Endpunkt kennt die Runtime-Domain nicht, ein
# Page-Target nicht die Browser-Domain — deshalb ist der Ping je Client-Art
# ein anderer und wird beim Erzeugen mitgegeben.
BROWSER_PING = ("Browser.getVersion", None)
PAGE_PING = ("Runtime.evaluate", {"expression": "1", "returnByValue": True})


class _Disconnected(CdpConnectionError):
    """Intern: die Verbindung brach *waehrend* einer laufenden Anfrage weg.

    Nur dieser Fall ist wiederholbar. Ein von vornherein gescheiterter
    Verbindungsaufbau hat seine Versuche in `_connect_locked` bereits verbraucht
    und darf die ganze Backoff-Kette nicht ein zweites Mal durchlaufen.
    """


class CdpClient:
    """Eine WebSocket-Verbindung zu genau einem CDP-Target."""

    def __init__(
        self,
        ws_url: str,
        *,
        ping: tuple[str, Optional[dict]] = BROWSER_PING,
        connector: Optional[Callable[[str], Awaitable[Any]]] = None,
        retry: Optional[RetryPolicy] = None,
        response_timeout: float = DEFAULT_RESPONSE_TIMEOUT,
        sleep: Optional[Callable[[float], Awaitable[None]]] = None,
    ) -> None:
        self.ws_url = ws_url
        self._ping = ping
        self._connector = connector or self._default_connector
        self._retry = retry or RetryPolicy()
        self._response_timeout = response_timeout
        self._sleep = sleep or asyncio.sleep
        self._ws: Any = None
        self._reader: Optional[asyncio.Task] = None
        self._pending: dict[int, asyncio.Future] = {}
        self._next_id = 0
        self._connect_lock = asyncio.Lock()

    @staticmethod
    async def _default_connector(ws_url: str) -> Any:
        return await websockets.connect(ws_url, max_size=MAX_MESSAGE_BYTES)

    @property
    def connected(self) -> bool:
        return self._ws is not None

    # -- Verbindung ---------------------------------------------------------

    async def connect(self) -> None:
        """Baut die Verbindung auf; bereits verbunden ist ein No-op."""
        async with self._connect_lock:
            await self._connect_locked()

    async def _connect_locked(self) -> None:
        if self._ws is not None:
            return
        last_error: Optional[BaseException] = None
        delays = self._retry.delays()
        for attempt in range(self._retry.attempts):
            try:
                websocket = await self._connector(self.ws_url)
            except Exception as exc:  # jede Transportstoerung ist ein Fehlversuch
                last_error = exc
                logger.debug("CDP-Verbindungsversuch %d gescheitert: %s", attempt + 1, exc)
                if attempt < len(delays):
                    await self._sleep(delays[attempt])
                continue
            self._ws = websocket
            self._reader = asyncio.create_task(self._read_loop(websocket))
            return
        raise CdpConnectionError(
            f"Keine CDP-Verbindung zu {self.ws_url} nach {self._retry.attempts} "
            f"Versuchen: {last_error}"
        )

    async def close(self) -> None:
        """Schliesst die Verbindung und weckt alle wartenden Anfragen."""
        websocket, self._ws = self._ws, None
        reader, self._reader = self._reader, None
        if reader is not None:
            reader.cancel()
        if websocket is not None:
            try:
                await websocket.close()
            except Exception as exc:
                logger.debug("Fehler beim Schliessen der CDP-Verbindung: %s", exc)
        self._fail_pending(CdpConnectionError("Verbindung wurde geschlossen"))

    # -- Empfang ------------------------------------------------------------

    async def _read_loop(self, websocket: Any) -> None:
        reason: Optional[BaseException] = None
        try:
            async for raw in websocket:
                self._dispatch(raw)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            reason = exc
        finally:
            if self._ws is websocket:
                self._ws = None
                self._reader = None
                self._fail_pending(
                    _Disconnected(f"CDP-Verbindung abgebrochen: {reason or 'Gegenstelle zu'}")
                )

    def _dispatch(self, raw: Any) -> None:
        try:
            message = json.loads(raw)
        except (TypeError, ValueError) as exc:
            logger.warning("Unlesbare CDP-Nachricht verworfen: %s", exc)
            return
        message_id = message.get("id")
        if message_id is None:
            # Ereignis ohne id — Phase 1 abonniert keine Domains.
            logger.debug("CDP-Ereignis ignoriert: %s", message.get("method"))
            return
        future = self._pending.pop(message_id, None)
        if future is None:
            logger.debug("Antwort ohne wartende Anfrage (id=%s)", message_id)
            return
        if not future.done():
            future.set_result(message)

    def _fail_pending(self, error: BaseException) -> None:
        pending, self._pending = self._pending, {}
        for future in pending.values():
            if not future.done():
                future.set_exception(error)

    # -- Anfragen -----------------------------------------------------------

    async def call(
        self,
        method: str,
        params: Optional[dict] = None,
        *,
        timeout: Optional[float] = None,
        retry_on_disconnect: bool = True,
    ) -> dict:
        """Sendet einen CDP-Befehl und liefert dessen `result`.

        Bricht die Verbindung waehrend des Wartens ab, wird einmal neu verbunden
        und der Befehl wiederholt. Fuer Befehle mit Nebenwirkungen ist das
        `retry_on_disconnect=False` wert — sonst kann eine Aktion doppelt landen.
        """
        attempts = 2 if retry_on_disconnect else 1
        for attempt in range(attempts):
            try:
                return await self._call_once(method, params, timeout)
            except _Disconnected:
                if attempt + 1 >= attempts:
                    raise
                logger.info("CDP-Verbindung weg, neuer Versuch fuer %s", method)
        raise AssertionError("unerreichbar")

    async def _call_once(
        self, method: str, params: Optional[dict], timeout: Optional[float]
    ) -> dict:
        await self._ensure_connected()
        websocket = self._ws
        if websocket is None:
            raise _Disconnected("Verbindung war nach dem Aufbau bereits wieder weg")

        self._next_id += 1
        request_id = self._next_id
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        payload = json.dumps({"id": request_id, "method": method, "params": params or {}})
        try:
            await websocket.send(payload)
            message = await asyncio.wait_for(future, timeout or self._response_timeout)
        except asyncio.TimeoutError as exc:
            raise CdpTimeoutError(f"Keine Antwort auf {method} (id={request_id})") from exc
        except CdpConnectionError:
            raise
        except Exception as exc:
            raise _Disconnected(f"Senden von {method} gescheitert: {exc}") from exc
        finally:
            self._pending.pop(request_id, None)

        error = message.get("error")
        if error is not None:
            raise CdpProtocolError(
                f"{method}: {error.get('message', error)} (Code {error.get('code')})"
            )
        return message.get("result", {})

    async def _ensure_connected(self) -> None:
        if self._ws is None:
            await self.connect()

    # -- Bequemlichkeit -----------------------------------------------------

    async def evaluate(
        self,
        expression: str,
        *,
        await_promise: bool = False,
        timeout: Optional[float] = None,
    ) -> Any:
        """Fuehrt JavaScript in der Seite aus und liefert den Wert zurueck.

        Parameter gehoeren vorher durch `sanitize.safe_string` bzw.
        `sanitize.require_finite` — dieser Aufruf nimmt nur den fertigen Ausdruck.
        """
        result = await self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
            timeout=timeout,
        )
        details = result.get("exceptionDetails")
        if details:
            text = details.get("exception", {}).get("description") or details.get("text")
            raise CdpEvaluationError(f"JS-Ausnahme in der Seite: {text}")
        return result.get("result", {}).get("value")

    async def ping(self, *, timeout: float = DEFAULT_PING_TIMEOUT) -> bool:
        """Liveness-Pruefung — meldet nur, ob die Gegenstelle noch antwortet."""
        method, params = self._ping
        try:
            await self.call(method, params, timeout=timeout, retry_on_disconnect=False)
        except Exception as exc:
            logger.debug("Liveness-Ping gescheitert: %s", exc)
            return False
        return True
