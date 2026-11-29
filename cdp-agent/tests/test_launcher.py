# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Launcher: Kommandozeile, Bereitschafts-Polling, Zweiter-Start- und SingletonLock-Logik.

Ohne Chrome, gegen gespeicherte `/json/version`-/`/json/list`-Antworten und eine
Prozess-Attrappe (`FakeProcess`). Was hier gruen ist, ist die Entscheidungslogik
(wann "ok", "already_running", "profile_locked", "not_ready") — ob der echte
Browser tatsaechlich startet, beweist erst der Live-Smoke-Test.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import AGENT_ROOT, FakeProcess, RecordingSleep, load_fixture
from dotenv import dotenv_values

from cdp import discovery
from cdp.errors import CdpConnectionError
from config import BrowserConfig, ConfigError
from launcher import launch as launch_module
from launcher.launch import ANTI_THROTTLING_FLAGS, build_command, system_launch_browser, reset_crash_marker

CONFIG = BrowserConfig(
    browser="brave",
    process_name="brave.exe",
    debug_port=9222,
    browser_path=r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    profile=r"D:\4_Devzone\tv-automation-profile",
)

NEWTAB_TARGETS = load_fixture("json_list_no_tradingview")  # eine Seite: chrome://newtab/
NO_TARGETS: list = []

PROJECT_ROOT = AGENT_ROOT.parent
# Dieselben Kandidaten wie config.py (Stufe 3 der Aufloesungskette dort):
# App-Verzeichnis zuerst, dann eine Ebene darueber. Dieser Test liest die
# Datei selbst -- config.py bleibt die einzige Stelle, die TV_* fuer den
# Produktivcode aufloest, und dieser Schluessel ist reine Testinfrastruktur.
_ENV_FILE_CANDIDATES = (AGENT_ROOT / ".env", PROJECT_ROOT / ".env")
_FALLBACK_PROFILE_DIR = PROJECT_ROOT / "tv-automation-profile-dev"


def _test_profile_dir() -> Path:
    """Ablageort des Wegwerf-Profilverzeichnisses fuer diesen Testlauf.

    `TV_DEV_THROWAWAY_PROFILE` aus derselben `.env` wie config.py, falls
    gesetzt; sonst der projektrelative Vorgabe-Pfad, aufgeloest ueber die
    Lage dieser Testdatei -- nicht ueber das Arbeitsverzeichnis. Die
    Mock-Suite muss ohne `.env` vollstaendig laufen.
    """
    for env_path in _ENV_FILE_CANDIDATES:
        if env_path.is_file():
            value = dotenv_values(env_path).get("TV_DEV_THROWAWAY_PROFILE")
            if value and value.strip():
                return Path(value.strip())
    return _FALLBACK_PROFILE_DIR


@pytest.fixture(autouse=True)
def _profil_im_wegwerfverzeichnis(monkeypatch) -> None:
    """Lenkt das Profilverzeichnis aus CONFIG ins Wegwerfverzeichnis um.

    `system_launch_browser()` legt das Profilverzeichnis wirklich an -- das ist keine
    Attrappe, sondern ein gewollter Seiteneffekt der Funktion. Der in CONFIG
    verdrahtete Pfad zeigt auf einen realen Ort ausserhalb des Projektbaums;
    ohne diese Umleitung erzeugt ihn jeder Testlauf dort neu und laesst ihn
    stehen. Ein **leerer** Rest an genau diesem Pfad -- liegengeblieben aus
    einem hart abgebrochenen frueheren Lauf (Strg+C, abgeschossener Prozess)
    -- ist kein Browserprofil (ein echtes Chromium-Profil enthaelt immer
    Inhalt unter `Default/Preferences`) und wird deshalb vor dem Lauf
    entfernt. Aufgeraeumt wird sonst nur, was dieser Testlauf selbst anlegt --
    ein Verzeichnis mit Inhalt, das schon vorher bestand, bleibt stehen.
    """
    zielverzeichnis = _test_profile_dir()
    if zielverzeichnis.is_dir() and not any(zielverzeichnis.iterdir()):
        zielverzeichnis.rmdir()
    existierte_schon = zielverzeichnis.exists()
    monkeypatch.setattr(
        sys.modules[__name__],
        "CONFIG",
        replace(CONFIG, profile=str(zielverzeichnis)),
    )
    yield
    if not existierte_schon and zielverzeichnis.exists():
        shutil.rmtree(zielverzeichnis)


