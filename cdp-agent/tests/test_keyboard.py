# free signals: https://194-242-56-10.sslip.io/m/gh
"""Mock-Tests für `cdp.keyboard`: Befehlstaste nach Browser-Plattform
(Cmd auf macOS, sonst Ctrl) und plattformneutrales Markieren.

Ob TradingView auf macOS ein per CDP gesendetes Cmd+S wirklich als
Speichern annimmt, belegt nur ein Live-Aufruf auf einem Mac -- hier wird
allein geprüft, welcher Modifier gesendet wird."""

from __future__ import annotations

import asyncio
from typing import Optional

from cdp import keyboard


class _PlatformClient:
    """Antwortet auf die Plattform-Abfrage mit `is_mac`, schreibt alle Aufrufe mit."""

    def __init__(self, is_mac: Optional[bool]) -> None:
        self._is_mac = is_mac
        self.calls: list[tuple[str, Optional[dict]]] = []

    async def call(self, method: str, params: Optional[dict] = None, **_kwargs) -> dict:
        self.calls.append((method, params))
        if method == "Runtime.evaluate" and self._is_mac is not None:
            return {"result": {"value": self._is_mac}}
        return {}

    def key_downs(self) -> list[dict]:
        return [p for m, p in self.calls if m == "Input.dispatchKeyEvent" and p["type"] == "keyDown"]


def test_save_shortcut_sendet_cmd_auf_macos() -> None:
    client = _PlatformClient(is_mac=True)
    asyncio.run(keyboard.press_save_shortcut(client))
    assert client.key_downs() == [{"type": "keyDown", "modifiers": 4, **keyboard._S_KEY}]


def test_save_shortcut_sendet_ctrl_ausserhalb_macos() -> None:
    client = _PlatformClient(is_mac=False)
    asyncio.run(keyboard.press_save_shortcut(client))
    assert client.key_downs() == [{"type": "keyDown", "modifiers": 2, **keyboard._S_KEY}]


def test_save_shortcut_bleibt_bei_ctrl_ohne_lesbare_antwort() -> None:
    client = _PlatformClient(is_mac=None)
    asyncio.run(keyboard.press_save_shortcut(client))
    assert client.key_downs()[0]["modifiers"] == 2


def test_select_focused_field_markiert_per_dom_ohne_tastendruck() -> None:
    client = _PlatformClient(is_mac=True)
    asyncio.run(keyboard.select_focused_field(client))
    assert [m for m, _ in client.calls] == ["Runtime.evaluate"]
    assert "select()" in client.calls[0][1]["expression"]
