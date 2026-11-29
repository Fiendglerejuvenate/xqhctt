# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der selbsttaetigen Bereitstellung.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`tv_system_ensure_chart_session_ready` den echten Automations-Browser aus dem kalten Zustand
hochfaehrt, eine bereits offene Chartseite im warmen Zustand unangetastet
laesst, und ein abgemeldetes Profil tatsaechlich als `login_required` erkannt
wird statt als generisches "Browser laeuft nicht".

ZUSTANDSSCHUTZ: Der KALT-Test beendet den echten Automations-Browser bewusst
(das ist der Zweck dieses Nachweises: zu zeigen, dass `tv_system_ensure_chart_session_ready` den
Browser aus dem wirklich kalten Zustand hochfaehrt) und stellt am Ende exakt
den Zustand wieder her, der vorher galt -- Port, Profil, Login, dieselbe
Chart-URL (dynamisch aus dem laufenden Zustand gelesen, nicht hartkodiert).
Der ABGEMELDET-Test laeuft komplett auf einem eigenen, frischen Profil und
einem anderen Port und raeumt nur das wieder weg, was er selbst gestartet hat
(Muster aus `test_launcher_live_smoke.py`) -- nie ueber Port oder Prozessnamen
gesucht, das traefe den echten Automations-Browser.

Voraussetzung: der echte Automations-Browser laeuft zu Beginn mit einer
offenen TradingView-Chartseite (wie im normalen Live-Testlauf ueblich).

Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_ensure_ready_live_smoke.py
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
import urllib.error
import urllib.request
from typing import Optional

import pytest

from cdp import connection, discovery
from config import load_config
from launcher import launch as launch_module
from tools import ensure_ready, health

pytestmark = pytest.mark.live

# Kulanzfrist nach `Browser.close`, bevor der Notnagel (`taskkill`) greift.
GRACEFUL_CLOSE_GRACE_SECONDS = 5.0


