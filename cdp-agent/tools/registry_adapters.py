"""Erzeugt CLI-Unterbefehle und MCP-Tool-Registrierungen aus der Registry.

Liegt bewusst im Kern (`tools/`), nicht in den Huellen (Architektur-Entscheidung
dieses Projekts): Die Umsetzung eines `Param`-Typs auf ein argparse-Argument
bzw. eine MCP-Funktionssignatur ist Klempnerei, keine Fachlogik — aber beide
Huellen muessten sie sonst je einmal selbst nachbauen, und genau dieses
doppelte Nachbauen ist der Riss, den dieser Aufbau schliesst („Ein Kern, zwei
Huellen“: die Huellen tragen keine eigene Logik). `cli/main.py` und
`mcp_server/server.py` rufen hier nur noch je eine Funktion auf.

**`_invoke_tool()` faengt ein belegtes Chart-Zustands-Schloss** (
`cdp.run_lock.RunLockHeld`, ausgeloest in `cdp/connection.get_client()`) fuer
beide Huellen an genau dieser einen Stelle ab: dasselbe Prinzip wie oben --
sonst muesste `cli/main.py` UND `mcp_server/server.py` je einen eigenen
try/except mitbringen. Ohne den Fang saehe die CLI einen unbehandelten
Traceback und die MCP-Antwort ein Protokollfehler statt eines regulaeren
`chart_locked`-Ergebnisses. Die Mock-Suite ruft ihre Tools mit Attrappen auf,
die `RunLockHeld` nie werfen (s. `cdp/run_lock.py`-Modulkopf) -- der Fang ist
fuer sie ein reiner No-op.

**Und `_invoke_tool()` ist die eine Stelle der Feldauswahl** (`fields`, s.
`tools/field_selection.py`): die Angabe wird vor dem Aufruf gegen die Felder des
Tools geprueft und die Antwort danach zugeschnitten. Auch das steht bewusst
hier und nicht in den Huellen -- sonst muesste jede Huelle denselben
Zuschnitt nachbauen, und die 30 betroffenen Tools muessten ihn je einzeln
aufrufen (und koennten ihn je einzeln vergessen).
"""

from __future__ import annotations

import argparse
import inspect
from typing import Mapping, Optional

from mcp.server.fastmcp import FastMCP

from cdp.run_lock import RunLockHeld
from config import TARGETS, apply_target_argument
from tools.contract import build_result
from tools.field_selection import FIELDS_PARAM_NAME, apply_selection, resolve_selection
from tools.registry import REGISTRY, Param, ToolSpec, effective_params, resolve_tool


async def _invoke_tool(spec: ToolSpec, payload: dict) -> dict:
    """Ruft das registrierte Tool auf, wendet die Feldauswahl an und uebersetzt
    ein belegtes Chart-Zustands-Schloss in ein reguläres Kontrakt-Ergebnis --
    s. Modulkopf.

    Die `fields`-Angabe wird VOR dem Aufruf aufgeloest: ein unbekannter
    Feldname faellt damit auf, ohne dass das Tool den Chart anfasst.
    """
    selection, failure = resolve_selection(spec.fields, payload.get(FIELDS_PARAM_NAME))
    if failure is not None:
        return failure
    func = resolve_tool(spec)
    try:
        result = await func(payload)
    except RunLockHeld as exc:
        return build_result(False, "chart_locked", data={"detail": str(exc)})
    return apply_selection(result, spec.fields, selection)


# -- CLI -------------------------------------------------------------------


def _cli_flag(param: Param) -> str:
    """Der Parametername als Kommandozeilen-Flag: `chart_index` -> `--chart-index`.

    Die Registry fuehrt Namen in snake_case; auf der Kommandozeile gilt die
    GNU-Konvention (kebab-case), wie sie `git`, `docker` und `kubectl` benutzen.
    Die Umwandlung passiert nur hier -- Tool-Code und MCP-Schema sehen
    weiterhin den snake_case-Namen.
    """
    return f"--{param.name.replace('_', '-')}"


def _cli_file_flag(param: Param) -> str:
    """Das Datei-Gegenstueck zum Wert-Flag: `source` -> `--source-file`."""
    return f"--{param.name.replace('_', '-')}-file"


