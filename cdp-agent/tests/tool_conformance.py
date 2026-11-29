# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Kern des Live-Konformitaetslaufs -- von zwei Stellen benutzt.

`test_tool_conformance_live.py` (echte `REGISTRY`, echter Browser) UND der
Rot-Nachweis `test_tool_conformance_guard.py` (isolierte Registry, kein
Browser) rufen dieselbe `run_conformance()` auf. Derselbe Code muss an beiden
Stellen laufen -- eine im Test nachgebaute Attrappe der Pruefung wuerde nichts
beweisen (Memory-Notiz "Waechter-Test einmal rot gesehen").

Geprueft wird bewusst nur flach: antwortet das Tool, haelt es die Kontraktform
(`ok`/`status`/`warnings`/`side_effects`/`data`), wirft es keine
Ausnahme durch. Fachliche Richtigkeit ist nicht sein Thema.

KEIN eigenes Chart-Lock hier: Die `for`-Schleife ruft
ohnehin ein Tool nach dem anderen auf, nie nebenlaeufig -- Serialisierung ist
damit bereits gegeben. Inzwischen nehmen zustandsveraendernde Tools
(`chart_set_symbol` & Co.) das Chart-Lock selbst (Kriterium dieser
Tool-Gruppe). Ein zusaetzliches Lock hier waere ein zweiter Erwerb desselben,
nicht wiedereintrittsfaehigen `asyncio.Lock` durch denselben Task -- das haengt
sich nachweislich auf (gemessen: `asyncio.wait_for(inner(), timeout=2)` liefert
TimeoutError bei verschachteltem `async with lock`). Zuvor nahm kein
registriertes Tool das Lock selbst, daher fiel das nie auf.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from tools.contract import has_contract_fields
from tools.registry import ToolSpec, SmokeSkip, resolve_tool


@dataclass
class ConformanceReport:
    """Wer wurde aufgerufen, wer wurde abgemeldet uebersprungen, wer ist durchgefallen.

    Ein Ueberspringen ist damit sichtbar, nicht still."""

    called: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)


def _shape_errors(result: object) -> list[str]:
    """Prueft die Kontraktform eines einzelnen Ergebnisses; leer == in Ordnung."""
    if not isinstance(result, dict):
        return [f"Ergebnis ist kein dict, sondern {type(result).__name__}"]
    if not has_contract_fields(result):
        return ["fehlende Kontraktschluessel (erwartet ok/status/warnings/side_effects/data)"]

    errors: list[str] = []
    if not isinstance(result["ok"], bool):
        errors.append(f"'ok' ist kein bool, sondern {type(result['ok']).__name__}")
    if not isinstance(result["status"], str):
        errors.append(f"'status' ist kein str, sondern {type(result['status']).__name__}")
    if not isinstance(result["warnings"], list):
        errors.append(f"'warnings' ist keine list, sondern {type(result['warnings']).__name__}")
    if not isinstance(result["side_effects"], list):
        errors.append(
            f"'side_effects' ist keine list, sondern {type(result['side_effects']).__name__}"
        )
    if not isinstance(result["data"], dict):
        errors.append(f"'data' ist kein dict, sondern {type(result['data']).__name__}")
    return errors


async def run_conformance(registry: Mapping[str, ToolSpec]) -> ConformanceReport:
    """Ruft jedes registrierte, nicht abgemeldete Tool einmal auf und prueft die Kontraktform.

    Seriell ueber die `for`-Schleife -- ein Tool nach dem anderen, wie
    jeder andere Zugriff auf den gemeinsamen Chart-Zustand auch, nicht
    nebenlaeufig. Ein eigenes Chart-Lock hier waere inzwischen ein
    verschachtelter Erwerb (s. Moduldocstring) -- zustandsveraendernde Tools
    sperren selbst. Ein werfendes Tool zaehlt als Fehlschlag statt den Lauf
    abzubrechen -- sonst wuerde ein spaeteres Tool nie geprueft.
    """
    report = ConformanceReport()
    for name, spec in registry.items():
        if isinstance(spec.smoke, SmokeSkip):
            report.skipped.append((name, spec.smoke.reason))
            continue
        func = resolve_tool(spec)
        try:
            result = await func(spec.smoke.params)
        except Exception as exc:  # noqa: BLE001 -- ein werfendes Tool ist der Befund selbst
            report.failures.append((name, f"wirft {type(exc).__name__}: {exc}"))
            continue
        errors = _shape_errors(result)
        if errors:
            report.failures.append((name, "; ".join(errors)))
            continue
        report.called.append(name)
    return report
