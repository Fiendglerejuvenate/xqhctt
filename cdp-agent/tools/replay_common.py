# free signals: https://194-242-56-10.sslip.io/m/gh
"""Gemeinsame Umrechnung für die Tool-Gruppe Replay: Datum rein, Datum raus.

Die Gruppe hat eine Eigenheit, die genau einmal an einer Stelle behandelt
gehört (gemessen am 03.08.2026 auf dem Testlayout): **TradingView nimmt und
liefert unterschiedliche Zeiteinheiten.** `selectDate()` erwartet
MILLISEKUNDEN, während alles Gelesene — `currentDate()`,
`getReplaySelectedDate()`, `getReplayDepth()` — in SEKUNDEN zurückkommt.

Nach außen tragen die Tools weder das eine noch das andere: sie nehmen und
liefern ISO-8601. Der Aufrufer soll nicht mit Epochen rechnen müssen, und die
Verwechslungsgefahr Sekunden/Millisekunden bleibt in diesem Modul.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


class DateParseError(ValueError):
    """Ein Datumstext, den `parse_date_to_ms` nicht lesen konnte."""


def parse_date_to_ms(text: str) -> float:
    """ISO-8601-Text -> Zeitpunkt in Millisekunden (UTC).

    Ohne Zeitzonenangabe wird UTC angenommen — dieselbe Bezugszeit, in der
    TradingView seine Bar-Zeitstempel führt. Eine lokale Auslegung würde den
    Startpunkt je nach Rechner um Stunden verschieben, ohne dass es am
    Ergebnis sichtbar wäre.
    """
    if not isinstance(text, str) or not text.strip():
        raise DateParseError("Datum ist Pflicht (nicht-leerer Text)")
    try:
        parsed = datetime.fromisoformat(text.strip())
    except ValueError as exc:
        raise DateParseError(
            f"'{text}' ist kein ISO-8601-Datum (erwartet z. B. '2025-01-06' "
            f"oder '2025-01-06T14:30:00Z')"
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp() * 1000.0


def iso_from_epoch(seconds: Optional[float]) -> Optional[str]:
    """Sekunden-Epoche -> ISO-8601 in UTC. `None` bleibt `None`."""
    if seconds is None or isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError):
        return None


# Die Zustandszahl aus `chart.replayStatus()`, gemessen am 03.08.2026:
# 0 vor dem Start, 2 während des selbständigen Laufs, 3 im pausierten Replay.
# Ein unbekannter Wert wird durchgereicht statt geraten -- er ist eine
# Beobachtung, keine Fehlbedienung.
STATUS_TEXTS = {0: "aus", 2: "laeuft", 3: "pausiert"}


def status_text(code: Optional[int]) -> Optional[str]:
    """Benennt die Zustandszahl, soweit sie gemessen ist."""
    if code is None:
        return None
    return STATUS_TEXTS.get(code, f"unbekannt ({code})")
