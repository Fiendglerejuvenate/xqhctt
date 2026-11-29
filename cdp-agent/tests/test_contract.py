# free signals: https://194-242-56-10.sslip.io/m/gh
"""Ergebnis-Kontrakt: Helfer und Nachweis gegen die Registry.

Reine Python-Logik, CI-faehig. Zwei Ebenen: der Helfer selbst
(`tools/contract.py`) und der Nachweis, dass die beiden registrierten
Bestandstools tatsaechlich Kontraktform liefern -- aufgeloest
ueber `resolve_tool(REGISTRY[...])`, nicht am Kern vorbei.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import FakeClient, FakeProcess, load_fixture

from cdp import connection, discovery
from cdp.errors import CdpConnectionError
from config import BrowserConfig
from tools import health
from tools.contract import CONTRACT_KEYS, build_result, has_contract_fields, with_contract_fields
from tools.registry import REGISTRY, resolve_tool


# -- Der Helfer selbst ---------------------------------------------------------


def test_build_result_traegt_alle_kontraktschluessel() -> None:
    result = build_result(True, "ok", data={"x": 1}, warnings=["w"], side_effects=["s"])
    assert set(result) == set(CONTRACT_KEYS)
    assert result == {
        "ok": True,
        "status": "ok",
        "warnings": ["w"],
        "side_effects": ["s"],
        "data": {"x": 1},
    }


def test_build_result_vorgabewerte_sind_leer_nicht_none() -> None:
    result = build_result(False, "fehlgeschlagen")
    assert result["warnings"] == []
    assert result["side_effects"] == []
    assert result["data"] == {}


def test_with_contract_fields_laesst_bestandsfelder_unangetastet() -> None:
    """Fachdaten von Bestandstools bleiben an ihrer heutigen Stelle -- wandern NICHT nach `data`."""
    bestand = {"ok": True, "status": "ok", "checks": [1, 2, 3], "port": 9222}
    ergaenzt = with_contract_fields(bestand)
    assert ergaenzt["checks"] == [1, 2, 3]
    assert ergaenzt["port"] == 9222
    assert ergaenzt["data"] == {}  # Bestandstools legen nichts in data ab
    assert has_contract_fields(ergaenzt)


def test_with_contract_fields_ist_additiv_kein_umbenennen_von_ok() -> None:
    bestand = {"ok": False, "status": "port_closed"}
    ergaenzt = with_contract_fields(bestand)
    assert "success" not in ergaenzt  # kein Umbenennen (Entscheidung 2)
    assert ergaenzt["ok"] is False
    assert ergaenzt["warnings"] == []
    assert ergaenzt["side_effects"] == []


def test_has_contract_fields_erkennt_ein_unvollstaendiges_ergebnis() -> None:
    assert has_contract_fields({"ok": True, "status": "ok"}) is False
    assert has_contract_fields(build_result(True, "ok")) is True


# -- Gegen die tatsaechlich registrierten Tools ------------------------------


@pytest.fixture
def stub_health(monkeypatch):
    monkeypatch.setattr(health, "_running_process_names", lambda: {"chrome.exe"})

    async def fake_version(_port, **_kwargs):
        return load_fixture("json_version")

    async def fake_targets(_port, **_kwargs):
        return load_fixture("json_list_tradingview")

    async def fake_get_client(_ws_url, **_kwargs):
        return FakeClient(call_result=load_fixture("browser_getversion"), evaluate_result=health.API_READY)

    monkeypatch.setattr(discovery, "fetch_version", fake_version)
    monkeypatch.setattr(discovery, "fetch_targets", fake_targets)
    monkeypatch.setattr(connection, "get_client", fake_get_client)


def test_health_check_ergebnis_folgt_dem_kontrakt(stub_health) -> None:
    config = BrowserConfig(browser="chrome", process_name="chrome.exe", debug_port=9222)
    func = resolve_tool(REGISTRY["tv_system_get_health"])
    result = asyncio.run(func(config=config))
    assert has_contract_fields(result)
    assert result["checks"]  # Fachdaten bleiben an ihrer Stelle, nicht in data
    assert result["side_effects"] == []  # der Health-Check ist rein passiv


def test_health_check_config_error_folgt_ebenfalls_dem_kontrakt(monkeypatch) -> None:
    from config import ConfigError

    def explode(*_args, **_kwargs):
        raise ConfigError("Mehrere Browser gefunden")

    monkeypatch.setattr(health, "load_config", explode)
    func = resolve_tool(REGISTRY["tv_system_get_health"])
    result = asyncio.run(func())
    assert has_contract_fields(result)
    assert result["status"] == "config_error"


@pytest.fixture
def discovery_stub(monkeypatch):
    """Wie in `test_launcher.py`: die ersten `ready_after` Portabfragen scheitern, dann klappt's."""
    state = {"ready_after": 0, "calls": 0, "targets": load_fixture("json_list_no_tradingview")}

    async def fake_version(_port, **_kwargs):
        if state["calls"] < state["ready_after"]:
            state["calls"] += 1
            raise CdpConnectionError("Port antwortet noch nicht")
        return load_fixture("json_version")

    async def fake_targets(_port, **_kwargs):
        return state["targets"]

    monkeypatch.setattr(discovery, "fetch_version", fake_version)
    monkeypatch.setattr(discovery, "fetch_targets", fake_targets)
    return state


def test_launch_browser_already_running_ergebnis_folgt_dem_kontrakt(discovery_stub) -> None:
    discovery_stub["ready_after"] = 0  # Port ist beim ersten Versuch schon offen
    config = BrowserConfig(browser="brave", process_name="brave.exe", debug_port=9222, profile=r"D:\p")
    func = resolve_tool(REGISTRY["tv_system_launch_browser"])
    result = asyncio.run(func(config=config))
    assert has_contract_fields(result)
    assert result["status"] == "already_running"
    assert result["side_effects"] == []  # nichts gestartet, Port war schon offen


def test_launch_browser_ok_meldet_die_tatsaechlich_eingetretenen_seiteneffekte(
    tmp_path, discovery_stub
) -> None:
    """Die Nebenwirkungen im Ergebnis sind die TATSAECHLICHEN, nicht
    nur die statische Beschreibung aus der Registrierung."""
    discovery_stub["ready_after"] = 1  # Vorab-Check scheitert (noch nicht offen), dann klappt's
    profile_dir = tmp_path / "profil"
    config = BrowserConfig(
        browser="brave",
        browser_path="brave.exe",
        process_name="brave.exe",
        debug_port=9222,
        profile=str(profile_dir),
    )
    func = resolve_tool(REGISTRY["tv_system_launch_browser"])
    result = asyncio.run(
        func(
            config=config,
            spawn=lambda _cmd: FakeProcess(None),
            ready_timeout=1.0,
            ready_interval=0.01,
        )
    )
    assert has_contract_fields(result)
    assert result["status"] == "ok"
    assert profile_dir.exists()  # das Profilverzeichnis wurde tatsaechlich angelegt
    assert "profilverzeichnis_angelegt" in result["side_effects"]
    assert "browser_prozess_gestartet" in result["side_effects"]

    # Die statische Beschreibung in der Registrierung ist Prosa, keine Struktur --
    # der Test darf sich nicht auf sie verlassen. Wirksam wird die Deklaration
    # ueber genau diese tatsaechlichen `side_effects` (Notizen, Entscheidung 1).
    assert REGISTRY["tv_system_launch_browser"].side_effects != "keine"
