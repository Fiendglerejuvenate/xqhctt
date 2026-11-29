"""Aktives CDP-Ziel: welcher Tab die Folge-Tools ansteuert.

Der CDP-Client haelt eine Verbindung zu genau EINEM Target (`reconnectTo(targetId)`
im Altcode). Ein neuer Tab ist ein neues Target -- ohne bewussten Wechsel
arbeiten alle Folge-Tools (`chart_set_symbol` & Co.) stumm im alten
Tab weiter. Dieses Modul haelt die eine Information nach, die dafuer noetig ist:
die Target-ID des Tabs, den `tab_set_active_for_tools`/`tab_open_new_and_activate`/`layout_new_and_activate` zuletzt gewaehlt
haben. `tools/chart_common.py::pick_active_chart()` liest sie.

Bewusst ein einzelner Modul-globaler Zustand, kein Objekt, keine Session-ID
(Simplicity First): es gibt genau EINEN CDP-Client-Prozess und genau EINE
aktive Zielwahl, wie beim Bestand (`cdp/connection.py::_clients`).
"""

from __future__ import annotations

from typing import Optional

_active_target_id: Optional[str] = None


def get_active_target_id() -> Optional[str]:
    """Liefert die Target-ID des zuletzt gewaehlten Tabs, oder `None` (Vorgabe:
    Bestandsverhalten -- der erste gefundene Chart-Tab, s. `chart_common.py`)."""
    return _active_target_id


def set_active_target_id(target_id: Optional[str]) -> None:
    """Setzt die aktive Zielwahl -- `tab_set_active_for_tools`, `tab_open_new_and_activate`, `layout_new_and_activate`."""
    global _active_target_id
    _active_target_id = target_id


def clear_active_target_id() -> None:
    """Setzt auf Bestandsverhalten zurueck -- `tab_close` auf das aktive Ziel,
    oder wenn ein zuvor gewaehltes Ziel nicht mehr existiert."""
    set_active_target_id(None)
