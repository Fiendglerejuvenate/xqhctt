"""Live-Smoke-Test des Launchers gegen einen echten Windows-Browser.

Hier — und nur hier — wird bewiesen, was ein Mock nicht beweisen kann: dass der
konfigurierte Browser tatsaechlich mit Debug-Port und eigenem Profil startet,
dass ein zweiter Start keine zweite Instanz erzeugt, und dass die
SingletonLock-Kollision tatsaechlich als solche erkannt wird statt als
generischer Timeout.

Voraussetzung (von Hand herzustellen):
    - Konfiguration zeigt auf einen echten, installierten Chromium-Browser
      (TV_BROWSER/TV_BROWSER_PROFILE/TV_DEBUG_PORT bzw. CLI-Flags).
    - Der konfigurierte Debug-Port ist zu Beginn des Laufs FREI — sonst meldet
      der erste Test faelschlich "already_running". Alltagsbrowser des Nutzers
      duerfen parallel weiterlaufen (das ist ja gerade der Nachweis).

Nach dem Lauf sind die Browser wieder beendet, die dieser Testlauf selbst
gestartet hat — ein Browser, der schon lief, bleibt unangetastet.
Der Launcher selbst killt weiterhin nichts; das Aufraeumen
gehoert dem Test, nicht dem Produktcode.

Ein normaler Testlauf ueberspringt diese Datei (`addopts = -m "not live"`).
Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_launcher_live_smoke.py
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
import urllib.error
import urllib.request
from typing import Iterator, Optional

import pytest

from cdp import connection, discovery
from config import load_config
from launcher import launch as launch_module
from launcher import system_launch_browser

pytestmark = pytest.mark.live

# Kulanzfrist nach `Browser.close`, bevor der Notnagel (`taskkill`) greift.
GRACEFUL_CLOSE_GRACE_SECONDS = 5.0


async def _graceful_browser_close(port: int) -> None:
    """Erster Versuch: geordnetes Beenden ueber CDP `Browser.close`.

    Gemessen (23.07.2026, Brave 150.1.92.143, Automationsprofil): ein hart per
    `taskkill /F /T` abgeschossener Browser schreibt `profile.exit_type` in der
    `Preferences`-Datei nicht auf "Normal" — beim naechsten Start zeigt
    Chromium die Wiederherstellungs-Blase ("Seiten wiederherstellen? Brave
    wurde nicht richtig beendet"), die per CDP nicht erreichbar ist (sitzt in
    der Browser-Oberflaeche, nicht im Dokument). Ein
    geordnetes `Browser.close` vermeidet das im Regelfall von vornherein und
    beendet zusaetzlich den kompletten Prozessbaum sauber (keine verwaisten
    Renderer, anders als ein rohes `terminate()` auf nur die Hauptt-PID).
    """
    try:
        version = await discovery.fetch_version(port)
        client = await connection.get_client(version["webSocketDebuggerUrl"])
        await client.call("Browser.close", {})
    except Exception:
        pass  # Port schon zu oder Browser antwortet nicht mehr — der Notnagel unten greift


class SpawnCollector:
    """Startet echt und merkt sich die Prozesse, die dieser Testlauf erzeugt hat.

    `system_launch_browser()` nimmt `spawn` genau fuer diese Injektion entgegen. Ueber
    die zurueckgegebene `Popen`-Handle kennt der Test die PIDs der Prozesse, die
    er **selbst** gestartet hat — und nur diese raeumt er danach weg. Ein
    Browser, der schon lief, erreicht diesen Code nie: `system_launch_browser()` kehrt
    im Fall `already_running` zurueck, bevor ueberhaupt gespawnt wird. Deshalb
    wird hier nicht ueber Port oder Prozessnamen gesucht — beides traefe auch
    den fremden Automations-Browser des Nutzers.
    """

    def __init__(self) -> None:
        self.processes: list[subprocess.Popen] = []

    async def cleanup_async(self, port: Optional[int] = None) -> None:
        """Fuer den Aufruf aus einer bereits laufenden Event-Loop heraus --
        `cleanup()` selbst darf dort nicht greifen, weil es intern `asyncio.run()`
        aufruft und das innerhalb einer laufenden Loop mit `RuntimeError` scheitert.

        `port` ist optional, weil ein Prozess, der die SingletonLock-Kollision
        ausgeloest hat, sich schon vor jedem Aufraeumen selbst beendet hat —
        dann gibt es nichts zu schliessen und keinen Port, der dazugehoert.
        """
        alive = [process for process in self.processes if process.poll() is None]
        if alive and port is not None:
            await _graceful_browser_close(port)
            deadline = time.monotonic() + GRACEFUL_CLOSE_GRACE_SECONDS
            while time.monotonic() < deadline and any(p.poll() is None for p in alive):
                await asyncio.sleep(0.2)

        for process in self.processes:
            if process.poll() is not None:
                continue  # hat sich selbst beendet — geordnet oder z. B. SingletonLock-Kollision
            # Notnagel: `Browser.close` hat nicht gegriffen (oder kein Port bekannt).
            # Chromium haengt Kindprozesse an: ohne /T blieben Renderer verwaist
            # zurueck. Das ist Testcode — der Launcher killt weiterhin nichts.
            subprocess.run(
                ["taskkill.exe", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                timeout=15,
                check=False,
            )
        self.processes.clear()

    def cleanup(self, port: Optional[int] = None) -> None:
        """Synchrone Huelle fuer den Aufruf ausserhalb einer laufenden Event-Loop
        (z. B. einer sync-Fixture-Teardown wie `gestartete_browser` unten)."""
        asyncio.run(self.cleanup_async(port))

    def __call__(self, command: list[str]) -> subprocess.Popen:
        process = launch_module._spawn_detached(command)
        self.processes.append(process)
        return process


def _page_target_ids(port: int) -> set[str]:
    """Die offenen Page-Targets des laufenden Browsers; leer, wenn der Port zu ist."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
            targets = json.load(response)
    except (OSError, urllib.error.URLError, ValueError):
        return set()
    return {target["id"] for target in targets if target.get("type") == "page"}


