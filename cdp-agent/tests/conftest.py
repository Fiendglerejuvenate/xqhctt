# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Gemeinsame Test-Hilfen: Pfad-Bootstrap, Fixture-Loader, Fake-WebSocket."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Callable, Optional

import pytest

# Aktiviert die `pytester`-Fixture: der Rot-Nachweis
# der Zustandsschutz-Fixture braucht eine echte, aber isolierte Pytest-Session,
# damit ein absichtlich fehlschlagender Test die aeussere Suite nicht rot faerbt.
pytest_plugins = ["pytester"]

AGENT_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"

if str(AGENT_ROOT) not in sys.path:
    sys.path.append(str(AGENT_ROOT))

# Live-Zustandsschutz: der Import macht die Fixture ueber
# `conftest.py` fuer jede Testdatei sichtbar, ohne die Logik hier zu
# duplizieren -- Definition bleibt in `chart_state_guard.py`.
from alert_state_guard import protected_test_alerts  # noqa: E402,F401
from chart_state_guard import protected_chart_state  # noqa: E402,F401
from watchlist_state_guard import active_dev_watchlist, protected_test_watchlist  # noqa: E402,F401

# Live-Lauf-Schloss (Nachtrag 24.07.2026, Kern in
# `cdp/run_lock.py` -- s. dortiger Modulkopf): Logik bleibt in
# `live_run_lock.py`/`cdp/run_lock.py`, hier nur die beiden Hooks, die sie an
# die Session haengen.
import live_run_lock  # noqa: E402
from config import apply_target_argument  # noqa: E402


def pytest_collection_finish(session: pytest.Session) -> None:
    """Belegt das Lauf-Schloss VOR dem ersten Testkoerper -- rein
    kollektionszeitig, ohne jeden CDP-Kontakt --, sobald mindestens ein
    ausgewaehlter Test den `live`-Marker traegt. Ein normaler Lauf
    (`addopts = -m "not live"`) selektiert nie einen `live`-Test und bleibt
    unberuehrt."""
    if not any(item.get_closest_marker("live") for item in session.items):
        return
    # Live-Tests laufen immer gegen den Entwicklungssatz der .env -- auch wenn
    # die Prozess-Umgebung einen anderen Satz waehlt. Der produktive Browser
    # ist nie Testkulisse.
    apply_target_argument("dev")
    session.config._tv_mcp_live_lock_held = live_run_lock.acquire_or_exit()


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Gibt das Schloss frei, wenn diese Session es belegt hat -- laeuft
    auch bei einem fehlgeschlagenen Testlauf (kein Absturz/Kill), s.
    `live_run_lock.py` fuer den Verwaisungsschutz bei einem echten Absturz."""
    if getattr(session.config, "_tv_mcp_live_lock_held", False):
        live_run_lock.release_if_own()


def load_fixture(name: str) -> Any:
    """Laedt eine gespeicherte CDP-/HTTP-Antwort aus tests/fixtures/."""
    return json.loads((FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def fixture_loader() -> Callable[[str], Any]:
    return load_fixture


class _Stop:
    """Sentinel: sauberes Ende des Nachrichtenstroms."""


class _Drop:
    """Sentinel: Verbindungsabbruch mitten im Betrieb."""


class FakeWebSocket:
    """Minimale Gegenstelle mit derselben Oberflaeche wie eine websockets-Verbindung."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False
        self._queue: asyncio.Queue = asyncio.Queue()

    async def send(self, payload: str) -> None:
        if self.closed:
            raise ConnectionError("Verbindung ist zu")
        self.sent.append(payload)

    async def close(self) -> None:
        if not self.closed:
            self.closed = True
            await self._queue.put(_Stop)

    async def push(self, message: dict) -> None:
        """Stellt eine CDP-Antwort in den Empfangsstrom."""
        await self._queue.put(json.dumps(message))

    async def drop(self) -> None:
        """Simuliert einen Abbruch — der Lesevorgang scheitert mit einem Fehler."""
        self.closed = True
        await self._queue.put(_Drop)

    def requests(self) -> list[dict]:
        return [json.loads(payload) for payload in self.sent]

    def __aiter__(self) -> "FakeWebSocket":
        return self

    async def __anext__(self) -> str:
        item = await self._queue.get()
        if item is _Stop:
            raise StopAsyncIteration
        if item is _Drop:
            raise ConnectionError("Gegenstelle hat die Verbindung getrennt")
        return item


