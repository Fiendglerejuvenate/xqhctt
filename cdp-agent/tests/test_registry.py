# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Registry-Kern: Registrierung, Pflichtfelder, dynamische Aufloesung.

Reine Python-Logik, ohne Browser — was hier gruen ist, beweist die
Verwaltung der Tool-Metadaten, nicht das Verhalten der Tools selbst.
"""

from __future__ import annotations

import asyncio
import re

import pytest
from launcher import launch as launch_module  # noqa: F401  (loest Registrierung aus)
from tools import health  # noqa: F401  (loest Registrierung aus)

from tools.registry import REGISTRY, Param, SmokeCall, ToolSpec, resolve_tool, tool


def test_tool_wird_an_genau_einer_stelle_registriert() -> None:
    """Registrierung und Metadaten entstehen in einem Aufruf."""
    private_registry: dict[str, ToolSpec] = {}

    @tool(
        name="fixture_tool",
        description="Testwerkzeug",
        side_effects="keine",
        smoke=SmokeCall(params={"value": "x"}),
        params=(Param("value", str, required=True),),
        registry=private_registry,
    )
    async def _fixture(overrides=None):
        return overrides

    assert set(private_registry) == {"fixture_tool"}
    spec = private_registry["fixture_tool"]
    assert spec.params == (Param("value", str, required=True),)
    assert spec.side_effects == "keine"
    assert spec.returns == "dict"  # Vorgabewert


def test_doppelte_registrierung_schlaegt_fehl() -> None:
    private_registry: dict[str, ToolSpec] = {}

    @tool(
        name="einmalig", description="x", side_effects="keine", smoke=SmokeCall(params={}),
        registry=private_registry,
    )
    async def _first(overrides=None):
        return {}

    with pytest.raises(ValueError, match="einmalig"):

        @tool(
            name="einmalig", description="y", side_effects="keine", smoke=SmokeCall(params={}),
            registry=private_registry,
        )
        async def _second(overrides=None):
            return {}


def test_nebenwirkungsfeld_ist_pflicht() -> None:
    """„Wenn das Feld fehlen darf, wird es fehlen.“ — es darf nicht fehlen duerfen."""
    with pytest.raises(TypeError):
        tool(name="ohne_seiteneffekt", description="x", smoke=SmokeCall(params={}))  # side_effects fehlt


def test_rauchtest_feld_ist_pflicht() -> None:
    """Dasselbe Muster wie `side_effects` -- kein Vorgabewert."""
    with pytest.raises(TypeError):
        tool(name="ohne_rauchtest", description="x", side_effects="keine")  # smoke fehlt


def test_resolve_tool_folgt_der_aktuellen_modul_bindung(monkeypatch) -> None:
    """Ein `monkeypatch.setattr(health, "system_get_health", ...)` muss auch ueber die
    Registry sichtbar werden — sonst liessen sich CLI und MCP nicht mehr mit
    denselben Fixtures mocken wie in `test_shells.py`.
    """

    async def fake(overrides=None, config=None):
        return {"fake": True}

    monkeypatch.setattr(health, "system_get_health", fake)
    resolved = resolve_tool(REGISTRY["tv_system_get_health"])
    assert resolved is fake
    assert asyncio.run(resolved()) == {"fake": True}


def test_registry_enthaelt_die_beiden_bestandstools() -> None:
    assert {"tv_system_get_health", "tv_system_launch_browser"} <= set(REGISTRY)
    assert REGISTRY["tv_system_launch_browser"].side_effects != "keine"


def test_launch_browser_meldet_sich_vom_rauchtest_ab() -> None:
    """Der erste Fall der begruendeten Abmeldung vom Rauchtest: `system_launch_browser`
    startet einen Browser und wuerde im Konformitaetslauf bei jedem Testlauf
    ein Fenster oeffnen -- deshalb meldet es sich ab, statt aufgerufen zu
    werden."""
    from tools.registry import SmokeSkip

    spec = REGISTRY["tv_system_launch_browser"]
    assert isinstance(spec.smoke, SmokeSkip)
    assert spec.smoke.reason


def test_health_check_und_ensure_ready_nehmen_am_rauchtest_teil() -> None:
    assert isinstance(REGISTRY["tv_system_get_health"].smoke, SmokeCall)
    assert isinstance(REGISTRY["tv_system_ensure_chart_session_ready"].smoke, SmokeCall)


# -- Namensschema --------------------------------------------------------------

# `tv_<bereich>_<aktion>`, durchgehend snake_case: Kleinbuchstaben und Ziffern,
# getrennt durch einzelne Unterstriche, mindestens zwei Segmente.
TOOLNAME_MUSTER = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)+$")


def test_jeder_toolname_folgt_dem_namensschema() -> None:
    """Waechter fuer neu hinzugefuegte Tools.

    Seit MCP- und CLI-Name identisch sind (`cli_name` ist entfallen), ist der
    Toolname zugleich der Kommandozeilen-Befehl -- ein Name, der aus dem
    Schema faellt, faellt damit an zwei Stellen auf einmal auf. Der Bestand
    war bei Einfuehrung dieses Tests vollstaendig konform; der Test findet
    also nichts Bestehendes, sondern haelt kuenftige Zugaenge in der Spur.
    """
    verstoesse = sorted(name for name in REGISTRY if not TOOLNAME_MUSTER.match(name))
    assert verstoesse == [], f"Toolnamen ausserhalb des Schemas: {verstoesse}"


def test_jeder_toolname_traegt_den_namespace() -> None:
    """Das `tv_`-Praefix schuetzt vor Namenskollisionen, wenn neben diesem
    Server weitere MCP-Server am selben Agenten haengen."""
    ohne_praefix = sorted(name for name in REGISTRY if not name.startswith("tv_"))
    assert ohne_praefix == [], f"Toolnamen ohne tv_-Praefix: {ohne_praefix}"