# -- Kommandozeilen-Zusammenbau -------------------------------------------------


def test_kommandozeile_enthaelt_pfad_port_und_profil() -> None:
    command = build_command(CONFIG)
    assert command[0] == CONFIG.browser_path
    assert f"--remote-debugging-port={CONFIG.debug_port}" in command
    assert f"--user-data-dir={CONFIG.profile}" in command


def test_kommandozeile_ohne_headless_und_ohne_kill_flags() -> None:
    command = " ".join(build_command(CONFIG))
    assert "--headless" not in command
    assert "kill" not in command.lower()
    assert "taskkill" not in command.lower()


def test_anti_throttling_flags_sind_gesetzt_und_teil_der_kommandozeile() -> None:
    """Gemessen (21.07.2026) — die Flags greifen."""
    assert ANTI_THROTTLING_FLAGS == (
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "--disable-background-timer-throttling",
    )
    command = build_command(CONFIG)
    for flag in ANTI_THROTTLING_FLAGS:
        assert flag in command


# -- Bereitschafts-Polling -------------------------------------------------------


@pytest.fixture
def discovery_stub(monkeypatch):
    """Simuliert den Port: die ersten `ready_after` Abfragen scheitern, dann klappt's."""
    state = {"ready_after": 0, "calls": 0, "targets": NEWTAB_TARGETS}

    async def fake_version(_port: int, **_kwargs) -> dict:
        if state["calls"] < state["ready_after"]:
            state["calls"] += 1
            raise CdpConnectionError("Port antwortet noch nicht")
        return load_fixture("json_version")

    async def fake_targets(_port: int, **_kwargs) -> list:
        return state["targets"]

    monkeypatch.setattr(discovery, "fetch_version", fake_version)
    monkeypatch.setattr(discovery, "fetch_targets", fake_targets)
    return state


def _spy_spawn(process: FakeProcess):
    calls: list = []

    def spawn(command: list[str]) -> FakeProcess:
        calls.append(command)
        return process

    spawn.calls = calls  # type: ignore[attr-defined]
    return spawn


def _run(discovery_stub, *, process=None, sleep=None, **kwargs) -> dict:
    spawn = _spy_spawn(process or FakeProcess(None))
    result = asyncio.run(
        system_launch_browser(
            config=CONFIG,
            spawn=spawn,
            sleep=sleep or RecordingSleep(),
            ready_timeout=kwargs.pop("ready_timeout", 1.0),
            ready_interval=kwargs.pop("ready_interval", 0.01),
            **kwargs,
        )
    )
    result["_spawn_calls"] = spawn.calls  # type: ignore[attr-defined]
    return result


def test_bereit_direkt_nach_dem_start(discovery_stub) -> None:
    discovery_stub["ready_after"] = 1  # Vorab-Check (schon offen?) scheitert, dann klappt's
    result = _run(discovery_stub)
    assert result["status"] == "ok"
    assert result["ok"] is True
    assert len(result["_spawn_calls"]) == 1


def test_bereit_erst_nach_mehreren_pollrunden(discovery_stub) -> None:
    discovery_stub["ready_after"] = 4
    sleep = RecordingSleep()
    result = _run(discovery_stub, sleep=sleep)
    assert result["status"] == "ok"
    assert len(sleep.calls) >= 2, "mehrere Pollrunden muessen auch mehrfach warten"