def _page_targets(port: int) -> list[dict]:
    """Alle offenen Page-Targets; leer, wenn der Port zu ist."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
            targets = json.load(response)
    except (OSError, urllib.error.URLError, ValueError):
        return []
    return [target for target in targets if target.get("type") == "page"]


def _close_target(port: int, target_id: str) -> None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/close/{target_id}", timeout=5):
            pass
    except (OSError, urllib.error.URLError):
        pass  # Target schon weg oder Browser inzwischen beendet -- beides in Ordnung


# -- Haerte-Pruefung gegen einen Fremdtab auf einem produktiven Nutzerlayout --
# Zwei unabhaengig gemessene Befunde:
#
# 1. WOHIN ein Fremdtab zeigen kann: gemessen (24.07.2026), Chromium-
#    `History`-Tabelle des Automationsprofils -- ein Aufruf der slug-losen
#    TradingView-URL `https://www.tradingview.com/chart/` wird beim
#    eingeloggten Nutzer per Client-Redirect *unmittelbar* (zwei
#    Verlaufseintraege ca. 250 ms auseinander) auf dessen aktives/Standard-
#    Layout aufgeloest -- im gemessenen Fall
#    `https://www.tradingview.com/chart/iJkLmNoP/` ("BTC Beispiel", produktiv).
# 2. WARUM ueberhaupt ein zusaetzlicher Tab einen Kaltstart ueberlebt:
#    Nacharbeit (25.07.2026, Wegwerf-Diagnoseskripte) --
#    Chromiums SESSION-RESTORE des Automationsprofils
#    stellt beim naechsten Start GENAU die Tab-Menge wieder her, die beim
#    letzten `Browser.close` offen war (gemessen: ein zusaetzlicher, klar
#    neutraler Tab kam nach einem echten Kaltstart unveraendert zurueck,
#    bereits fertig VOR jedem eigenen `system_ensure_chart_session_ready`-Code). Ein Fremdtab
#    ueberlebt also jeden Kaltstart, bis er aktiv geschlossen wird -- das
#    begruendet, warum diese Pruefung sowohl VOR als auch NACH jedem
#    Kaltstart/Warmstart laufen muss.
#
# Deshalb: (a) nirgends mehr eine slug-lose Chart-URL als Test-Double, und
# (b) die Pruefung vergleicht NIE gegen einen zufaelligen Ist-Zustand (z. B.
# "der erste Tab aus der CDP-Liste") -- das koennte genau den Fremdtab zum
# "Erlaubten" erklaeren. Sie vergleicht ausschliesslich gegen die aus der
# KONFIGURATION stammende, ausgewiesene Menge zulaessiger Test-Layouts
# (`config.chart_url`/Testlayout und, falls gesetzt, `config.chart_url_2`/
# zweites Testlayout) und schliesst JEDEN Chart-Tab ausserhalb dieser Menge VOR
# einem harten Abbruch -- ein fehlschlagender Test darf nie einen offenen
# Fremdbezug (schlimmstenfalls auf einem Nutzerlayout) hinterlassen.
def _known_test_layout_urls(config) -> set[str]:
    """Die einzige zulaessige Menge -- AUS DER KONFIGURATION, nie aus dem
    Ist-Zustand (Nacharbeit Runde 1): Testlayout
    (`config.chart_url`) und, falls `TV_DEV_CHART_URL_2` gesetzt ist,
    zweites Testlayout. Ein zufaellig an Position 0 einer CDP-Liste stehender
    Fremdtab kann diese Menge nie beeinflussen."""
    urls = {config.chart_url.rstrip("/")}
    if config.chart_url_2:
        urls.add(config.chart_url_2.rstrip("/"))
    return urls


def _fail_and_close_foreign(port: int, pages: list[dict], *, allowed_urls: set[str], context: str) -> None:
    """Chart-Tabs, deren URL NICHT in der ausgewiesenen, aus der Konfiguration
    stammenden Menge zulaessiger Test-Layout-URLs steht, gelten als
    Fremdlayout -- schlimmstenfalls ein produktives Nutzerlayout (s. Modul-
    Kommentar). Sie werden VOR dem `pytest.fail()` geschlossen, nicht offen
    gelassen."""
    chart_pages = [p for p in pages if "/chart" in (p.get("url") or "").lower()]
    foreign = [p for p in chart_pages if (p.get("url") or "").rstrip("/") not in allowed_urls]
    if not foreign:
        return
    for page in foreign:
        _close_target(port, page["id"])
    pytest.fail(
        f"{context}: Fremdlayout erkannt und Tab(s) geschlossen statt offen "
        f"gelassen -- {[p.get('url') for p in foreign]} (erlaubt: {sorted(allowed_urls)})"
    )


def _pid_listening_on(port: int) -> Optional[int]:
    """PID der LAUSCHENDEN Socket (nicht einer verbundenen) -- locale-frei ueber
    die Adressspalten, nicht ueber den lokalisierten Statustext (dasselbe Prinzip
    auch auf die Windows-Konsole angewandt: "ABHOEREN" vs. "LISTENING")."""
    result = subprocess.run(["netstat.exe", "-ano"], capture_output=True, text=True, timeout=15)
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0] != "TCP":
            continue
        if parts[1] != f"127.0.0.1:{port}" or parts[2] != "0.0.0.0:0":
            continue  # nur die lauschende Socket hat kein echtes Fern-Ende
        try:
            return int(parts[-1])
        except ValueError:
            continue
    return None


def _process_name(pid: int) -> Optional[str]:
    result = subprocess.run(
        ["tasklist.exe", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    line = result.stdout.strip()
    if not line.startswith('"'):
        return None
    return line.split('","')[0].strip('"')


async def _graceful_browser_close(port: int) -> None:
    """Erster Versuch: geordnetes Beenden ueber CDP `Browser.close`.

    Begruendung und Messung wie in `test_launcher_live_smoke.py` — dort
    ausfuehrlich dokumentiert, hier nicht wiederholt.
    """
    try:
        version = await discovery.fetch_version(port)
        client = await connection.get_client(version["webSocketDebuggerUrl"])
        await client.call("Browser.close", {})
    except Exception:
        pass  # Port schon zu oder Browser antwortet nicht mehr — der Notnagel unten greift


class SpawnCollector:
    """Wie in `test_launcher_live_smoke.py`: merkt sich nur, was
    dieser Testlauf selbst gestartet hat, und raeumt nur das wieder ab. Erst
    geordnet ueber `Browser.close`, `taskkill` nur als Notnagel."""

    def __init__(self) -> None:
        self.processes: list[subprocess.Popen] = []

    def __call__(self, command: list[str]) -> subprocess.Popen:
        process = launch_module._spawn_detached(command)
        self.processes.append(process)
        return process

    async def cleanup_async(self, port: Optional[int] = None) -> None:
        """Fuer den Aufruf aus einer bereits laufenden Event-Loop heraus (z. B.
        einem `finally`-Block innerhalb von `asyncio.run(scenario())`) --
        `cleanup()` selbst darf dort nicht greifen, weil es intern `asyncio.run()`
        aufruft und das innerhalb einer laufenden Loop mit `RuntimeError` scheitert."""
        alive = [process for process in self.processes if process.poll() is None]
        if alive and port is not None:
            await _graceful_browser_close(port)
            deadline = time.monotonic() + GRACEFUL_CLOSE_GRACE_SECONDS
            while time.monotonic() < deadline and any(p.poll() is None for p in alive):
                await asyncio.sleep(0.2)

        for process in self.processes:
            if process.poll() is not None:
                continue  # hat sich selbst beendet — geordnet oder von selbst
            subprocess.run(
                ["taskkill.exe", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                timeout=15,
                check=False,
            )
        self.processes.clear()

    def cleanup(self, port: Optional[int] = None) -> None:
        """Synchrone Huelle fuer den Aufruf ausserhalb einer laufenden Event-Loop
        (z. B. einer sync-Fixture-Teardown)."""
        asyncio.run(self.cleanup_async(port))


async def _port_closed_within(port: int, *, timeout: float) -> bool:
    """Wie `_wait_port_closed`, aber meldet statt zu scheitern -- fuer den
    Notnagel-Entscheid: hat das geordnete Beenden gegriffen oder nicht?"""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        try:
            await discovery.fetch_version(port)
        except Exception:
            return True
        if asyncio.get_running_loop().time() > deadline:
            return False
        await asyncio.sleep(0.5)


async def _wait_port_closed(port: int, *, timeout: float = 15.0) -> None:
    if not await _port_closed_within(port, timeout=timeout):
        pytest.fail(f"Port {port} ging nach Beenden des Browsers nicht zu.")


# -- KALT: Browser vorher beendet, ein Aufruf, danach alles gruen ------------


def test_live_kalt_ein_aufruf_stellt_alles_her_und_health_check_meldet_gruen() -> None:
    """Live-Nachweis aus dem kalten Zustand, ohne jede Nutzerhandlung."""

    async def scenario() -> None:
        config = load_config()
        allowed_urls = _known_test_layout_urls(config)
        vorher = _page_targets(config.debug_port)
        chart_pages = [p for p in vorher if "/chart" in (p.get("url") or "")]
        if not chart_pages:
            pytest.fail(
                "Voraussetzung nicht erfuellt: der Automations-Browser muss zu "
                "Beginn mit einer offenen Chartseite laufen."
            )
        # Nacharbeit Runde 1: Pruefung GEGEN DIE
        # KONFIGURATION, nicht gegen `chart_pages[0]` -- eine offene Chartseite
        # ausserhalb von Testlayout/zweites Testlayout ist eine Anomalie (ein liegen
        # gebliebener Fremdtab eines frueheren Laufs, s. Modul-Kommentar zu
        # Session-Restore) und wird geschlossen und hart gemeldet, statt sie
        # stillschweigend zu ignorieren.
        _fail_and_close_foreign(config.debug_port, vorher, allowed_urls=allowed_urls, context="Vor dem Kaltstart")
        # Eigene, vom Fremdlayout-Waechter UNABHAENGIGE Vorbedingung dieses
        # Tests (EIN Aufruf stellt GENAU eine Chartseite her):
        # zwei gleichzeitig offene, aber je fuer sich erlaubte Testlayouts
        # (Testlayout + zweites Testlayout) sind kein Fremdlayout-Befund (der
        # Waechter oben liesse sie unangetastet), aber eben auch kein
        # gueltiger Kaltstart-Ausgangszustand fuer DIESEN Test -- sonst liefe
        # er in die nackte `len(nachher) == 1`-Assertion unten, ohne
        # verstaendlichen Grund (Nacharbeit Runde 2).
        if len(chart_pages) != 1:
            pytest.fail(
                "Vorbedingung nicht erfuellt: dieser Test braucht genau eine "
                f"offene Chartseite, gefunden: {[p.get('url') for p in chart_pages]}"
            )
        original_chart_url = chart_pages[0]["url"]

        pid = _pid_listening_on(config.debug_port)
        if pid is None or _process_name(pid) != config.process_name:
            pytest.fail(
                f"Konnte den lauschenden Prozess auf Port {config.debug_port} nicht "
                f"eindeutig als {config.process_name} identifizieren -- breche ab, "
                "statt versehentlich den falschen Prozess zu beenden."
            )

        # Erst geordnet ueber CDP `Browser.close`, `taskkill` nur als Notnagel --
        # ein hart abgeschossener Browser hinterlaesst sonst
        # den Crash-Marker, der beim naechsten Start die (per CDP unerreichbare)
        # Wiederherstellungs-Blase ausloest. Die PID-Identitaetspruefung oben
        # bleibt in jedem Fall Voraussetzung, bevor ueberhaupt etwas beendet wird.
        await _graceful_browser_close(config.debug_port)
        await connection.close_all()
        if not await _port_closed_within(config.debug_port, timeout=10.0):
            subprocess.run(
                ["taskkill.exe", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                timeout=15,
                check=False,
            )
            await connection.close_all()
        await _wait_port_closed(config.debug_port)

        result = await ensure_ready.system_ensure_chart_session_ready(
            config=load_config(overrides={"chart_url": original_chart_url})
        )
        assert result["ok"] is True, result
        assert result["status"] == "ok", result
        assert "browser_prozess_gestartet" in result["side_effects"], result

        health_result = await health.system_get_health(config=config)
        assert health_result["status"] == "ok", health_result
        assert [c["status"] for c in health_result["checks"]] == ["ok"] * 4, health_result

        nachher = _page_targets(config.debug_port)
        # Harte Landepruefung GEGEN DIE KONFIGURATION -- landet
        # irgendeine Chartseite ausserhalb von Testlayout/zweites Testlayout, wird
        # sie geschlossen UND der Test bricht hart ab, statt einen Fremdtab
        # (schlimmstenfalls ein produktives Nutzerlayout) offen liegen zu
        # lassen. Die praezise Wiederherstellung (exakt `original_chart_url`)
        # bleibt zusaetzlich per Gleichheits-Assertion geprueft.
        _fail_and_close_foreign(config.debug_port, nachher, allowed_urls=allowed_urls, context="Nach dem Kaltstart")
        assert len(nachher) == 1, nachher
        assert nachher[0]["url"] == original_chart_url, nachher

    asyncio.run(scenario())


# -- WARM: schon alles da -> keine zweite Instanz, kein Tab, keine Navigation -


def test_live_warm_keine_zweite_instanz_kein_zusaetzlicher_tab_keine_navigation() -> None:
    """Gemessen an dem, was der Nutzer sieht -- Anzahl UND
    URL der Chartseite vorher/nachher, nicht an einem bequemen Zaehler."""

    async def scenario() -> None:
        config = load_config()
        allowed_urls = _known_test_layout_urls(config)
        vorher = _page_targets(config.debug_port)
        chart_pages_vorher = [p for p in vorher if "/chart" in (p.get("url") or "")]
        if not chart_pages_vorher:
            pytest.fail("Voraussetzung nicht erfuellt: keine offene Chartseite vor dem Test.")
        # Nacharbeit Runde 1: Pruefung GEGEN DIE
        # KONFIGURATION, nicht gegen `chart_pages_vorher[0]` -- eine bereits
        # vorhandene Chartseite ausserhalb von Testlayout/zweites Testlayout ist ein
        # liegen gebliebener Fremdtab und wird geschlossen und hart gemeldet,
        # statt (wie zuvor) stillschweigend `[0]` zum "Erlaubten" zu erklaeren.
        _fail_and_close_foreign(config.debug_port, vorher, allowed_urls=allowed_urls, context="Vor dem Warmstart")
        # Eigene, vom Fremdlayout-Waechter UNABHAENGIGE Vorbedingung dieses
        # Tests ("Anzahl UND URL der Chartseite vorher/nachher"):
        # er misst "system_ensure_chart_session_ready ruehrt eine bereits offene Chartseite nicht
        # an" und braucht dafuer GENAU eine bereits offene Chartseite als
        # Ausgangspunkt -- zwei gleichzeitig offene, aber je fuer sich
        # erlaubte Testlayouts (Testlayout + zweites Testlayout) sind kein
        # Fremdlayout-Befund (der Waechter oben liesse sie unangetastet), aber
        # eben auch kein gueltiger Warmstart-Ausgangszustand fuer DIESEN Test.
        if len(chart_pages_vorher) != 1:
            pytest.fail(
                "Vorbedingung nicht erfuellt: dieser Test braucht genau eine "
                f"offene Chartseite, gefunden: {[p.get('url') for p in chart_pages_vorher]}"
            )

        if not config.chart_url_2:
            pytest.skip(
                "Live-Voraussetzung fehlt: TV_DEV_CHART_URL_2 ist nicht gesetzt -- dieser "
                "Test braucht das zweite ausgewiesene Testlayout als "
                "garantiert harmlose ANDERE Chart-URL. In der .env setzen: "
                "TV_DEV_CHART_URL_2=<url>."
            )

        # Bewusst eine ANDERE Chart-URL konfiguriert als die bereits offene --
        # nur so ist "auch nicht bei abweichendem Layout" tatsaechlich geprueft.
        # NIE mehr die slug-lose TradingView-Vorgabe (loest beim
        # eingeloggten Nutzer auf dessen produktives Standardlayout auf,
        # gemessen -- s. Modul-Kommentar oben) -- stattdessen das zweite
        # ausgewiesene Testlayout.
        andere_chart_url = config.chart_url_2
        andere_config = load_config(overrides={"chart_url": andere_chart_url})
        assert andere_config.chart_url != chart_pages_vorher[0]["url"]

        result = await ensure_ready.system_ensure_chart_session_ready(config=andere_config)
        assert result["ok"] is True, result
        assert result["status"] == "ok", result
        assert result["side_effects"] == [], result
        # Kein stilles ok auf der falschen Seite -- die Abweichung
        # zwischen konfigurierter und tatsaechlich offener Chart-URL steht in
        # den warnings, obwohl status weiterhin "ok" bleibt (die Seite ist ja
        # benutzbar, nur eben nicht die konfigurierte).
        assert result["warnings"], result
        assert andere_config.chart_url in result["warnings"][0]
        assert chart_pages_vorher[0]["url"] in result["warnings"][0]

        nachher = _page_targets(config.debug_port)
        # Harte Landepruefung GEGEN DIE KONFIGURATION -- irgendeine
        # Chartseite ausserhalb von Testlayout/zweites Testlayout wird geschlossen
        # UND der Test bricht hart ab, statt sie offen liegen zu lassen. Die
        # praezise Unveraendertheit (exakt dieselbe Seite/ID wie vorher) bleibt
        # zusaetzlich per Gleichheits-Assertion geprueft.
        _fail_and_close_foreign(config.debug_port, nachher, allowed_urls=allowed_urls, context="Nach dem Warmstart")
        assert len(nachher) == len(vorher), (vorher, nachher)
        chart_pages_nachher = [p for p in nachher if "/chart" in (p.get("url") or "")]
        assert len(chart_pages_nachher) == 1, nachher
        assert chart_pages_nachher[0]["url"] == chart_pages_vorher[0]["url"]
        assert chart_pages_nachher[0]["id"] == chart_pages_vorher[0]["id"]

    asyncio.run(scenario())


# -- ABGEMELDET: eigener, unterscheidbarer Fall -------------------------------


def test_live_abgemeldetes_profil_meldet_login_required_statt_browser_laeuft_nicht(
    tmp_path,
) -> None:
    """Frisches, leeres Profilverzeichnis -- `login_required`,
    klar unterscheidbar von `browser_not_running`."""

    async def scenario() -> None:
        real_config = load_config()
        probe_port = real_config.debug_port + 77
        try:
            await discovery.fetch_version(probe_port)
            pytest.fail(f"Port {probe_port} ist bereits belegt -- Testport frei machen.")
        except Exception:
            pass  # frei, wie erwartet

        collector = SpawnCollector()
        probe_config = load_config(
            overrides={
                "browser": real_config.browser_path,
                "profile": str(tmp_path / "frisches-profil"),
                "port": str(probe_port),
            }
        )
        try:
            result = await ensure_ready.system_ensure_chart_session_ready(config=probe_config, spawn=collector)
            assert result["status"] == "login_required", result
            assert result["status"] != "browser_not_running", result
            assert result["ok"] is False, result
            assert result["data"]["logged_in"] is False, result
        finally:
            for target in _page_targets(probe_port):
                _close_target(probe_port, target["id"])
            # `cleanup()` selbst wuerde hier scheitern -- wir sind bereits
            # innerhalb einer laufenden Event-Loop (`asyncio.run(scenario())`).
            await collector.cleanup_async(probe_port)
            await connection.close_all()

    asyncio.run(scenario())
