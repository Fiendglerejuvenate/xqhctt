# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""CLI- und MCP-Erzeugung aus der Registry: Typkonsistenz und Vollstaendigkeit.

Die fuenf Fixture-Tools sind bewusst fiktiv
und leben in einer eigenen, isolierten Registry — die echte `REGISTRY` bleibt
unberuehrt, damit `test_shells.py` weiterhin genau die zwei echten Tools zaehlt.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os

import pytest
from mcp.server.fastmcp import FastMCP

from cdp.run_lock import RunLockHeld
from cli import main as cli_main
from mcp_server import server as mcp_server_module
from tools.registry import REGISTRY, Param, SmokeCall, SmokeSkip, ToolSpec, tool
from tools.registry_adapters import apply_server_arguments, build_cli_parser, dispatch_cli, register_mcp_tools

FIXTURE_REGISTRY: dict[str, ToolSpec] = {}


@tool(
    name="fixture_string",
    description="Nimmt einen Pflicht-String entgegen",
    side_effects="keine",
    smoke=SmokeCall(params={"value": "x"}),
    params=(Param("value", str, required=True),),
    registry=FIXTURE_REGISTRY,
)
async def _string_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_number",
    description="Nimmt eine Pflicht-Zahl entgegen",
    side_effects="keine",
    smoke=SmokeCall(params={"count": 1}),
    params=(Param("count", int, required=True),),
    registry=FIXTURE_REGISTRY,
)
async def _number_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_bool",
    description="Nimmt ein optionales Bool entgegen",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    params=(Param("flag", bool, required=False, default=False),),
    registry=FIXTURE_REGISTRY,
)
async def _bool_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_list",
    description="Nimmt eine optionale Liste entgegen",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    params=(Param("tags", list, required=False, default=None),),
    registry=FIXTURE_REGISTRY,
)
async def _list_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_from_file",
    description="Nimmt einen Pflicht-Text entgegen, der auch aus einer Datei kommen darf",
    side_effects="keine",
    smoke=SmokeCall(params={"source": "x"}),
    params=(Param("source", str, required=True, from_file=True),),
    registry=FIXTURE_REGISTRY,
)
async def _from_file_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_optional",
    description="Nimmt eine optionale Zahl mit Vorgabewert entgegen",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    params=(Param("limit", int, required=False, default=50),),
    registry=FIXTURE_REGISTRY,
)
async def _optional_tool(overrides=None):
    return dict(overrides or {})


@tool(
    name="fixture_locked",
    description="Wirft immer ein belegtes Chart-Zustands-Schloss",
    side_effects="keine",
    smoke=SmokeSkip(reason="loest absichtlich einen Abbruch aus"),
    params=(),
    registry=FIXTURE_REGISTRY,
)
async def _locked_tool(overrides=None):
    raise RunLockHeld(holder_pid=4242)


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("fixture-cli", "Testparser", registry=FIXTURE_REGISTRY)


@pytest.fixture
def mcp_server_instance() -> FastMCP:
    server = FastMCP("fixture-mcp")
    register_mcp_tools(server, registry=FIXTURE_REGISTRY)
    return server


def _mcp_result(server: FastMCP, name: str, arguments: dict) -> dict:
    blocks = asyncio.run(server.call_tool(name, arguments))
    return json.loads(blocks[0].text)


# -- Parameter-Typen stimmen ueberein ---------------------------------------


def test_string_parameter_stimmt_ueber_cli_und_mcp_ueberein(cli_parser, mcp_server_instance) -> None:
    args = cli_parser.parse_args(["fixture_string", "--value", "hallo"])
    cli_result = asyncio.run(dispatch_cli("fixture_string", args, registry=FIXTURE_REGISTRY))
    assert cli_result == {"value": "hallo"}
    assert _mcp_result(mcp_server_instance, "fixture_string", {"value": "hallo"}) == cli_result


def test_zahl_parameter_wird_zur_echten_zahl(cli_parser, mcp_server_instance) -> None:
    args = cli_parser.parse_args(["fixture_number", "--count", "3"])
    assert args.count == 3 and isinstance(args.count, int)
    cli_result = asyncio.run(dispatch_cli("fixture_number", args, registry=FIXTURE_REGISTRY))
    assert cli_result == {"count": 3}
    assert _mcp_result(mcp_server_instance, "fixture_number", {"count": 3}) == cli_result