def _cli_file_dest(param: Param) -> str:
    """Eigener Platz im Namespace, damit `dispatch_cli` beide Formen sieht und
    ihr Zusammentreffen als Fehler melden kann, statt eine still zu gewinnen."""
    return f"{param.name}__file"


def _cli_kwargs(param: Param) -> dict:
    kwargs: dict = {
        # Haelt den Wert unter dem snake_case-Namen im Namespace,
        # damit `dispatch_cli` ihn weiterhin ueber `param.name` findet.
        "dest": param.name,
        "default": param.default,
        "required": param.required,
        "help": param.description or None,
    }
    if param.type is bool:
        kwargs["action"] = argparse.BooleanOptionalAction
    elif param.type is list:
        kwargs["nargs"] = "*"
        kwargs["type"] = str
    else:
        kwargs["type"] = param.type
    return kwargs


def build_cli_parser(
    prog: str, description: str, *, registry: Optional[Mapping[str, ToolSpec]] = None
) -> argparse.ArgumentParser:
    """Ein Unterbefehl je registriertem Tool, benannt nach `ToolSpec.name`.

    `--json` ist keine Tool-Eigenschaft, sondern Darstellung — sie wird hier
    generisch fuer jeden Unterbefehl ergaenzt, nicht aus der Registry gelesen.
    """
    registry = REGISTRY if registry is None else registry
    parser = argparse.ArgumentParser(prog=prog, description=description)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for spec in registry.values():
        sub = subparsers.add_parser(spec.name, help=spec.description)
        for param in effective_params(spec):
            kwargs = _cli_kwargs(param)
            if param.from_file:
                # Traegt der Parameter laengeren Text, gibt es ihn
                # zusaetzlich als Datei-Flag (s. `Param.from_file`). Dann ist
                # KEINE der beiden Formen mehr fuer sich Pflicht -- verlangt
                # wird, dass genau eine kommt, und das prueft `dispatch_cli`.
                kwargs["required"] = False
                sub.add_argument(
                    _cli_file_flag(param),
                    dest=_cli_file_dest(param),
                    default=None,
                    # Sonst zeigt argparse den internen dest-Namen
                    # (SOURCE__FILE) im Hilfetext -- ein Implementierungsdetail
                    # auf der Kommandozeile.
                    metavar="PFAD",
                    help=(
                        f"Datei, aus der {param.name} gelesen wird (UTF-8) -- Alternative zu "
                        f"{_cli_flag(param)} fuer laengeren Text, den die Kommandozeile nicht "
                        "fasst"
                    ),
                )
            sub.add_argument(_cli_flag(param), **kwargs)
        sub.add_argument(
            "--json", action="store_true", dest="as_json", help="Ergebnis als JSON ausgeben"
        )
        # Wie `--json` keine Tool-Eigenschaft: waehlt den Variablensatz der
        # `.env` (s. `config.py`), bevor das Tool seine Konfiguration liest.
        # Nicht `--target`: den Namen tragen schon Tool-Parameter
        # (`tv_pine_copy`, `tv_pine_rename_editor_name`).
        sub.add_argument(
            "--tv-target",
            choices=TARGETS,
            default=None,
            dest="tv_target",
            help="Variablensatz der .env: dev oder prod (ohne Angabe gilt die .env)",
        )
    return parser


