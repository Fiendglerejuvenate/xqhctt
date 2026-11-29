# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Wächter: findet Modul-Attribut-Zugriffe, die ins Leere zeigen.

Reine Python-Logik über den Quelltext der Testdateien selbst -- kein Browser,
kein Chart. Geht per AST über jede Datei unter `tests/`, verfolgt für jedes
`from tools/cdp/launcher import ...` (samt `as`-Alias), welchen Namen die
Datei damit an welches Modul bindet, und prüft jeden Zugriff der Form
`<gebundener_name>.<attribut>` -- Lesen, Schreiben (`modul.attr = ...`) und
`monkeypatch.setattr(modul, "attr", ...)` gleichermaßen -- gegen das
tatsächlich importierte Modul: existiert `<attribut>` dort nicht, ist die
Datei defekt, unabhängig davon, ob ein Live-Marker sie sonst vor der
Mock-Suite versteckt.

Bewusst ohne Namens- oder Ausnahmeliste: ein Fund ist entweder ein echter
Defekt im geprüften Test oder ein Zeichen, dass diese Logik zu grob ist --
beides ist ein Fall zum Melden, keiner zum Eintragen in eine Liste.

Nicht geprüft: Attribut-Ketten, deren Basis auf ein anderes Testmodul
zeigt (z.B. `import alert_state_guard as asg`, dann `asg.alert_read...`).
So ein Alias ist nicht "aus tools/cdp/launcher importiert" -- das Kriterium
aus dem Auftrag --, sondern verweist auf eine Testdatei, deren eigene
Importe hier nicht mitverfolgt werden.
"""

from __future__ import annotations

import ast
import importlib
import types
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TRACKED_ROOTS = ("tools", "cdp", "launcher")


class _NotTracked:
    """Sentinel: Ausdruck liegt außerhalb des zu prüfenden Bereichs."""


NOT_TRACKED = _NotTracked()


def _iter_test_files() -> list[Path]:
    return sorted(TESTS_DIR.glob("*.py"))


def _module_alias_map(tree: ast.AST) -> dict[str, str]:
    """Bildet gebundener Name -> Modul-Dotted-Path für alle Importe, die in
    dieser Datei tatsächlich ein Submodul von tools/cdp/launcher binden."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module is None or node.level != 0:
                continue
            root = node.module.split(".")[0]
            if root not in TRACKED_ROOTS:
                continue
            for alias in node.names:
                bound_name = alias.asname or alias.name
                candidate = f"{node.module}.{alias.name}"
                try:
                    importlib.import_module(candidate)
                except ImportError:
                    continue
                aliases[bound_name] = candidate
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in TRACKED_ROOTS:
                    continue
                if alias.asname:
                    try:
                        importlib.import_module(alias.name)
                    except ImportError:
                        continue
                    aliases[alias.asname] = alias.name
                else:
                    # `import tools.sub` bindet nur den Wurzelnamen `tools`;
                    # `tools.sub` selbst wird nur über die Attribut-Kette
                    # erreicht (Python hängt Submodule beim Import an ihr
                    # Elternpaket an).
                    try:
                        importlib.import_module(root)
                    except ImportError:
                        continue
                    aliases[root] = root
    return aliases


def _resolve_module(node: ast.expr, aliases: dict[str, str]):
    """Löst einen Ausdruck auf ein tatsächlich importiertes Modul auf --
    aber nur, solange JEDE Zwischenstufe der Kette selbst wieder ein Modul
    ist (z.B. `chart_common.discovery`, wo `discovery` ein echtes Submodul
    ist). Landet die Kette auf einem gewöhnlichen Wert (eine Variable, ein
    Objekt, `None`), bricht die Auflösung dort bewusst ab: dessen weitere
    Attribute sind Laufzeitzustand, keine feste Modul-Form, und ein
    `is not None`-Wächter im geprüften Code macht den Zugriff ohnehin vom
    aktuellen Wert abhängig -- das gehört nicht in eine statische Prüfung.
    Liefert NOT_TRACKED, wenn die Basis außerhalb des getrackten Bereichs
    liegt oder die Kette an einer Nicht-Modul-Stelle abbricht."""
    if isinstance(node, ast.Name):
        if node.id in aliases:
            try:
                return importlib.import_module(aliases[node.id])
            except ImportError:
                return NOT_TRACKED
        return NOT_TRACKED
    if isinstance(node, ast.Attribute):
        base = _resolve_module(node.value, aliases)
        if base is NOT_TRACKED or not hasattr(base, node.attr):
            return NOT_TRACKED
        value = getattr(base, node.attr)
        return value if isinstance(value, types.ModuleType) else NOT_TRACKED
    return NOT_TRACKED


def _module_label(obj) -> str:
    name = getattr(obj, "__name__", None)
    return name if isinstance(name, str) else repr(obj)


def _check_attribute_accesses(tree: ast.AST, aliases: dict[str, str], violations: list[str], relpath: str) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        base = _resolve_module(node.value, aliases)
        if base is NOT_TRACKED:
            continue
        if not hasattr(base, node.attr):
            violations.append(f"{relpath}:{node.lineno}: {_module_label(base)}.{node.attr} existiert nicht")


def _check_monkeypatch_calls(tree: ast.AST, aliases: dict[str, str], violations: list[str], relpath: str) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr not in ("setattr", "delattr"):
            continue
        if len(node.args) < 2:
            continue
        target_expr, name_expr = node.args[0], node.args[1]
        if not (isinstance(name_expr, ast.Constant) and isinstance(name_expr.value, str)):
            continue
        target = _resolve_module(target_expr, aliases)
        if target is NOT_TRACKED:
            continue
        attr_name = name_expr.value
        if not hasattr(target, attr_name):
            violations.append(
                f"{relpath}:{node.lineno}: monkeypatch.{func.attr}({_module_label(target)}, {attr_name!r}, ...) "
                f"-- Attribut existiert nicht im Modul"
            )


def _scan_file(path: Path) -> list[str]:
    violations: list[str] = []
    relpath = f"tests/{path.name}"
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        return [f"{relpath}: nicht parsebar ({exc})"]
    aliases = _module_alias_map(tree)
    if not aliases:
        return violations
    _check_attribute_accesses(tree, aliases, violations, relpath)
    _check_monkeypatch_calls(tree, aliases, violations, relpath)
    return violations


def test_alle_testdateien_greifen_nur_auf_tatsaechlich_vorhandene_modul_attribute_zu() -> None:
    all_violations: list[str] = []
    for path in _iter_test_files():
        all_violations.extend(_scan_file(path))

    assert not all_violations, "Modul-Attribut-Zugriff ins Leere:\n" + "\n".join(all_violations)