def test_bool_parameter_ueber_flag_und_vorgabewert(cli_parser, mcp_server_instance) -> None:
    ohne_flag = cli_parser.parse_args(["fixture_bool"])
    assert ohne_flag.flag is False
    mit_flag = cli_parser.parse_args(["fixture_bool", "--flag"])
    assert mit_flag.flag is True

    assert _mcp_result(mcp_server_instance, "fixture_bool", {}) == {"flag": False}
    assert _mcp_result(mcp_server_instance, "fixture_bool", {"flag": True}) == {"flag": True}


def test_listen_parameter_sammelt_mehrere_werte(cli_parser, mcp_server_instance) -> None:
    args = cli_parser.parse_args(["fixture_list", "--tags", "a", "b"])
    assert args.tags == ["a", "b"]
    cli_result = asyncio.run(dispatch_cli("fixture_list", args, registry=FIXTURE_REGISTRY))
    assert cli_result == {"tags": ["a", "b"]}
    assert _mcp_result(mcp_server_instance, "fixture_list", {"tags": ["a", "b"]}) == cli_result


def test_optionaler_parameter_liefert_denselben_vorgabewert_ueberall(
    cli_parser, mcp_server_instance
) -> None:
    """Der fuenfte Fall: kein eigener Typ, sondern der Nachweis,
    dass Registry, CLI und MCP beim Weglassen exakt denselben Vorgabewert liefern."""
    ohne = cli_parser.parse_args(["fixture_optional"])
    assert ohne.limit == 50
    cli_result = asyncio.run(dispatch_cli("fixture_optional", ohne, registry=FIXTURE_REGISTRY))
    assert cli_result == {"limit": 50}
    assert _mcp_result(mcp_server_instance, "fixture_optional", {}) == cli_result
    assert FIXTURE_REGISTRY["fixture_optional"].params[0].default == 50


# -- Belegtes Chart-Zustands-Schloss ------------------------------------------


def test_dispatch_cli_faengt_belegtes_schloss_als_chart_locked_ab(cli_parser) -> None:
    """`RunLockHeld` aus dem Tool-Koerper darf die CLI nicht mit einem
    unbehandelten Traceback verlassen -- `_invoke_tool()` uebersetzt es in
    ein reguläres Kontrakt-Ergebnis, dieselbe Form wie jeder andere
    Fehlschlag."""
    args = cli_parser.parse_args(["fixture_locked"])
    result = asyncio.run(dispatch_cli("fixture_locked", args, registry=FIXTURE_REGISTRY))
    assert result["ok"] is False
    assert result["status"] == "chart_locked"
    assert "4242" in result["data"]["detail"]


def test_mcp_handler_faengt_belegtes_schloss_als_chart_locked_ab(mcp_server_instance) -> None:
    """Dieselbe Uebersetzung fuer die MCP-Huelle -- beide Huellen laufen durch
    dieselbe `_invoke_tool()`, keine muss sie sich selbst nachbauen."""
    result = _mcp_result(mcp_server_instance, "fixture_locked", {})
    assert result["ok"] is False
    assert result["status"] == "chart_locked"
    assert "4242" in result["data"]["detail"]


# -- Keine zweite Liste ------------------------------------------------------


def _cli_command_names(parser: argparse.ArgumentParser) -> set[str]:
    subparsers_action = next(
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    )
    return set(subparsers_action.choices)


def test_cli_und_mcp_enthalten_exakt_die_registrierten_tools(cli_parser, mcp_server_instance) -> None:
    cli_names = _cli_command_names(cli_parser)
    assert cli_names == {spec.name for spec in FIXTURE_REGISTRY.values()}

    mcp_tools = asyncio.run(mcp_server_instance.list_tools())
    mcp_names = {t.name for t in mcp_tools}
    assert mcp_names == set(FIXTURE_REGISTRY)


def test_registrierte_tools_sind_ueber_beide_huellen_vollstaendig_erreichbar() -> None:
    """Gegen die **echten** Huellen — nicht gegen selbst gebaute Attrappen.

    Die CLI-Seite fragt `cli.main.build_parser()` ab (die Funktion, die auch
    `cli/main.py:main()` benutzt), die MCP-Seite den bereits im Prozess
    laufenden `mcp_server.server`. Eine von Hand verdrahtete oder gefilterte
    Huelle wuerde hier durchfallen — bei der Abnahme wurde das an beiden
    Huellen einzeln vorgefuehrt (ein Tool je Huelle entfernt, rote Ausgabe
    beobachtet, danach zurueckgestellt): ein nie beobachteter Fehlschlag
    beweist nichts.
    """
    cli_names = _cli_command_names(cli_main.build_parser())
    assert cli_names == {spec.name for spec in REGISTRY.values()}

    mcp_names = {t.name for t in asyncio.run(mcp_server_module.server.list_tools())}
    assert mcp_names == set(REGISTRY)