def connector_for(*sockets: FakeWebSocket) -> Callable[[str], Any]:
    """Connector, der die uebergebenen Sockets der Reihe nach herausgibt."""
    remaining = list(sockets)

    async def connect(_ws_url: str) -> FakeWebSocket:
        if not remaining:
            raise ConnectionError("keine weitere Verbindung vorgesehen")
        return remaining.pop(0)

    return connect


async def wait_until(
    condition: Callable[[], bool], *, timeout: float = 2.0, interval: float = 0.005
) -> None:
    """Wartet, bis die Bedingung eintritt — statt fester Schlafzeiten im Test."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("Bedingung trat nicht rechtzeitig ein")
        await asyncio.sleep(interval)


class RecordingSleep:
    """Ersetzt asyncio.sleep und merkt sich die angeforderten Pausen."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class FakeProcess:
    """Prozess-Attrappe fuer den Launcher: nur `poll()` wird gebraucht."""

    def __init__(self, exit_code: Optional[int] = None) -> None:
        self._exit_code = exit_code

    def poll(self) -> Optional[int]:
        return self._exit_code

    def die(self, exit_code: int = 1) -> None:
        """Simuliert, dass sich der Prozess beendet — z. B. SingletonLock-Fall."""
        self._exit_code = exit_code


class ScriptedClient:
    """Client-Attrappe fuer die Chart-Tool-Gruppe: liefert vorab
    festgelegte `evaluate()`-Antworten der Reihe nach, eine je Aufruf.

    Anders als `FakeClient` (eine feste Antwort fuer jeden Aufruf) brauchen die
    Chart-Tools mehrere `evaluate()`-Aufrufe pro Tool-Ausfuehrung (schreiben,
    dann ueber `chart_get_state.js` zurücklesen) mit UNTERSCHIEDLICHEN
    Antworten -- diese Attrappe spult eine Liste ab, wie `DispatchClient` in
    `test_ensure_ready.py` es inhaltsbasiert tut, hier aber reihenfolgebasiert
    (die Tools rufen ihre Bausteine immer in derselben, bekannten Reihenfolge)."""

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self.expressions: list[str] = []
        self.calls: list[tuple[str, Optional[dict]]] = []

    async def evaluate(self, expression: str, **_kwargs):
        self.expressions.append(expression)
        if not self._responses:
            raise AssertionError(f"ScriptedClient: keine Antwort mehr vorbereitet fuer {expression!r}")
        return self._responses.pop(0)

    async def call(self, method: str, params: Optional[dict] = None, **_kwargs) -> dict:
        """Nimmt echte CDP-Domain-Aufrufe entgegen (`cdp.keyboard`
        ruft `Input.dispatchKeyEvent` direkt auf `call()`, nicht ueber
        `evaluate()`) -- nur mitgeschrieben, kein Antwort-Skript noetig, da
        `press_escape()` den Rueckgabewert nicht auswertet."""
        self.calls.append((method, params))
        return {}


class FakeClient:
    """CDP-Client-Ersatz fuer die Health-Check-Tests."""

    def __init__(
        self,
        *,
        call_result: Optional[dict] = None,
        evaluate_result: Any = None,
        error: Optional[BaseException] = None,
    ) -> None:
        self.call_result = call_result or {}
        self.evaluate_result = evaluate_result
        self.error = error
        self.expressions: list[str] = []

    async def call(self, _method: str, _params: Optional[dict] = None, **_kwargs) -> dict:
        if self.error:
            raise self.error
        return self.call_result

    async def evaluate(self, expression: str, **_kwargs) -> Any:
        self.expressions.append(expression)
        if self.error:
            raise self.error
        return self.evaluate_result
