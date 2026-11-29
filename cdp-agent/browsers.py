# free signals: https://194-242-56-10.sslip.io/m/gh
"""Katalog bekannter Chromium-Browser und die Auto-Erkennung (Stufe 4).

Der Browser ist austauschbar: jeder Chromium spricht CDP ab Werk (an Brave
gemessen). Dieser Katalog ist deshalb Konfiguration, keine Architektur — er
darf wachsen, ohne dass sonst etwas angefasst wird.

Die Erkennung ist reines Pfad-Absuchen und damit voll mockbar: sowohl die
Umgebung als auch die Existenzpruefung werden hereingereicht.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional

# Die Installationswurzeln, unter denen Windows Browser ablegt. Reihenfolge
# entscheidet, welcher Fund bei mehreren Kopien desselben Browsers gewinnt.
PROGRAM_ROOTS = ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")

# Schluessel -> (Prozessname, Pfad unterhalb einer Installationswurzel).
BROWSER_CATALOG: dict[str, tuple[str, str]] = {
    "chrome": ("chrome.exe", r"Google\Chrome\Application\chrome.exe"),
    "brave": ("brave.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
    "edge": ("msedge.exe", r"Microsoft\Edge\Application\msedge.exe"),
    "vivaldi": ("vivaldi.exe", r"Vivaldi\Application\vivaldi.exe"),
}

BROWSER_KEYS = tuple(BROWSER_CATALOG)


@dataclass(frozen=True)
class DetectedBrowser:
    """Ein auf der Maschine gefundener Browser."""

    key: str
    path: str

    @property
    def process_name(self) -> str:
        return BROWSER_CATALOG[self.key][0]


def _default_exists(path: str) -> bool:
    return Path(path).is_file()


def process_name_for_path(path: str) -> str:
    """Der Windows-Prozessname zu einem `.exe`-Pfad — der Dateiname, kleingeschrieben.

    Bewusst von Hand am Trenner zerlegt statt ueber `os.path`: der Pfad ist ein
    Windows-Pfad, auch wenn dieses Modul beim Testen unter Linux laeuft.
    """
    return path.replace("/", "\\").rsplit("\\", 1)[-1].lower()


def looks_like_path(value: str) -> bool:
    """Unterscheidet einen Katalog-Schluessel von einer Pfadangabe."""
    return value.lower().endswith(".exe") or "\\" in value or "/" in value


def candidate_paths(env: Optional[Mapping[str, str]] = None) -> list[tuple[str, str]]:
    """Alle zu pruefenden (Schluessel, Pfad)-Paare — Katalog mal Installationswurzeln."""
    source = os.environ if env is None else env
    candidates = []
    for key, (_process_name, relative) in BROWSER_CATALOG.items():
        for root_variable in PROGRAM_ROOTS:
            root = (source.get(root_variable) or "").strip()
            if root:
                candidates.append((key, f"{root.rstrip(chr(92))}\\{relative}"))
    return candidates


def detect_browsers(
    env: Optional[Mapping[str, str]] = None,
    exists: Optional[Callable[[str], bool]] = None,
) -> list[DetectedBrowser]:
    """Sucht die bekannten Installationspfade ab; je Browser hoechstens ein Fund."""
    check = exists or _default_exists
    found: dict[str, DetectedBrowser] = {}
    for key, path in candidate_paths(env):
        if key not in found and check(path):
            found[key] = DetectedBrowser(key=key, path=path)
    return [found[key] for key in BROWSER_CATALOG if key in found]


def detect_path_for_key(
    key: str,
    env: Optional[Mapping[str, str]] = None,
    exists: Optional[Callable[[str], bool]] = None,
) -> Optional[str]:
    """Sucht den Installationspfad zu einem bekannten Schluessel, falls vorhanden."""
    check = exists or _default_exists
    for candidate_key, path in candidate_paths(env):
        if candidate_key == key and check(path):
            return path
    return None
