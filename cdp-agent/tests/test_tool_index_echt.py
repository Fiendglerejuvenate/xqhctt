# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Waechter: die erzeugte Werkzeug-Uebersicht (Skill und READMEs) entspricht
`daten.js`, und die dort als `gebaut` gefuehrten Tools sind genau die Registry.

Beides ist Drift, die still bleibt: eine Tabelle, die ein Tool weiter fuehrt,
das es nicht mehr gibt, oder eines verschweigt, das laengst gebaut ist. Fehlt
`daten.js` (die Quelle liegt nur beim Autor) oder der globale Skill, wird mit
sichtbarer Meldung uebersprungen, nicht still gruen gemeldet.
"""

from __future__ import annotations

import pytest

import tool_index
from tools.registry import REGISTRY


def _eintraege_oder_skip() -> list[dict]:
    if not tool_index.DATEN_JS.is_file():
        pytest.skip(f"{tool_index.DATEN_JS} nicht gefunden -- die Quelle liegt nur beim Autor")
    return tool_index.load_entries()


def test_gebaute_tools_in_daten_js_sind_genau_die_registry() -> None:
    from cli import main as cli_main  # noqa: F401  (Registrierung durch Import)

    gebaut = {e["name_heute"] for e in _eintraege_oder_skip() if e["status"] == "gebaut"}
    assert gebaut - set(REGISTRY) == set(), "in daten.js gebaut, aber nicht registriert"
    assert set(REGISTRY) - gebaut == set(), "registriert, aber in daten.js nicht gebaut"


def test_skill_uebersicht_entspricht_der_quelle() -> None:
    eintraege = _eintraege_oder_skip()
    if not tool_index.SKILL_INDEX.is_file():
        pytest.skip(f"{tool_index.SKILL_INDEX} nicht gefunden -- der Skill liegt global")
    abgelegt = tool_index.SKILL_INDEX.read_text(encoding="utf-8")
    assert abgelegt == tool_index.render_skill_index(eintraege), (
        "references/tool-index.md weicht ab -- neu erzeugen: python.exe cdp-agent\\tests\\tool_index.py"
    )


@pytest.mark.parametrize("pfad, lang", [(tool_index.README_DE, "de"), (tool_index.README_EN, "en")])
def test_readme_block_entspricht_der_quelle(pfad, lang) -> None:
    eintraege = _eintraege_oder_skip()
    text = pfad.read_text(encoding="utf-8")
    block, _ = tool_index.render_readme_block(eintraege, lang)
    assert block in text, f"{pfad.name}: Tabellenblock weicht ab -- neu erzeugen: python.exe cdp-agent\\tests\\tool_index.py"