def test_timeout_ohne_reaktion_meldet_not_ready(discovery_stub) -> None:
    discovery_stub["ready_after"] = 10_000  # wird nie erreicht
    result = _run(discovery_stub, process=FakeProcess(None), ready_timeout=0.05, ready_interval=0.01)
    assert result["status"] == "not_ready"
    assert result["ok"] is False
    assert str(CONFIG.debug_port) in result["detail"]


# -- Zweiter Start ---------------------------------------------------------------


def test_bereits_offener_port_startet_keine_zweite_instanz(discovery_stub) -> None:
    discovery_stub["ready_after"] = 0  # schon beim ersten Versuch offen und benutzbar
    result = _run(discovery_stub)
    assert result["status"] == "already_running"
    assert result["ok"] is True
    assert result["_spawn_calls"] == [], "bei bereits offenem Port darf nicht gestartet werden"
    assert str(CONFIG.debug_port) in result["detail"]


# -- SingletonLock-Diagnose -------------------------------------------------------


def test_sofort_beendeter_prozess_wird_als_profile_locked_gemeldet(discovery_stub) -> None:
    discovery_stub["ready_after"] = 10_000  # der Port geht wegen des Locks nie auf
    result = _run(discovery_stub, process=FakeProcess(1), ready_timeout=0.05, ready_interval=0.01)
    assert result["status"] == "profile_locked"
    assert result["ok"] is False
    assert CONFIG.profile in result["detail"]
    assert "Exit-Code 1" in result["detail"]


def test_profile_locked_unterscheidet_sich_von_generischem_timeout(discovery_stub) -> None:
    """Kein genereller Timeout, wenn der Prozess erkennbar sofort starb."""
    discovery_stub["ready_after"] = 10_000
    locked = _run(discovery_stub, process=FakeProcess(1), ready_timeout=0.05, ready_interval=0.01)
    still_running = _run(discovery_stub, process=FakeProcess(None), ready_timeout=0.05, ready_interval=0.01)
    assert locked["status"] != still_running["status"]
    assert locked["status"] == "profile_locked"
    assert still_running["status"] == "not_ready"


# -- Konfigurationsfehler ----------------------------------------------------------


def test_fehlendes_profil_ist_ein_konfigurationsfehler(discovery_stub) -> None:
    discovery_stub["ready_after"] = 10_000  # Vorab-Check: Port ist zu, also nicht "already_running"
    config = BrowserConfig(
        browser="brave", process_name="brave.exe", debug_port=9222,
        browser_path=CONFIG.browser_path, profile=None,
    )
    result = asyncio.run(system_launch_browser(config=config))
    assert result["status"] == "config_error"
    assert "TV_BROWSER_PROFILE" in result["detail"]


def test_fehlender_browser_pfad_ist_ein_konfigurationsfehler(discovery_stub) -> None:
    discovery_stub["ready_after"] = 10_000
    config = BrowserConfig(
        browser="brave", process_name="brave.exe", debug_port=9222,
        browser_path=None, profile=CONFIG.profile,
    )
    result = asyncio.run(system_launch_browser(config=config))
    assert result["status"] == "config_error"
    assert "TV_BROWSER" in result["detail"]


def test_ladefehler_der_konfiguration_ist_ein_ergebnis_kein_absturz(monkeypatch) -> None:
    def explode(*_args, **_kwargs):
        raise ConfigError("Mehrere Browser gefunden: chrome; brave. Bitte TV_BROWSER setzen")

    monkeypatch.setattr(launch_module, "load_config", explode)
    result = asyncio.run(system_launch_browser({"browser": None}))
    assert result["status"] == "config_error"
    assert "TV_BROWSER" in result["detail"]
    assert result["ok"] is False


# -- Start fehlgeschlagen -----------------------------------------------------------


def test_gescheiterter_prozessstart_wird_gemeldet(discovery_stub) -> None:
    discovery_stub["ready_after"] = 10_000

    def broken_spawn(_command: list[str]):
        raise OSError("Datei nicht gefunden")

    result = asyncio.run(system_launch_browser(config=CONFIG, spawn=broken_spawn, sleep=RecordingSleep()))
    assert result["status"] == "launch_failed"
    assert result["ok"] is False