# -- Nebenwirkungen stehen in der MCP-Beschreibung --------------------------

DESCRIPTION_REGISTRY: dict[str, ToolSpec] = {}


@tool(
    name="fixture_mit_nebenwirkung",
    description="Tut etwas",
    side_effects="setzt das Chart-Symbol zurueck",
    smoke=SmokeCall(params={}),
    registry=DESCRIPTION_REGISTRY,
)
async def _tool_mit_nebenwirkung(overrides=None):
    return {}


@tool(
    name="fixture_ohne_nebenwirkung",
    description="Liest nur",
    side_effects="",
    smoke=SmokeCall(params={}),
    registry=DESCRIPTION_REGISTRY,
)
async def _tool_ohne_nebenwirkung(overrides=None):
    return {}


def _beschreibungen(registry: dict) -> dict[str, str]:
    """Die Beschreibungen, wie sie am echten Server-Objekt registriert sind --
    nicht aus dem Quelltext gelesen."""
    server = FastMCP("beschreibungstest")
    register_mcp_tools(server, registry=registry)
    return {t.name: t.description for t in asyncio.run(server.list_tools())}


def test_nebenwirkung_steht_in_der_mcp_beschreibung() -> None:
    """Der Agent muss VOR dem Aufruf wissen, was ein Tool veraendert."""
    beschreibungen = _beschreibungen(DESCRIPTION_REGISTRY)
    mit = beschreibungen["fixture_mit_nebenwirkung"]
    assert "Tut etwas" in mit
    assert "setzt das Chart-Symbol zurueck" in mit


def test_tool_ohne_nebenwirkung_bekommt_keinen_leeren_anhang() -> None:
    assert _beschreibungen(DESCRIPTION_REGISTRY)["fixture_ohne_nebenwirkung"] == "Liest nur"


def test_echte_tools_tragen_ihre_nebenwirkung_in_der_beschreibung() -> None:
    """Gegen den echten, im Prozess laufenden Server -- nicht gegen Attrappen."""
    beschreibungen = {
        t.name: t.description for t in asyncio.run(mcp_server_module.server.list_tools())
    }
    fehlend = [
        spec.name
        for spec in REGISTRY.values()
        if spec.side_effects.strip() and spec.side_effects.strip() not in beschreibungen[spec.name]
    ]
    assert not fehlend, f"Nebenwirkung fehlt in der MCP-Beschreibung: {fehlend}"


# -- Param.from_file: Wert aus einer Datei statt von der Kommandozeile --------
#
# Anlass (gemessen 20.08.2026): Windows begrenzt die Kommandozeile auf rund
# 32.767 Zeichen. Ein Pine-Quelltext darueber bricht den Aufruf mit
# "python.exe: Invalid argument" ab, BEVOR irgendetwas passiert -- der
# Fehlertext nennt die Ursache nicht und sieht aus wie ein kaputter Aufruf.
# Live gegengeprueft am 21.08.2026 mit 38.076 Zeichen: ueber --source
# abgebrochen, ueber --source-file durchgelaufen.


def _fixture_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "Fixtures", registry=FIXTURE_REGISTRY)


def _fixture_cli(argv: list[str]) -> dict:
    parser = _fixture_parser()
    return asyncio.run(dispatch_cli(argv[0], parser.parse_args(argv), registry=FIXTURE_REGISTRY))


def test_from_file_liest_den_wert_aus_der_datei(tmp_path) -> None:
    datei = tmp_path / "quelle.pine"
    # Umlaute mit: die Datei wird ausdruecklich als UTF-8 gelesen, nicht in der
    # Windows-Vorgabekodierung (cp1252) -- sonst zerfaellt jeder Quelltext mit
    # deutschen Kommentaren.
    datei.write_text("//@version=6\n// Fuellzeile aeoeuess\nplot(close)\n", encoding="utf-8")

    ergebnis = _fixture_cli(["fixture_from_file", "--source-file", str(datei)])

    assert ergebnis["source"] == "//@version=6\n// Fuellzeile aeoeuess\nplot(close)\n"


