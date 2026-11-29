"""Browser-Start mit Debug-Port und eigenem Profil.

Startet den in der Konfiguration hinterlegten Chromium-Browser sichtbar (kein
`--headless`), mit eigenem `--user-data-dir` und `--remote-debugging-port`, und
wartet aktiv auf Bereitschaft (Port offen, mindestens ein Page-Target
vorhanden) statt blind zu schlafen. Zwei Sonderfaelle werden nicht als
generischer Timeout gemeldet:

    - der Port ist bereits offen und benutzbar          -> "already_running"
    - dasselbe Profil laeuft bereits (SingletonLock) -> "profile_locked"

Kein `taskkill`/`pkill` — ein laufender Automations-Browser wird nie
abgeschossen, nur gemeldet. Kein Login-Handling, keine Zugangsdaten.

Gemessen (21.07.2026, Brave 150.0.7871.128, Automationsprofil): das Windows-
Profilverzeichnis traegt bei einer SingletonLock-Kollision **keine**
`SingletonLock`/`SingletonSocket`/`SingletonCookie`-Datei — anders als auf
POSIX sichert Windows-Chromium die Einzelinstanz ueber einen benannten Mutex.
Die Diagnose haengt deshalb allein am fruehen Prozess-Ende (siehe unten), ohne
Datei-Evidenz.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Awaitable, Callable, Optional

from cdp import discovery
from cdp.errors import CdpConnectionError
from config import BrowserConfig, ConfigError, VARIABLES, load_config
from tools.contract import with_contract_fields
from tools.registry import Param, SmokeSkip, tool

DEFAULT_READY_TIMEOUT = 20.0
DEFAULT_READY_INTERVAL = 0.5

# Gemessen (21.07.2026, Brave 150.0.7871.128, Automationsprofil, Fenster per CDP
# minimiert, setInterval-Zaehler in der TradingView-Chartseite, 420 s je
# Variante): ohne diese Flags faellt der Timer nach ~5
# Minuten auf 1x/Minute (65 von 420 Ticks, letzte 2 Minuten nur 2 statt 120);
# mit den Flags laeuft er ungebremst (420 von 420 Ticks). Deshalb gesetzt.
ANTI_THROTTLING_FLAGS: tuple[str, ...] = (
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--disable-background-timer-throttling",
)


def build_command(config: BrowserConfig) -> list[str]:
    """Kommandozeile aus der Konfiguration: Pfad, Port, Profil, sichtbar.

    Keine Kill-Flags, kein `--headless` — Zusehen und Eingreifen sind erklaerter
    Teil des Betriebsmodells.
    """
    return [
        config.browser_path,
        f"--remote-debugging-port={config.debug_port}",
        f"--user-data-dir={config.profile}",
        *ANTI_THROTTLING_FLAGS,
    ]


def _preferences_path(profile: str) -> Path:
    """Der Pfad zur Chromium-`Preferences`-Datei des Standardprofils.

    Kein `--profile-directory`-Flag in `build_command()` -- Chromium legt sein
    Standardprofil deshalb immer unter `<user-data-dir>/Default` an.
    """
    return Path(profile) / "Default" / "Preferences"


def reset_crash_marker(profile: str) -> bool:
    """Rueckt den Crash-Marker im Automationsprofil VOR dem Start gerade.

    Gemessen (23.07.2026, Brave 150.1.92.143, dieses Automationsprofil) --
    zwei nahliegende Kandidaten wurden geprueft und verworfen:

        - CDP `Browser.close` als geordnetes Beenden: im gemessenen Lauf blieb
          `profile.exit_type` trotz vollstaendig sauberem Prozessende (0
          verbliebene brave.exe-Prozesse) einmal auf "Crashed" stehen -- die
          Wiederherstellungs-Blase kam beim naechsten Start zurueck. Nicht
          verlaesslich genug als alleinige Absicherung.
        - `--hide-crash-restore-bubble`: unterdrueckt tatsaechlich die Blase,
          loest dabei aber zusaetzlich eine STILLE automatische
          Sitzungswiederherstellung aus -- beim Test oeffneten sich unver-
          mittelt fremde, sehr alte Tabs (GitHub, YouTube) ohne jede
          Nachfrage. Schlimmer als das Popup selbst: unsichtbar UND
          ungefragt. Verworfen.

    Tragfaehig ist nur die direkte Korrektur des Markers selbst: mit
    `exit_type: "Normal"` sieht Chromium beim Start ein sauberes Ende und
    bietet weder Blase noch automatische Wiederherstellung an -- unabhaengig
    davon, wie der Browser zuvor tatsaechlich beendet wurde (auch durch einen
    Absturz oder ein hartes `taskkill`). `exit_type` ist der in dieser
    Chromium-Version massgebliche Schluessel; das aeltere `exited_cleanly`
    (Boolean, frueherer Chromium-Versionen) wird zusaetzlich mitkorrigiert,
    falls vorhanden.

    Rueckgabe `True`, wenn tatsaechlich etwas korrigiert wurde (fuer den
    Nebenwirkungen-Kontrakt) -- ein frisches oder bereits sauberes Profil
    loest keinen Schreibzugriff aus.
    """
    path = _preferences_path(profile)
    if not path.is_file():
        return False  # frisches Profil -- noch keine Preferences-Datei

    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError):
        return False  # kaputte oder gesperrte Datei -- Start nicht deswegen blockieren

    profile_section = data.get("profile")
    if not isinstance(profile_section, dict):
        return False

    changed = False
    if profile_section.get("exit_type") not in (None, "Normal"):
        profile_section["exit_type"] = "Normal"
        changed = True
    if profile_section.get("exited_cleanly") is False:
        profile_section["exited_cleanly"] = True
        changed = True
    if not changed:
        return False

    try:
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        return False
    return True


def _spawn_detached(command: list[str]) -> subprocess.Popen:
    """Startet den Browser losgeloest vom aufrufenden Prozess.

    `DETACHED_PROCESS`/`CREATE_NEW_PROCESS_GROUP` sind Windows-Flags (das
    Projekt laeuft ausschliesslich Windows-nativ) — der Browser darf nicht
    sterben, wenn CLI- oder MCP-Prozess endet.
    """
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(
        command,
        creationflags=creationflags,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


async def _probe(port: int) -> Optional[list[dict]]:
    """Ein Versuch: Port offen und mindestens ein Page-Target vorhanden?

    Leeres Fragment an `find_page_targets` — hier zaehlt jede Seite, nicht nur
    eine TradingView-Seite (das prueft erst der Health-Check).
    """
    try:
        await discovery.fetch_version(port)
        targets = await discovery.fetch_targets(port)
    except CdpConnectionError:
        return None
    pages = discovery.find_page_targets(targets, "")
    return targets if pages else None


def _max_attempts(timeout: float, interval: float) -> int:
    """Wandelt Timeout/Intervall in eine feste Rundenzahl (mindestens eine)."""
    if interval <= 0:
        return 1
    return max(1, int(timeout / interval) + 1)


async def _wait_until_ready(
    port: int,
    *,
    timeout: float,
    interval: float,
    sleep: Optional[Callable[[float], Awaitable[None]]],
    process_alive: Callable[[], bool],
) -> Optional[list[dict]]:
    """Pollt eine feste Rundenzahl, bis ein Page-Target da ist oder der Prozess stirbt.

    Bewusst rundenbasiert statt wall-clock-Deadline: mit einem injizierten
    No-op-Sleep (Tests, `RecordingSleep`) verginge sonst keine echte Zeit, und
    eine Deadline auf Basis der realen Uhr wuerde erst nach beliebig vielen
    Runden greifen statt nach der vorgesehenen Anzahl.
    """
    sleeper = sleep or asyncio.sleep
    attempts = _max_attempts(timeout, interval)
    for attempt in range(attempts):
        targets = await _probe(port)
        if targets is not None:
            return targets
        if not process_alive():
            return None
        if attempt + 1 < attempts:
            await sleeper(interval)
    return None


def _result(
    config: BrowserConfig,
    status: str,
    detail: str,
    *,
    command: Optional[list[str]] = None,
    side_effects: Optional[list[str]] = None,
) -> dict:
    result = {
        "ok": status in ("ok", "already_running"),
        "status": status,
        "browser": config.browser,
        "browser_path": config.browser_path,
        "process_name": config.process_name,
        "profile": config.profile,
        "port": config.debug_port,
        "detail": detail,
        "command": command,
    }
    return with_contract_fields(result, side_effects=side_effects)


def _config_error_result(detail: str, config: Optional[BrowserConfig] = None) -> dict:
    """Wie `health._config_error_result`: ein Ergebnis, keine Ausnahme."""
    if config is None:
        return with_contract_fields({"ok": False, "status": "config_error", "detail": detail})
    return _result(config, "config_error", detail)


@tool(
    name="tv_system_launch_browser",
    description=(
        "Startet den konfigurierten Automations-Browser sichtbar mit eigenem "
        "Debug-Port und eigenem Profil (kein headless, keine Kill-Flags). Ist der "
        "Port bereits offen und benutzbar, wird keine zweite Instanz gestartet, "
        "sondern die vorhandene als benutzbar gemeldet. Läuft bereits eine andere "
        "Instanz desselben Profils, wird genau das benannt (Profilpfad in der "
        "Meldung) statt eines generischen Timeouts. Browser, Profil und Port kommen "
        "aus der Konfiguration; die optionalen Argumente entsprechen den CLI-Flags "
        "und haben Vorrang vor allem anderen."
    ),
    side_effects=(
        "startet einen sichtbaren Browser-Prozess (kein Kill vorhandener Instanzen) "
        "und legt das Profilverzeichnis an, falls es noch nicht existiert"
    ),
    smoke=SmokeSkip(
        reason=(
            "würde bei jedem Konformitätslauf ein sichtbares Browser-Fenster "
            "öffnen -- der erste Fall der Abmeldung"
        )
    ),
    returns="dict mit Status, Konfiguration, ausgeführtem Kommando und Detailtext",
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def system_launch_browser(
    overrides: Optional[dict] = None,
    *,
    config: Optional[BrowserConfig] = None,
    ready_timeout: float = DEFAULT_READY_TIMEOUT,
    ready_interval: float = DEFAULT_READY_INTERVAL,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
    spawn: Optional[Callable[[list[str]], subprocess.Popen]] = None,
) -> dict:
    """Startet den Automations-Browser oder meldet, warum nicht.

    `overrides` sind die rohen CLI-Flags; aufgeloest wird ausschliesslich in
    `config.load_config`, genau wie beim Health-Check.
    """
    if config is None:
        try:
            config = load_config(overrides)
        except ConfigError as exc:
            return _config_error_result(str(exc))

    # Zweiter Start: schon offen und benutzbar? Dann zaehlt weder Profil noch
    # Browser-Pfad — es gibt nichts zu starten.
    already = await _probe(config.debug_port)
    if already is not None:
        return _result(
            config,
            "already_running",
            f"Port {config.debug_port} ist bereits offen und benutzbar — "
            "keine zweite Instanz gestartet.",
        )

    if not config.profile:
        return _config_error_result(
            f"Kein Profilverzeichnis konfiguriert ({VARIABLES['profile']}) — der "
            "Automations-Browser braucht ein eigenes --user-data-dir, sonst laeuft er "
            "auf dem Alltagsprofil.",
            config,
        )
    if not config.browser_path:
        return _config_error_result(
            f"Kein Pfad zur {config.browser}-Installation gefunden — "
            f"{VARIABLES['browser']} auf den vollen .exe-Pfad setzen.",
            config,
        )

    # Hier stehen die TATSAECHLICH eingetretenen
    # Nebenwirkungen, nicht nur die statische `side_effects`-Beschreibung aus
    # der Registrierung. Ein bereits vorhandenes Profilverzeichnis erzeugt
    # keine Nebenwirkung — nur das Anlegen zaehlt.
    side_effects: list[str] = []
    profile_path = Path(config.profile)
    if not profile_path.exists():
        side_effects.append("profilverzeichnis_angelegt")
    profile_path.mkdir(parents=True, exist_ok=True)

    # Vor JEDEM Start, unabhaengig davon, wie der Browser zuletzt beendet
    # wurde -- siehe `reset_crash_marker()` fuer die Messung, die
    # diesen Weg statt eines Start-Flags belegt.
    if reset_crash_marker(config.profile):
        side_effects.append("crash_marker_korrigiert")

    command = build_command(config)
    spawner = spawn or _spawn_detached
    try:
        process = spawner(command)
    except OSError as exc:
        return _result(
            config,
            "launch_failed",
            f"Start fehlgeschlagen: {exc}",
            command=command,
            side_effects=side_effects,
        )
    side_effects.append("browser_prozess_gestartet")

    targets = await _wait_until_ready(
        config.debug_port,
        timeout=ready_timeout,
        interval=ready_interval,
        sleep=sleep,
        process_alive=lambda: process.poll() is None,
    )
    if targets is not None:
        return _result(
            config,
            "ok",
            f"Browser gestartet, Port {config.debug_port} bereit, "
            f"{len(targets)} Target(s).",
            command=command,
            side_effects=side_effects,
        )

    exit_code = process.poll()
    if exit_code is not None:
        return _result(
            config,
            "profile_locked",
            f"Profil {config.profile} wird vermutlich bereits von einer laufenden Instanz "
            f"benutzt: der gestartete Prozess hat sich sofort beendet (Exit-Code {exit_code}), "
            "der Debug-Port ging nie auf.",
            command=command,
            side_effects=side_effects,
        )

    return _result(
        config,
        "not_ready",
        f"Timeout nach {ready_timeout}s — Port {config.debug_port} meldet kein Page-Target.",
        command=command,
        side_effects=side_effects,
    )
