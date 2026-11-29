# free signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_lint_source_text_offline`: statische Analyse ohne Compile.

Reine Python-Logik auf einem gegebenen Quelltext -- KEIN Browserzugriff, kein
Chart-Lock, keine Nebenwirkung. Trennt `error`/`warning`/`info` korrekt
(Sweep-Befund). Portiert das Funktionswissen des JS-Vorgaengers
(`array.get/set`-Bereichspruefung, `.first()/.last()` auf moeglicherweise
leeren Arrays, `strategy.*` ohne `strategy()`-Deklaration, veraltete
Versions-Pragma) als eigenstaendige Python-Implementierung -- kein
Zeilen-fuer-Zeilen-Portieren des Codes, nur der Regeln.

Bewusst als **Heuristik** dokumentiert: Regex-basierte Analyse findet
offensichtliche Muster, ist aber keine vollstaendige Pine-Grammatik
(Simplicity First -- kein eigener Parser fuer ein Tool, das der Server-Compile
ohnehin absichert).
"""

from __future__ import annotations

import re
from typing import Optional

from .contract import build_result
from .registry import Param, SmokeCall, tool

_ARRAY_FROM_RE = re.compile(r"(\w+)\s*=\s*array\.from\(([^)]*)\)")
_ARRAY_NEW_RE = re.compile(r"(\w+)\s*=\s*array\.new(?:<\w+>|_\w+)?\((\d+)?")
_ARRAY_ACCESS_RE = re.compile(r"array\.(get|set)\(\s*(\w+)\s*,\s*(-?\d+)")
_FIRST_LAST_RE = re.compile(r"(\w+)\.(first|last)\(\)")
_VERSION_RE = re.compile(r"//@version=(\d+)")


def _find_arrays(lines: list[str]) -> dict[str, dict]:
    """Sammelt bekannte Array-Deklarationen mit Groesse (falls literal
    angegeben) -- letzte Deklaration je Name gewinnt, wie im Quelltext."""
    arrays: dict[str, dict] = {}
    for i, line in enumerate(lines):
        from_match = _ARRAY_FROM_RE.search(line)
        if from_match:
            name = from_match.group(1).strip()
            args = from_match.group(2).strip()
            size = 0 if args == "" else len(args.split(","))
            arrays[name] = {"size": size, "line": i + 1}
            continue
        new_match = _ARRAY_NEW_RE.search(line)
        if new_match:
            name = new_match.group(1).strip()
            size = int(new_match.group(2)) if new_match.group(2) is not None else None
            arrays[name] = {"size": size, "line": i + 1}
    return arrays


def _check_array_bounds(lines: list[str], arrays: dict[str, dict]) -> list[dict]:
    diagnostics = []
    for i, line in enumerate(lines):
        for match in _ARRAY_ACCESS_RE.finditer(line):
            method, arr_name, idx_str = match.group(1), match.group(2), match.group(3)
            info = arrays.get(arr_name)
            if not info or info["size"] is None:
                continue
            idx = int(idx_str)
            if idx < 0 or idx >= info["size"]:
                diagnostics.append(
                    {
                        "line": i + 1,
                        "column": match.start() + 1,
                        "message": f"array.{method}({arr_name}, {idx}) -- Index {idx} ausserhalb der Grenzen (Array-Groesse {info['size']})",
                        "severity": "error",
                    }
                )
    return diagnostics


def _check_first_last(lines: list[str], arrays: dict[str, dict]) -> list[dict]:
    diagnostics = []
    for i, line in enumerate(lines):
        for match in _FIRST_LAST_RE.finditer(line):
            arr_name, method = match.group(1), match.group(2)
            if arr_name == "array":
                continue
            info = arrays.get(arr_name)
            if info and info["size"] == 0:
                diagnostics.append(
                    {
                        "line": i + 1,
                        "column": match.start() + 1,
                        "message": f"{arr_name}.{method}() auf einem moeglicherweise leeren Array (mit Groesse 0 deklariert)",
                        "severity": "warning",
                    }
                )
    return diagnostics


def _check_strategy_declaration(lines: list[str]) -> list[dict]:
    has_strategy_decl = any(line.strip().startswith("strategy(") for line in lines)
    if has_strategy_decl:
        return []
    for i, line in enumerate(lines):
        trimmed = line.strip()
        if "strategy.entry" in trimmed or "strategy.close" in trimmed:
            return [
                {
                    "line": i + 1,
                    "column": 1,
                    "message": "strategy.entry/close verwendet, aber keine strategy()-Deklaration gefunden -- indicator() gemeint?",
                    "severity": "error",
                }
            ]
    return []


def _check_version(source: str) -> list[dict]:
    if "//@version=" not in source:
        return []
    match = _VERSION_RE.search(source)
    if not match:
        return []
    version = int(match.group(1))
    if version < 5:
        return [
            {
                "line": 1,
                "column": 1,
                "message": f"Skript verwendet Pine v{version} -- Umstieg auf v6 empfohlen",
                "severity": "info",
            }
        ]
    return []


def analyze_source(source: str) -> dict:
    """Reine Funktion -- Kern der Analyse, getrennt vom Tool-Wrapper fuer
    einfache Mock-Tests ohne Registry-Umweg."""
    lines = source.split("\n")
    arrays = _find_arrays(lines)
    diagnostics: list[dict] = []
    diagnostics.extend(_check_array_bounds(lines, arrays))
    diagnostics.extend(_check_first_last(lines, arrays))
    diagnostics.extend(_check_strategy_declaration(lines))
    diagnostics.extend(_check_version(source))
    return {"issue_count": len(diagnostics), "diagnostics": diagnostics}


@tool(
    name="tv_pine_lint_source_text_offline",
    description=(
        "Statische Analyse eines Pine-Quelltexts OHNE Compile -- reine "
        "Heuristik (Array-Zugriffe außerhalb der Grenzen als error, "
        ".first()/.last() auf möglicherweise leeren Arrays als warning, "
        "strategy.entry/close ohne strategy()-Deklaration als error, alte "
        "Versions-Pragma als info). Kein Browserzugriff, keine Nebenwirkung "
        "-- der Quelltext wird als Parameter übergeben, nicht aus dem "
        "Editor gelesen."
    ),
    side_effects="keine (reine Textanalyse, kein Browserzugriff)",
    smoke=SmokeCall(params={"source": '//@version=6\nindicator("smoke")\nplot(close)'}),
    returns="Kontrakt-Ergebnis; data trägt issue_count, diagnostics (line/column/message/severity)",
    params=(
        Param(
            "source",
            str,
            required=True,
            from_file=True,
            description="Pine-Quelltext, der analysiert werden soll",
        ),
    ),
)
async def pine_lint_source_text_offline(overrides: Optional[dict] = None) -> dict:
    overrides = overrides or {}
    source = overrides.get("source")
    if not isinstance(source, str) or not source.strip():
        return build_result(False, "invalid_parameter", data={"detail": "source ist Pflicht (nicht-leerer str)"})

    return build_result(True, "ok", data=analyze_source(source))