def test_from_file_laesst_den_direkten_wert_unveraendert(tmp_path) -> None:
    """Das Datei-Flag ist eine ZUSAETZLICHE Form, kein Ersatz -- der kurze Weg
    ueber --source muss unveraendert funktionieren."""
    ergebnis = _fixture_cli(["fixture_from_file", "--source", "plot(close)"])
    assert ergebnis["source"] == "plot(close)"


def test_from_file_weist_beide_formen_zugleich_ab(tmp_path) -> None:
    """Zwei Quellen fuer denselben Wert: es gaebe zwei Lesarten und keine davon
    ist offensichtlich -- ein klarer Fehler ist besser, als eine still gewinnen
    zu lassen (dieselbe Linie wie bei der Feldauswahl)."""
    datei = tmp_path / "quelle.pine"
    datei.write_text("aus der Datei", encoding="utf-8")

    ergebnis = _fixture_cli(
        ["fixture_from_file", "--source", "von der Zeile", "--source-file", str(datei)]
    )

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"
    assert "--source-file" in ergebnis["data"]["detail"]


def test_from_file_meldet_fehlende_pflichtangabe_mit_beiden_wegen() -> None:
    """Auf argparse-Ebene sind beide Formen optional -- sonst liesse sich die
    Datei-Variante gar nicht benutzen. Die Pflicht loest `dispatch_cli` ein,
    und die Meldung nennt BEIDE Wege, nicht nur den kurzen."""
    ergebnis = _fixture_cli(["fixture_from_file"])

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"
    assert "--source" in ergebnis["data"]["detail"]
    assert "--source-file" in ergebnis["data"]["detail"]


def test_from_file_meldet_eine_unlesbare_datei_als_parameterfehler(tmp_path) -> None:
    """Der Pfad kommt vom Aufrufer; ein Tippfehler gibt eine klare Meldung und
    keinen Stacktrace."""
    ergebnis = _fixture_cli(["fixture_from_file", "--source-file", str(tmp_path / "gibtsnicht")])

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"
    assert "nicht lesbar" in ergebnis["data"]["detail"]


def test_ohne_from_file_gibt_es_kein_datei_flag() -> None:
    """Das Datei-Flag entsteht NUR fuer Parameter, die es ausdruecklich
    tragen -- sonst waechst jede Kommandozeile um Flags, die niemand braucht."""
    parser = _fixture_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["fixture_string", "--value-file", "x"])


def test_from_file_beruehrt_das_mcp_schema_nicht() -> None:
    """Die Laengengrenze ist eine Eigenschaft der KOMMANDOZEILE. Der MCP-Weg
    kennt sie nicht und darf kein zusaetzliches Feld bekommen."""
    server = FastMCP("test")
    register_mcp_tools(server, registry=FIXTURE_REGISTRY)
    werkzeuge = {t.name: t for t in asyncio.run(server.list_tools())}
    eigenschaften = werkzeuge["fixture_from_file"].inputSchema["properties"]
    assert "source" in eigenschaften
    assert "source_file" not in eigenschaften
    assert "source-file" not in eigenschaften


# -- --tv-target: Variablensatz der .env ueber beide Huellen -----------------


def test_cli_tv_target_setzt_den_variablensatz_vor_dem_tool(cli_parser, monkeypatch) -> None:
    monkeypatch.delenv("TV_TARGET", raising=False)
    args = cli_parser.parse_args(["fixture_string", "--value", "x", "--tv-target", "prod"])
    asyncio.run(dispatch_cli("fixture_string", args, registry=FIXTURE_REGISTRY))
    assert os.environ["TV_TARGET"] == "prod"


def test_cli_ohne_tv_target_laesst_die_umgebung_unberuehrt(cli_parser, monkeypatch) -> None:
    monkeypatch.delenv("TV_TARGET", raising=False)
    args = cli_parser.parse_args(["fixture_string", "--value", "x"])
    asyncio.run(dispatch_cli("fixture_string", args, registry=FIXTURE_REGISTRY))
    assert "TV_TARGET" not in os.environ


def test_cli_lehnt_unbekannten_tv_target_ab(cli_parser) -> None:
    with pytest.raises(SystemExit):
        cli_parser.parse_args(["fixture_string", "--value", "x", "--tv-target", "test"])


def test_server_argument_tv_target_setzt_den_variablensatz(monkeypatch) -> None:
    monkeypatch.delenv("TV_TARGET", raising=False)
    apply_server_arguments(["--tv-target", "prod"])
    assert os.environ["TV_TARGET"] == "prod"
