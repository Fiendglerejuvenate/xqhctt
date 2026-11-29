# free signals: https://194-242-56-10.sslip.io/m/gh
"""Waechter ueber dem Skill unter `~/.claude/skills/ds-tv-mcp/`.

Zwei Bezugspunkte, beide echt -- kein nachgebautes Markdown:

1. Jede Datei unter `references/tools/` muss zeichengleich dem entsprechen,
   was `skill_reference.render_domain_reference()` aus der vollstaendig
   befuellten `REGISTRY` fuer ihre Domaene erzeugt -- dazu keine fehlende und
   keine ueberzaehlige Datei im Ordner. Ein neu registriertes Tool ohne
   Abschnitt faellt damit auf, ein Abschnitt ohne Tool ebenso, und eine von
   Hand hineingeschriebene Zeile auch.
2. Jeder im handgeschriebenen `SKILL.md` und in den handgeschriebenen
   Ablauf-/Aufgabendateien (`references/*.md`, nicht `references/tools/`)
   genannte `tv_*`-Name muss es in der Registry geben. Diese Dateien werden
   von Hand gepflegt und sind damit die Stelle, an der ein Tippfehler oder ein
   umbenanntes Tool sonst erst beim Nutzer auffiele.

Der Skill liegt global im Home-Verzeichnis und gehoert nicht zum Repo -- fehlt
er (anderer Rechner, frischer Checkout), ist das ein begruendetes Ueberspringen
mit sichtbarer Meldung, kein stilles Gruen.

**Was hier NICHT geprueft wird:** wie das `SKILL.md` und die Ablaufdateien
ihre Abschnitte, Notationen und Namensregeln schreiben. Das pflegt jedes
nutzende Projekt selbst. Dieses Projekt stellt die Werkzeuge bereit und wacht
nur darueber, dass die Toolbox stimmt -- ein Toolname, den es nicht gibt,
faellt darunter.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from cli import main as cli_main  # noqa: F401  (registriert alle echten Tools ueber die Huelle)
from tools.registry import REGISTRY

import skill_reference

SKILL_DIR = skill_reference.SKILL_DIR
SKILL_MD = SKILL_DIR / "SKILL.md"
REFERENCES_DIR = SKILL_DIR / "references"
TOOLS_DIR = skill_reference.TOOLS_DIR

# Toolnamen im Fliesstext -- mit oder ohne Backticks, aber nicht als Teil eines
# laengeren Bezeichners (`tv_pine_save` ja, `tv_pine_save_xy` als Ganzes).
_TOOL_NAME_RE = re.compile(r"\btv_[a-z0-9_]+\b")


def _read(path: Path, was: str) -> str:
    if not path.is_file():
        pytest.skip(
            f"{was} nicht gefunden ({path}) -- der Skill liegt global und gehoert "
            "nicht zum Repo, der Abgleich gegen den echten Skill wird uebersprungen"
        )
    return path.read_text(encoding="utf-8")


def _gruppen_oder_skip() -> dict[str, list]:
    """Registry-Gruppen, oder ueberspringen mit sichtbarer Meldung, wenn der
    generierte Ordner fehlt (Skill nicht auf diesem Rechner)."""
    if not TOOLS_DIR.is_dir():
        pytest.skip(
            f"references/tools nicht gefunden ({TOOLS_DIR}) -- der Skill liegt global und "
            "gehoert nicht zum Repo, der Abgleich gegen den echten Skill wird uebersprungen"
        )
    return skill_reference.group_by_domain(REGISTRY)


def _handgeschriebene_dateien() -> list[Path]:
    """Flache Markdown-Dateien in `references/`, nicht unter `references/tools/`.

    Heute (vor dem Textumzug) gibt es dort noch keine -- die
    Liste ist dann leer, und die Tests, die sie nutzen, pruefen ohne Fehler
    nur SKILL.md. Nach dem Umzug (Ablauf- und Aufgabendateien) greift der Scan
    automatisch auch auf sie."""
    if not REFERENCES_DIR.is_dir():
        return []
    # Seit 16.09.2026: `tool-index.md` ist erzeugt, nicht handgeschrieben,
    # und fuehrt absichtlich auch GEPLANTE Tools, die es in der Registry nicht
    # gibt -- sie hat ihren eigenen Waechter (`test_tool_index_echt.py`).
    return sorted(
        p for p in REFERENCES_DIR.glob("*.md") if p.is_file() and p.name != "tool-index.md"
    )


def test_tool_dateien_entsprechen_der_registry() -> None:
    """Jede Datei unter references/tools/ ist zeichengleich mit dem frisch aus
    der Registry erzeugten Render ihrer Domaene; keine Datei fehlt, keine ist
    zusaetzlich da."""
    gruppen = _gruppen_oder_skip()

    erwartete_dateien = {f"{domain}.md" for domain in gruppen}
    vorhandene_dateien = {p.name for p in TOOLS_DIR.glob("*.md")}
    assert vorhandene_dateien == erwartete_dateien, (
        f"nur erwartet: {sorted(erwartete_dateien - vorhandene_dateien)} -- "
        f"nur vorhanden: {sorted(vorhandene_dateien - erwartete_dateien)}"
    )

    for domain, specs in gruppen.items():
        pfad = TOOLS_DIR / f"{domain}.md"
        abgelegt = pfad.read_text(encoding="utf-8")
        erzeugt = skill_reference.render_domain_reference(domain, specs)
        assert abgelegt == erzeugt, (
            f"{pfad} weicht von der Registry ab -- neu erzeugen mit "
            "`cdp-agent\\.venv\\Scripts\\python.exe cdp-agent\\tests\\skill_reference.py`"
        )


def test_tool_dateien_enthalten_jedes_registrierte_tool_mit_rueckgabe() -> None:
    """Nachweis Zahl je Domaenendatei: ein Abschnitt je Tool, keiner zu viel,
    keiner zu wenig, und je Abschnitt eine `**Liefert:**`-Zeile.

    Die Gleichheitspruefung oben deckt das mit ab; diese Zahl steht daneben,
    weil sie im Fehlerfall sofort sagt, WAS fehlt, statt nur DASS die Dateien
    auseinanderlaufen. Zur Rueckgabe-Zeile: die Registry fuehrt `returns` bei
    jedem Tool, der Renderer liess es lange weg -- Gemessene Folge
    (Skill-Erprobung 02.08.2026): ein Agent holte einen Wert ueber einen
    zweiten Chart-Zugriff, den der erste Aufruf bereits mitgeliefert hatte."""
    gruppen = _gruppen_oder_skip()

    gefundene_tools: set[str] = set()
    for domain in gruppen:
        pfad = TOOLS_DIR / f"{domain}.md"
        text = pfad.read_text(encoding="utf-8")
        abschnitte = re.findall(r"^### `(tv_[a-z0-9_]+)`$", text, re.MULTILINE)
        liefert = re.findall(r"^\*\*Liefert:\*\* ", text, re.MULTILINE)
        assert len(liefert) == len(abschnitte), (
            f"{pfad}: {len(abschnitte)} Tool-Abschnitte, aber {len(liefert)} "
            "Rueckgabe-Angaben"
        )
        gefundene_tools.update(abschnitte)

    assert gefundene_tools == set(REGISTRY), (
        f"nur in Registry: {sorted(set(REGISTRY) - gefundene_tools)} -- "
        f"nur in den Tool-Dateien: {sorted(gefundene_tools - set(REGISTRY))}"
    )


def test_skill_und_handgeschriebene_dateien_nennen_nur_existierende_tools() -> None:
    """Jeder Toolname in SKILL.md und den handgeschriebenen Dateien flach in
    `references/*.md` existiert in der Registry."""
    texte = [_read(SKILL_MD, "SKILL.md")]
    texte.extend(pfad.read_text(encoding="utf-8") for pfad in _handgeschriebene_dateien())

    genannt = {name for text in texte for name in _TOOL_NAME_RE.findall(text)}
    unbekannt = genannt - set(REGISTRY)
    assert not unbekannt, (
        f"SKILL.md/references nennen Tools, die es nicht gibt: {sorted(unbekannt)}"
    )


def test_tool_texte_verweisen_nur_auf_existierende_tools() -> None:
    """Jeder Toolname, den ein Tool-Text nennt, muss es geben.

    Die Registry-Texte gehen wortgleich an den Agenten -- als MCP-Description
    und als Zeile in den Tool-Dateien. Ein Verweis auf ein umbenanntes oder
    entferntes Tool schickt ihn damit in einen Toolnamen-Fehler, und zwar an
    der Stelle, an der er gerade Rat sucht.

    Bis hierher deckte `test_skill_und_handgeschriebene_dateien_nennen_nur_existierende_tools`
    nur die handgeschriebenen Dateien ab -- die Tool-Texte selbst pruefte
    niemand. Gefunden bei der Skill-Erprobung 02.08.2026:
    `tv_indicator_search_dialog_find` verwies auf `tv_indicator_search`, das es
    seit der Namensvereinheitlichung nicht mehr gibt.
    """
    unbekannt: dict[str, list[str]] = {}
    for spec in REGISTRY.values():
        texte = [spec.description, spec.returns, spec.side_effects]
        texte.extend(param.description or "" for param in spec.params)
        genannt = {name for text in texte for name in _TOOL_NAME_RE.findall(text)}
        fehlend = sorted(genannt - set(REGISTRY))
        if fehlend:
            unbekannt[spec.name] = fehlend
    assert not unbekannt, f"Tool-Texte verweisen auf nicht existierende Tools: {unbekannt}"
