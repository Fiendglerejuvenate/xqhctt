# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Beide Huellen liefern dasselbe — der Grundsatz "100 % ueber beide Wege".

Die Huellen duerfen keine eigene Logik enthalten. Genau das wird hier
geprueft: der Kern wird ausgetauscht, und was MCP und CLI herausgeben, muss
Zeichen fuer Zeichen dieselbe Nutzlast sein.
"""

from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import pytest
from conftest import AGENT_ROOT

from cli import main as cli_main
from config import VARIABLES, ConfigError
from launcher import launch as launch_module
from mcp_server import server as mcp_server
from tools import ensure_ready, health
from tools.registry import REGISTRY

FAKE_RESULT = {
    "ok": False,
    "status": "port_closed",
    "browser": "brave",
    "process_name": "brave.exe",
    "port": 9222,
    "checks": [
        {"name": "browser_running", "status": "ok", "detail": "brave.exe laeuft"},
        {"name": "port_open", "status": "fail", "detail": "Port 9222 antwortet nicht"},
        {"name": "cdp_responding", "status": "skipped", "detail": "nicht geprueft"},
        {"name": "tradingview_page", "status": "skipped", "detail": "nicht geprueft"},
    ],
}

FAKE_LAUNCH_RESULT = {
    "ok": True,
    "status": "already_running",
    "browser": "brave",
    "browser_path": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "process_name": "brave.exe",
    "profile": r"D:\4_Devzone\tv-automation-profile",
    "port": 9222,
    "detail": "Port 9222 ist bereits offen und benutzbar — keine zweite Instanz gestartet.",
    "command": None,
}

# Kontrakt-Ergebnis: die Nutzdaten liegen unter `data`, nicht auf oberster Ebene.
FAKE_ENSURE_READY_RESULT = {
    "ok": True,
    "status": "ok",
    "warnings": [],
    "side_effects": ["chart_navigiert"],
    "data": {
        "browser": "brave",
        "profile": r"D:\4_Devzone\tv-automation-profile",
        "port": 9222,
        "detail": "Chartseite bereit.",
        "page_url": "https://de.tradingview.com/chart/aBcDeFgH/",
        "logged_in": True,
        "wait": {"rounds": 1, "waited_seconds": 0.4, "chart_ready": True},
    },
}


@pytest.fixture
def stubbed_core(monkeypatch):
    """Ersetzt den Kern; beide Huellen muessen genau dieses Ergebnis durchreichen."""
    calls = []

    async def fake_health_check(overrides=None, config=None):
        calls.append(overrides)
        return FAKE_RESULT

    monkeypatch.setattr(health, "system_get_health", fake_health_check)
    return calls


@pytest.fixture
def stubbed_launch_core(monkeypatch):
    """Ersetzt den Launcher-Kern; beide Huellen muessen dasselbe Ergebnis durchreichen.

    Beide Huellen loesen ueber die Registry auf (`resolve_tool`),
    die dynamisch auf `launcher.launch.system_launch_browser` zugreift — ein einziger
    Patch an der Quelle reicht deshalb fuer beide Wege.
    """
    calls = []

    async def fake_launch_browser(overrides=None, **_kwargs):
        calls.append(overrides)
        return FAKE_LAUNCH_RESULT

    monkeypatch.setattr(launch_module, "system_launch_browser", fake_launch_browser)
    return calls


def test_die_huelle_verdeckt_das_sdk_nicht() -> None:
    """Der Huellen-Ordner darf nicht `mcp` heissen — sonst verdeckt er das SDK.

    Das SDK wird als PyPI-Paket `mcp` installiert. Laege daneben ein lokales
    Paket gleichen Namens auf dem Suchpfad, importierte `mcp_server/server.py`
    sich selbst statt des SDK.
    """
    import mcp as mcp_package

    assert "site-packages" in str(Path(mcp_package.__file__))
    assert not (Path(mcp_server.__file__).parent.parent / "mcp").exists()


def test_mcp_registriert_health_check_und_launch() -> None:
    """Keine handgepflegte Liste: der MCP-Server
    registriert genau das, was in `REGISTRY` steht -- neue Tool-Gruppen wachsen
    hier automatisch mit, statt diesen Test bei jeder neuen Tool-Gruppe anzupassen."""
    tools = asyncio.run(mcp_server.server.list_tools())
    by_name = {tool.name: tool for tool in tools}
    assert set(by_name) == set(REGISTRY)
    assert "verändert keinen" in by_name["tv_system_get_health"].description
    assert "keine zweite Instanz" in by_name["tv_system_launch_browser"].description
    assert "nie ersetzt" in by_name["tv_system_ensure_chart_session_ready"].description


def test_beide_huellen_liefern_dieselbe_nutzlast(stubbed_core, capsys) -> None:
    exit_code = cli_main.main(["tv_system_get_health", "--json"])
    cli_result = json.loads(capsys.readouterr().out)

    # FastMCP verpackt das dict als JSON-Textblock.
    blocks = asyncio.run(mcp_server.server.call_tool("tv_system_get_health", {}))
    mcp_result = json.loads(blocks[0].text)

    assert cli_result == FAKE_RESULT
    assert mcp_result == FAKE_RESULT
    assert cli_result == mcp_result
    # Beide sind durch denselben Kern gegangen, keiner hat selbst gerechnet.
    assert len(stubbed_core) == 2
    # Nicht-ok schlaegt sich im Exit-Code nieder, damit Skripte es merken.
    assert exit_code == 1


def test_cli_textausgabe_zeigt_alle_vier_stufen(stubbed_core, capsys) -> None:
    cli_main.main(["tv_system_get_health"])
    output = capsys.readouterr().out
    for check in FAKE_RESULT["checks"]:
        assert check["name"] in output
    assert "port_closed" in output
    assert "brave" in output
    # Die JSON-Form traegt dieselben Zeichenketten und
    # liess den Test gruen bleiben, als der Formatierer schon unerreichbar war.
    # Geprueft wird deshalb die Form selbst: keine JSON-Klammer, sondern die
    # Statusmarken und Beschriftungen der lesbaren Fassung.
    assert not output.lstrip().startswith("{")
    assert "[ok]" in output and "[fehlt]" in output
    assert "Browser:" in output and "Status:" in output


def test_formatter_schluessel_existieren_in_der_registry() -> None:
    """Waechter: jeder Schluessel in `FORMATTERS` muss ein Toolname sein.

    Der CLI-Unterbefehl ist seit der Namenskonvention vom 01.08.2026 der
    Toolname. Ein Schluessel, der
    keinem Tool mehr entspricht, trifft nie -- der Aufruf faellt dann still auf
    die JSON-Form zurueck, ohne dass irgendetwas fehlschlaegt. Genau so ist die
    lesbare Ausgabe am 01.08.2026 unbemerkt verschwunden. Dieser Test bricht
    beim naechsten Namens-Sweep sofort.
    """
    unbekannt = [name for name in cli_main.FORMATTERS if name not in REGISTRY]
    assert unbekannt == [], f"FORMATTERS zeigt auf Namen ohne Tool: {unbekannt}"


def test_cli_textausgabe_fuer_ensure_ready(monkeypatch, capsys) -> None:
    """Die zweite lesbare Fassung -- eigener Formatierer, eigene Rueckgabeform.

    `tv_system_ensure_chart_session_ready` liefert das Kontrakt-Ergebnis mit
    Nutzdaten unter `data`; der Formatierer greift dort hinein statt auf die
    oberste Ebene wie bei Health-Check und Launcher.
    """

    async def fake_ensure_ready(overrides=None, **_kwargs):
        return FAKE_ENSURE_READY_RESULT

    monkeypatch.setattr(ensure_ready, "system_ensure_chart_session_ready", fake_ensure_ready)

    assert cli_main.main(["tv_system_ensure_chart_session_ready"]) == 0
    output = capsys.readouterr().out
    assert not output.lstrip().startswith("{")
    assert "Profil:" in output
    assert "Seite:   https://de.tradingview.com/chart/aBcDeFgH/" in output
    assert "1 Runde(n), 0.40s gewartet" in output
    assert "Login:   ja" in output
    assert "Nebenwirkungen: chart_navigiert" in output


def test_ensure_ready_json_bleibt_die_rohe_nutzlast(monkeypatch, capsys) -> None:
    """`--json` bleibt von der Textdarstellung unberuehrt."""

    async def fake_ensure_ready(overrides=None, **_kwargs):
        return FAKE_ENSURE_READY_RESULT

    monkeypatch.setattr(ensure_ready, "system_ensure_chart_session_ready", fake_ensure_ready)

    cli_main.main(["tv_system_ensure_chart_session_ready", "--json"])
    assert json.loads(capsys.readouterr().out) == FAKE_ENSURE_READY_RESULT


def test_cli_meldet_erfolg_mit_null(stubbed_core, monkeypatch, capsys) -> None:
    async def ok_health_check(overrides=None, config=None):
        return dict(FAKE_RESULT, ok=True, status="ok")

    monkeypatch.setattr(health, "system_get_health", ok_health_check)
    assert cli_main.main(["tv_system_get_health"]) == 0
    capsys.readouterr()


# -- Konfiguration liegt im Kern, nicht in den Huellen -------------------------

SHELL_SOURCES = ("cli/main.py", "mcp_server/server.py")


def _imports_and_strings(path: Path) -> tuple[set, set]:
    """Zerlegt ein Modul — geprueft wird Code, nicht Prosa in Docstrings."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports, strings = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            strings.add(node.value)
    return imports, strings


