"""Generischer Live-Konformitaetslauf.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
jedes registrierte, nicht abgemeldete Tool im echten Browser antwortet und die
Kontraktform haelt. Fachliche Richtigkeit (z. B. "setzt `chart_set_symbol`
wirklich das richtige Symbol") bleibt Sache der gruppeneigenen Live-Tests
jeder kuenftigen Tool-Gruppe -- dieser Lauf ist der Boden darunter, kein Ersatz
dafuer.

`run_conformance()` selbst lebt in `tool_conformance.py` und wird unveraendert
auch vom Rot-Nachweis (`test_tool_conformance_guard.py`, isolierte Registry,
kein Browser) benutzt -- derselbe Code an beiden Stellen, keine Attrappe hier.

Der Live-Zustandsschutz (`protected_chart_state`) laeuft mit,
obwohl kein heute registriertes Tool den Chart-Zustand im Rauchtest-Aufruf
tatsaechlich veraendert (`tv_system_get_health` ist passiv, `tv_system_ensure_chart_session_ready` trifft
in der bereits warmen Sitzung den No-op-Pfad, `tv_system_launch_browser` ist
abgemeldet) -- Stufe B wird echte Chart-Tools mit smoke-Aufrufen bringen, die
den Zustand sehr wohl anfassen; die Absicherung hier dogfoodet das schon
jetzt, statt sie erst nachzuruesten.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_tool_conformance_live.py
"""

from __future__ import annotations

import asyncio
import logging

import pytest

from cli import main as cli_main  # noqa: F401 -- registriert alle echten Tools ueber die Huelle
from tools.registry import REGISTRY

from tool_conformance import run_conformance

pytestmark = pytest.mark.live

logger = logging.getLogger(__name__)


def test_live_konformitaetslauf_gegen_alle_registrierten_tools(protected_chart_state) -> None:
    """Jedes nicht abgemeldete Tool wird aufgerufen und
    haelt die Kontraktform; Aufruf und Ueberspringen stehen sichtbar im Bericht."""

    async def scenario() -> None:
        report = await run_conformance(REGISTRY)
        logger.info("Konformitaetslauf aufgerufen: %s", report.called)
        logger.info("Konformitaetslauf uebersprungen: %s", report.skipped)
        assert report.failures == [], report.failures
        assert report.called, "kein einziges Tool wurde aufgerufen -- Registry leer?"
        # Das Uebersprungene ist benannt, nicht nur abwesend.
        skipped_names = {name for name, _reason in report.skipped}
        assert "tv_system_launch_browser" in skipped_names, report.skipped
        for _name, reason in report.skipped:
            assert reason, "eine Abmeldung ohne Begruendung ist keine Abmeldung"

    asyncio.run(scenario())


def test_live_konformitaetslauf_deckt_exakt_die_registrierten_tools_ab(
    protected_chart_state,
) -> None:
    """Aufgerufene plus uebersprungene Tools ergeben zusammen die volle Registry --
    kein Tool faellt still durchs Raster (weder aufgerufen noch als uebersprungen
    vermerkt)."""

    async def scenario() -> None:
        report = await run_conformance(REGISTRY)
        seen = set(report.called) | {name for name, _reason in report.skipped}
        assert seen == set(REGISTRY), (seen, set(REGISTRY))

    asyncio.run(scenario())
