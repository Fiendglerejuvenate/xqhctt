# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Reconnect-Politik: 5 Versuche, Basis 500 ms, Deckel 30 s (Altcode-Vorlage)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    """Wie oft und mit welchen Pausen ein Verbindungsaufbau wiederholt wird."""

    attempts: int = 5
    base_seconds: float = 0.5
    cap_seconds: float = 30.0

    def delays(self) -> list[float]:
        """Die Pausen *zwischen* den Versuchen — bei n Versuchen also n-1 Werte."""
        if self.attempts < 2:
            return []
        return [
            min(self.cap_seconds, self.base_seconds * (2**index))
            for index in range(self.attempts - 1)
        ]
