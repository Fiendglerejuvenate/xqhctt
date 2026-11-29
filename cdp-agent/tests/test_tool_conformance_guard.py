# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Rot-Nachweis fuer den Live-Konformitaetslauf.

Reine Python-Logik, kein Browser noetig -- gepruefte Tools sind hier
absichtlich kontraktwidrig und ruehren nie an CDP. Benutzt wird `run_conformance()`
unveraendert aus `tool_conformance.py` -- **derselbe** Code, den auch
`test_tool_conformance_live.py` gegen die echte Registry faehrt. Eine im Test
nachgebaute Attrappe der Pruefung zaehlt nicht -- deshalb keine
eigene Kontraktpruefung hier, sondern der echte Lauf gegen eine isolierte
Registry mit einem absichtlich kaputten Tool.
"""

from __future__ import annotations

import asyncio
import sys

from tools.registry import SmokeCall, ToolSpec

from tool_conformance import run_conformance

BROKEN_REGISTRY: dict[str, ToolSpec] = {}


def _register_broken(name: str, side_effects: str, func) -> None:
    """Traegt ein Tool direkt in `BROKEN_REGISTRY` ein -- ohne den `@tool`-Dekorator,
    damit dieselbe Funktion unter mehreren Namen mit unterschiedlichem Fehlverhalten
    registrierbar ist (der Dekorator selbst ist bereits durch `test_registry.py`
    abgedeckt, hier zaehlt nur der Konformitaetslauf)."""
    BROKEN_REGISTRY[name] = ToolSpec(
        name=name,
        description="Absichtlich kontraktwidriges Testwerkzeug",
        side_effects=side_effects,
        smoke=SmokeCall(params={}),
        params=(),
        module=func.__module__,
        attr=func.__name__,
    )


async def _fehlende_kontraktschluessel(overrides=None):
    """Vergisst `warnings`/`side_effects`/`data` -- keine Kontraktform."""
    return {"ok": True, "status": "ok"}


async def _wirft_ausnahme(overrides=None):
    raise RuntimeError("dieses Tool ist absichtlich kaputt")


_register_broken("contract_violation_missing_keys", "keine", _fehlende_kontraktschluessel)
_register_broken("contract_violation_throws", "keine", _wirft_ausnahme)


def test_konformitaetslauf_faellt_bei_fehlenden_kontraktschluesseln_durch() -> None:
    """Der ECHTE Lauf (nicht nachgebaut) sieht das kaputte Tool rot.

    Vor dem Fix stand hier `assert report.failures == []` -- das schlug wirklich
    fehl. Die jetzige
    Assertion ist die endgueltige, gruene Fassung: sie prueft nicht nur "es gibt
    einen Fehlschlag", sondern dass er GENAU das kaputte Tool trifft und den
    tatsaechlichen Grund benennt -- eine Attrappe, die immer failures liefert,
    wuerde hier durchfallen.
    """
    registry = {"contract_violation_missing_keys": BROKEN_REGISTRY["contract_violation_missing_keys"]}
    report = asyncio.run(run_conformance(registry))

    assert report.called == [], report.called
    assert len(report.failures) == 1, report.failures
    failed_name, reason = report.failures[0]
    assert failed_name == "contract_violation_missing_keys"
    assert "fehlende Kontraktschluessel" in reason, reason


def test_konformitaetslauf_faengt_eine_werfende_ausnahme_als_fehlschlag() -> None:
    """Ein Tool, das eine Ausnahme durchwirft, ist ebenso ein Kontraktbruch
    ("wirft es nichts durch") -- nicht nur eine falsche Rueckgabeform."""
    registry = {"contract_violation_throws": BROKEN_REGISTRY["contract_violation_throws"]}
    report = asyncio.run(run_conformance(registry))

    assert report.called == [], report.called
    assert len(report.failures) == 1, report.failures
    failed_name, reason = report.failures[0]
    assert failed_name == "contract_violation_throws"
    assert "RuntimeError" in reason, reason
    assert "dieses Tool ist absichtlich kaputt" in reason, reason


def test_konformitaetslauf_gegen_ein_korrektes_tool_bleibt_gruen() -> None:
    """Gegenprobe: derselbe Lauf gegen ein kontrakttreues Tool meldet keinen Fehlschlag --
    der Wächter schlaegt nicht pauschal an, sondern gezielt am Kontraktbruch."""

    async def korrekt(overrides=None):
        return {"ok": True, "status": "ok", "warnings": [], "side_effects": [], "data": {}}

    registry = {
        "fixture_korrekt": ToolSpec(
            name="fixture_korrekt",
            description="Kontrakttreues Testwerkzeug",
            side_effects="keine",
            smoke=SmokeCall(params={}),
            params=(),
            module=korrekt.__module__,
            attr=korrekt.__name__,
        )
    }
    # `resolve_tool` loest ueber `sys.modules[module].attr` auf -- die lokale
    # Closure ist im Testmodul nicht unter ihrem Namen sichtbar, deshalb hier
    # ans Testmodul gehaengt (analog `test_resolve_tool_folgt_der_aktuellen_
    # modul_bindung` in `test_registry.py`).
    setattr(sys.modules[__name__], "korrekt", korrekt)

    report = asyncio.run(run_conformance(registry))
    assert report.failures == [], report.failures
    assert report.called == ["fixture_korrekt"]