async def dispatch_cli(
    command: str,
    namespace: argparse.Namespace,
    *,
    registry: Optional[Mapping[str, ToolSpec]] = None,
) -> dict:
    """Fuehrt das zu `command` (= `ToolSpec.name`) passende Tool aus."""
    registry = REGISTRY if registry is None else registry
    apply_target_argument(getattr(namespace, "tv_target", None))
    spec = next(s for s in registry.values() if s.name == command)
    overrides = {
        param.name: getattr(namespace, param.name) for param in effective_params(spec)
    }

    # Parameter mit `from_file` duerfen ihren Wert aus einer Datei
    # beziehen (s. `Param.from_file`). Die Aufloesung liegt hier, an derselben
    # einen Stelle wie die kebab-case-Umsetzung -- das Tool sieht am Ende nur
    # den fertigen Wert und weiss nichts davon, woher er kam.
    for param in effective_params(spec):
        if not param.from_file:
            continue
        pfad = getattr(namespace, _cli_file_dest(param), None)
        wert = overrides.get(param.name)
        if pfad and wert is not None:
            return build_result(
                False,
                "invalid_parameter",
                data={
                    "detail": (
                        f"{_cli_flag(param)} und {_cli_file_flag(param)} zusammen angegeben -- "
                        "genau eines von beiden"
                    )
                },
            )
        if pfad:
            try:
                with open(pfad, encoding="utf-8") as datei:
                    overrides[param.name] = datei.read()
            except OSError as fehler:
                # Der Pfad kommt vom Aufrufer; ein Tippfehler darf hier eine
                # klare Meldung geben und nicht als Stacktrace hochkommen.
                return build_result(
                    False,
                    "invalid_parameter",
                    data={"detail": f"{_cli_file_flag(param)} nicht lesbar: {fehler}"},
                )
        elif param.required and wert is None:
            # Beide Formen sind auf argparse-Ebene optional (sonst koennte man
            # die Datei-Variante gar nicht benutzen) -- die Pflicht wird hier
            # eingeloest, damit die Meldung beide Wege nennt.
            return build_result(
                False,
                "invalid_parameter",
                data={
                    "detail": (
                        f"{param.name} ist Pflicht -- entweder {_cli_flag(param)} oder "
                        f"{_cli_file_flag(param)} angeben"
                    )
                },
            )

    return await _invoke_tool(spec, overrides)


# -- MCP ---------------------------------------------------------------------


def _mcp_annotation(param: Param):
    return param.type if param.required else Optional[param.type]


def _build_handler(spec: ToolSpec):
    """Erzeugt eine Funktion mit einer fuer FastMCP lesbaren Signatur.

    FastMCP liest `inspect.signature(fn)`, um das JSON-Schema zu bauen — die
    echte Funktion nimmt nur `**kwargs` entgegen, `__signature__` gibt vor,
    welche benannten Parameter FastMCP daraus ableiten soll.
    """

    async def handler(**kwargs) -> dict:
        return await _invoke_tool(spec, kwargs)

    handler.__name__ = spec.name
    handler.__signature__ = inspect.Signature(
        parameters=[
            inspect.Parameter(
                param.name,
                kind=inspect.Parameter.POSITIONAL_OR_KEYWORD,
                default=inspect.Parameter.empty if param.required else param.default,
                annotation=_mcp_annotation(param),
            )
            for param in effective_params(spec)
        ],
        return_annotation=dict,
    )
    return handler


def mcp_description(spec: ToolSpec) -> str:
    """Beschreibung plus deklarierte Nebenwirkungen.

    `side_effects` ist das wichtigste Feld des Ergebnis-Kontrakts, stand dem
    Agenten aber nur NACH dem Aufruf zur Verfuegung -- gebraucht wird es davor:
    was ein Tool am Chart oder am Konto des Nutzers anfasst, entscheidet, ob es
    ueberhaupt gerufen werden darf. Ein Tool ohne Nebenwirkung bekommt keinen
    leeren Anhang.
    """
    side_effects = spec.side_effects.strip()
    if not side_effects:
        return spec.description
    return f"{spec.description}\n\nVeraendert: {side_effects}"


def apply_server_arguments(argv: Optional[list[str]] = None) -> None:
    """Startargumente des MCP-Servers: `--tv-target` waehlt den Variablensatz
    der .env (s. `config.py`). Ein Argument statt eines `env`-Blocks, weil
    Umgebungsvariablen beim Start eines Windows-Prozesses aus WSL nicht
    mitkommen."""
    parser = argparse.ArgumentParser(prog="tv-mcp")
    parser.add_argument("--tv-target", choices=TARGETS, default=None, dest="tv_target")
    apply_target_argument(parser.parse_args(argv).tv_target)


def register_mcp_tools(server: FastMCP, *, registry: Optional[Mapping[str, ToolSpec]] = None) -> None:
    """Meldet jedes registrierte Tool unter seinem kanonischen Namen beim Server an."""
    registry = REGISTRY if registry is None else registry
    for spec in registry.values():
        server.tool(name=spec.name, description=mcp_description(spec))(_build_handler(spec))