@pytest.mark.parametrize("relative", SHELL_SOURCES)
def test_huellen_enthalten_keine_konfigurationslogik(relative: str) -> None:
    """Aufgeloest wird ausschliesslich in config.load_config.

    Die Flag-Namen duerfen die Huellen kennen — das ist Oberflaeche. Die
    Umgebungsvariablen, die `.env` und die Auto-Erkennung duerfen sie nicht
    kennen; sonst entstehen zwei Wahrheiten und die Zugaenge driften auseinander.
    """
    imports, strings = _imports_and_strings(AGENT_ROOT / relative)
    assert imports.isdisjoint({"config", "browsers", "dotenv", "os"}), (
        f"{relative} importiert Konfigurationsmaschinerie: "
        f"{imports & {'config', 'browsers', 'dotenv', 'os'}}"
    )
    assert strings.isdisjoint(set(VARIABLES.values())), (
        f"{relative} nennt eine TV_-Variable selbst: {strings & set(VARIABLES.values())}"
    )


def test_beide_huellen_reichen_die_flags_roh_durch(stubbed_core) -> None:
    """Identische Angaben ergeben ueber beide Wege dieselbe Anfrage."""
    cli_main.main(["tv_system_get_health", "--browser", "brave", "--port", "9333", "--json"])
    asyncio.run(
        mcp_server.server.call_tool(
            "tv_system_get_health", {"browser": "brave", "port": "9333"}
        )
    )
    cli_overrides, mcp_overrides = stubbed_core
    assert cli_overrides == mcp_overrides
    assert cli_overrides["browser"] == "brave"
    assert cli_overrides["port"] == "9333"