def _close_target(port: int, target_id: str) -> None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/close/{target_id}", timeout=5):
            pass
    except (OSError, urllib.error.URLError):
        pass  # Target schon weg oder Browser inzwischen beendet — beides in Ordnung


@pytest.fixture
def gestartete_browser() -> Iterator[SpawnCollector]:
    """Raeumt beides weg, was ein Live-Test hinterlaesst: Prozesse und Fenster.

    Die Prozessliste allein genuegt nicht. Startet ein Test den Browser mit
    einem Profil, das bereits eine laufende Instanz haelt, dann beendet sich der
    neue Prozess zwar sofort (`profile_locked`) — Chromium reicht die Anfrage
    aber vorher an die laufende Instanz weiter, und die oeffnet dafuer ein
    neues Fenster. Dieses Fenster gehoert zum fremden Prozessbaum, taucht in
    keiner Prozesszaehlung auf und bleibt sonst stehen.
    """
    port = load_config().debug_port
    vorhandene = _page_target_ids(port)
    collector = SpawnCollector()

    yield collector

    # Erst die Fenster (solange der Browser noch lebt), dann die Prozesse.
    for target_id in _page_target_ids(port) - vorhandene:
        _close_target(port, target_id)
    collector.cleanup(port)


def test_live_launch_oeffnet_port_und_health_check_bestaetigt_es(
    gestartete_browser: SpawnCollector,
) -> None:
    """Start sichtbar, danach Port offen und Page-Target da.

    Voraussetzung: der konfigurierte Debug-Port ist zu Beginn frei (Browser
    noch nicht gestartet) — sonst meldet dieser Test "already_running", was fuer
    sich genommen kein Fehler waere, aber den Start-Pfad nicht beweist.
    """

    async def scenario() -> None:
        config = load_config()
        try:
            result = await system_launch_browser(spawn=gestartete_browser)
            assert result["status"] in ("ok", "already_running"), result
            assert result["ok"] is True, result

            # Beleg unabhaengig vom Launcher-Ergebnis selbst: der Port antwortet.
            version = await discovery.fetch_version(config.debug_port)
            assert version.get("webSocketDebuggerUrl")
            targets = await discovery.fetch_targets(config.debug_port)
            assert discovery.find_page_targets(targets, ""), "kein Page-Target vorhanden"
        finally:
            await connection.close_all()

    asyncio.run(scenario())


def test_live_zweiter_start_mit_gleichem_port_meldet_already_running(
    gestartete_browser: SpawnCollector,
) -> None:
    """Zweiter Start startet keine zweite Instanz.

    Voraussetzung: der vorige Test lief bereits (oder der Browser laeuft schon)
    — dieser Test startet bewusst kein neues Fenster.
    """

    async def scenario() -> None:
        try:
            first = await system_launch_browser(spawn=gestartete_browser)
            assert first["ok"] is True, first
            second = await system_launch_browser(spawn=gestartete_browser)
            assert second["status"] == "already_running", second
        finally:
            await connection.close_all()

    asyncio.run(scenario())


def test_live_zweiter_start_mit_anderem_port_gleichem_profil_meldet_profile_locked(
    gestartete_browser: SpawnCollector,
) -> None:
    """SingletonLock wird benannt, nicht generisch getimeoutet.

    Erzeugt die Kollision gezielt: ein zweiter Start desselben Profils, aber auf
    einem anderen Debug-Port. Der erste Prozess haelt das Profil bereits, der
    zweite Chrome-Prozess haengt sich dort ein und beendet sich sofort — der
    zweite Port geht nie auf.

    Voraussetzung: der vorige Test hat den Automations-Browser bereits mit
    seinem Standardprofil gestartet.
    """

    async def scenario() -> None:
        config = load_config()
        anderer_port = str(config.debug_port + 1)
        try:
            running = await system_launch_browser(spawn=gestartete_browser)
            assert running["ok"] is True, running

            collision = await system_launch_browser({"port": anderer_port}, spawn=gestartete_browser)
            assert collision["status"] == "profile_locked", collision
            assert config.profile in collision["detail"]
        finally:
            await connection.close_all()

    asyncio.run(scenario())
