"""Pytest-Einstieg fuer das Cross-Prozess-Chart-Zustands-Schloss.

Die eigentliche Sperrlogik liegt in `cdp/run_lock.py` --
CLI und MCP muessen sie ueber `cdp/connection.get_client()` genauso sehen wie
diese Live-Testsuite, und ein Kern-Modul unter `cdp/` darf nicht von `pytest`
abhaengen. Diese Datei bleibt nur noch der duenne, pytest-spezifische
Einstieg, den `tests/conftest.py` in `pytest_collection_finish`/
`pytest_sessionfinish` einhaengt: `pytest.exit()` statt eine Ausnahme, weil
eine Live-Test-Session selbst keinen Aufrufer hat, der eine Ausnahme sinnvoll
auffangen koennte.
"""

from __future__ import annotations

import pytest

from cdp import run_lock
from cdp.run_lock import RunLockHeld

__all__ = ["acquire_or_exit", "release_if_own"]


def acquire_or_exit() -> bool:
    """Belegt das Schloss exklusiv fuer diese Session. Haelt es bereits ein
    anderer Prozess, bricht die gesamte Session sofort per `pytest.exit()`
    mit lesbarer Begruendung ab, statt den Chart-Zustand unbemerkt zu
    ueberlagern. Gibt True zurueck, wenn diese Session das Schloss danach
    haelt."""
    try:
        run_lock.acquire()
    except RunLockHeld as exc:
        pytest.exit(str(exc), returncode=1)
        return False  # unerreichbar: pytest.exit() wirft SystemExit/Exit
    return True


def release_if_own() -> None:
    """Gibt das Schloss frei, wenn diese Session es haelt -- s.
    `cdp.run_lock.release()`."""
    run_lock.release()