def test_konfigurationsfehler_ist_ein_ergebnis_kein_absturz(monkeypatch, capsys) -> None:
    """Ueber MCP waere eine durchgereichte Ausnahme nur ein Protokollfehler."""
    def explode(*_args, **_kwargs):
        raise ConfigError("Mehrere Browser gefunden: chrome; brave. Bitte TV_BROWSER setzen")

    monkeypatch.setattr(health, "load_config", explode)

    exit_code = cli_main.main(["tv_system_get_health", "--json"])
    cli_result = json.loads(capsys.readouterr().out)
    blocks = asyncio.run(mcp_server.server.call_tool("tv_system_get_health", {}))
    mcp_result = json.loads(blocks[0].text)

    assert cli_result == mcp_result
    assert cli_result["status"] == "config_error"
    assert "TV_BROWSER" in cli_result["detail"]
    assert exit_code == 2, "Konfigurationsfehler bekommt einen eigenen Exit-Code"


# -- der Launcher ueber beide Wege ---------------------------------------------


def test_beide_huellen_liefern_dieselbe_launch_nutzlast(stubbed_launch_core, capsys) -> None:
    exit_code = cli_main.main(["tv_system_launch_browser", "--json"])
    cli_result = json.loads(capsys.readouterr().out)

    blocks = asyncio.run(mcp_server.server.call_tool("tv_system_launch_browser", {}))
    mcp_result = json.loads(blocks[0].text)

    assert cli_result == FAKE_LAUNCH_RESULT
    assert mcp_result == FAKE_LAUNCH_RESULT
    assert len(stubbed_launch_core) == 2
    # FAKE_LAUNCH_RESULT ist "already_running", also ok=True -> Exit 0.
    assert exit_code == 0


def test_cli_textausgabe_fuer_launch(stubbed_launch_core, capsys) -> None:
    """Die dritte lesbare Fassung -- ohne sie faellt auch der Launcher auf JSON zurueck."""
    assert cli_main.main(["tv_system_launch_browser"]) == 0
    output = capsys.readouterr().out
    assert not output.lstrip().startswith("{")
    assert "Browser: brave (brave.exe)  Port: 9222" in output
    assert "Status:  already_running" in output
    assert "keine zweite Instanz gestartet" in output


def test_beide_huellen_reichen_die_launch_flags_roh_durch(stubbed_launch_core) -> None:
    cli_main.main(["tv_system_launch_browser", "--browser", "brave", "--profile", r"D:\profil", "--json"])
    asyncio.run(
        mcp_server.server.call_tool(
            "tv_system_launch_browser", {"browser": "brave", "profile": r"D:\profil"}
        )
    )
    cli_overrides, mcp_overrides = stubbed_launch_core
    assert cli_overrides == mcp_overrides
    assert cli_overrides["browser"] == "brave"
    assert cli_overrides["profile"] == r"D:\profil"


def test_launch_konfigurationsfehler_ist_ein_ergebnis_kein_absturz(monkeypatch, capsys) -> None:
    """Wie beim Health-Check: eine unbrauchbare Konfiguration ist kein Absturz."""

    def explode(*_args, **_kwargs):
        raise ConfigError("TV_BROWSER_PROFILE fehlt")

    monkeypatch.setattr(launch_module, "load_config", explode)

    exit_code = cli_main.main(["tv_system_launch_browser", "--json"])
    cli_result = json.loads(capsys.readouterr().out)
    blocks = asyncio.run(mcp_server.server.call_tool("tv_system_launch_browser", {}))
    mcp_result = json.loads(blocks[0].text)

    assert cli_result == mcp_result
    assert cli_result["status"] == "config_error"
    assert "TV_BROWSER_PROFILE" in cli_result["detail"]
    assert exit_code == 2