# -- Profilverzeichnis anlegen --------------------------------------------------------


def test_profilverzeichnis_wird_beim_ersten_start_angelegt(discovery_stub, tmp_path) -> None:
    discovery_stub["ready_after"] = 1
    neues_profil = tmp_path / "noch-nicht-vorhanden"
    assert not neues_profil.exists()
    config = BrowserConfig(
        browser="brave", process_name="brave.exe", debug_port=9222,
        browser_path=CONFIG.browser_path, profile=str(neues_profil),
    )
    result = asyncio.run(
        system_launch_browser(
            config=config,
            spawn=_spy_spawn(FakeProcess(None)),
            sleep=RecordingSleep(),
            ready_timeout=1.0,
            ready_interval=0.01,
        )
    )
    assert result["status"] == "ok"
    assert neues_profil.is_dir()


# -- Crash-Marker geraderuecken -------------------------------------------------


def _write_preferences(tmp_path, profile_section: dict) -> None:
    preferences = tmp_path / "Default" / "Preferences"
    preferences.parent.mkdir(parents=True, exist_ok=True)
    preferences.write_text(json.dumps({"profile": profile_section, "other": {"untouched": True}}))


def test_crash_marker_wird_von_crashed_auf_normal_korrigiert(tmp_path) -> None:
    _write_preferences(tmp_path, {"exit_type": "Crashed"})
    assert reset_crash_marker(str(tmp_path)) is True
    data = json.loads((tmp_path / "Default" / "Preferences").read_text())
    assert data["profile"]["exit_type"] == "Normal"
    assert data["other"]["untouched"] is True, "andere Felder duerfen nicht angefasst werden"


def test_crash_marker_korrigiert_exited_cleanly_false(tmp_path) -> None:
    _write_preferences(tmp_path, {"exit_type": "Normal", "exited_cleanly": False})
    assert reset_crash_marker(str(tmp_path)) is True
    data = json.loads((tmp_path / "Default" / "Preferences").read_text())
    assert data["profile"]["exited_cleanly"] is True


def test_bereits_sauberes_profil_loest_keinen_schreibzugriff_aus(tmp_path) -> None:
    _write_preferences(tmp_path, {"exit_type": "Normal"})
    preferences = tmp_path / "Default" / "Preferences"
    vorher = preferences.stat().st_mtime_ns
    assert reset_crash_marker(str(tmp_path)) is False
    assert preferences.stat().st_mtime_ns == vorher, "ein sauberes Profil wird nicht neu geschrieben"


def test_frisches_profil_ohne_preferences_datei_ist_kein_fehler(tmp_path) -> None:
    assert reset_crash_marker(str(tmp_path / "noch-nicht-vorhanden")) is False


def test_kaputte_preferences_datei_blockiert_den_start_nicht(tmp_path) -> None:
    preferences = tmp_path / "Default" / "Preferences"
    preferences.parent.mkdir(parents=True, exist_ok=True)
    preferences.write_text("{kein gueltiges JSON")
    assert reset_crash_marker(str(tmp_path)) is False


def test_launch_browser_meldet_crash_marker_korrigiert_als_nebenwirkung(discovery_stub, tmp_path) -> None:
    discovery_stub["ready_after"] = 1
    _write_preferences(tmp_path, {"exit_type": "Crashed"})
    config = BrowserConfig(
        browser="brave", process_name="brave.exe", debug_port=9222,
        browser_path=CONFIG.browser_path, profile=str(tmp_path),
    )
    result = asyncio.run(
        system_launch_browser(
            config=config,
            spawn=_spy_spawn(FakeProcess(None)),
            sleep=RecordingSleep(),
            ready_timeout=1.0,
            ready_interval=0.01,
        )
    )
    assert result["status"] == "ok"
    assert "crash_marker_korrigiert" in result["side_effects"]
    data = json.loads((tmp_path / "Default" / "Preferences").read_text())
    assert data["profile"]["exit_type"] == "Normal"
