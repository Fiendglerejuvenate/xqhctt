"""Erzeugt die Tool-Referenz des Skills aus der Registry.

Der Skill unter `~/.claude/skills/ds-tv-mcp/` besteht aus drei Teilen: dem
handgeschriebenen `SKILL.md`, handgeschriebenen Ablauf-/Aufgabendateien flach
in `references/` und dieser erzeugten Referenz -- je Tool-Praefix eine Datei
unter `references/tools/` mit allen Tools der Domaene.

**Warum je Domaene eine Datei statt einer grossen:** ein Layout-Auftrag soll
nicht 35.000 Zeichen ueber alle 95 Tools laden, nur um die fuenf Layout-Tools
zu sehen. Der Ordner `references/tools/` gehoert diesem Generator
vollstaendig -- er schreibt jede Datei komplett und entfernt Dateien, deren
Domaene es nicht mehr gibt. Handgeschriebene Dateien liegen flach in
`references/` und werden hier nie geoeffnet.

**Warum erzeugt und nicht geschrieben:** eine von Hand gepflegte Liste mit
Dutzenden Eintraegen laeuft beim ersten neuen Tool aus dem Tritt und behauptet
danach etwas Falsches. Dieselbe Drift-Klasse ist in diesem Projekt mehrfach
aufgetreten. `render_domain_reference()` ist deshalb die einzige Quelle jeder
Datei, und `test_skill_reference_echt.py` haelt die abgelegten Dateien
dagegen.

Die Ausgabe ist bewusst frei von veraenderlichen Angaben (kein Datum, keine
Zaehlung ausserhalb der Registry) -- zweimal hintereinander erzeugt muss sie
bitgleich sein, sonst waere der Drift-Test nicht zu gebrauchen.

Neu erzeugen (Windows-nativ, aus dem Projektwurzel-Verzeichnis):

    cdp-agent\\.venv\\Scripts\\python.exe cdp-agent\\tests\\skill_reference.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Mapping, Optional, Sequence

# `cdp-agent/` importierbar machen -- der Ordnername traegt einen Bindestrich
# und ist damit selbst kein Paketname. Gleiche Behandlung wie in den Huellen.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from tools.registry import REGISTRY, ToolSpec, effective_params  # noqa: E402

# Der Skill liegt global im Home-Verzeichnis, nicht mehr im Projektbaum.
# Dieses Projekt liefert nur die Werkzeug-Referenz dorthin --
# `SKILL.md` selbst wird von den nutzenden Projekten gepflegt, nicht von hier.
_SKILL_UNTERPFAD = ".claude/skills/ds-tv-mcp"


def _globaler_skill_ordner() -> Path:
    """Findet den globalen Skill-Ordner -- den, aus dem Claude Code liest.

    Normalfall ist das Home dieses Prozesses; das trifft ueberall dort, wo
    Prozess und Claude Code auf derselben Seite sitzen. Auf einem Rechner, auf
    dem die Suite Windows-nativ laeuft (weil der CDP-Client neben dem Browser
    sitzen muss) und Claude Code in einer WSL-Distribution, tut es das nicht:
    das Home liegt dann in der Distribution. `wslpath` uebersetzt es in den
    Pfad, unter dem Windows es erreicht -- ohne Distributionsnamen oder
    Benutzernamen zu raten. `TV_SKILL_DIR` sticht beides, falls eine Umgebung
    in keinen der Faelle passt.
    """
    aus_der_umgebung = os.environ.get("TV_SKILL_DIR")
    if aus_der_umgebung:
        return Path(aus_der_umgebung)

    im_eigenen_home = Path.home() / ".claude" / "skills" / "ds-tv-mcp"
    if im_eigenen_home.is_dir():
        return im_eigenen_home

    try:
        fertig = subprocess.run(
            ["wsl.exe", "-e", "sh", "-lc", f'wslpath -w "$HOME/{_SKILL_UNTERPFAD}"'],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return im_eigenen_home

    uebersetzt = fertig.stdout.strip()
    if fertig.returncode == 0 and uebersetzt:
        return Path(uebersetzt)
    return im_eigenen_home


SKILL_DIR = _globaler_skill_ordner()
# Statt einer einzelnen `references/tools.md` schreibt der Generator je
# Tool-Praefix eine Datei unter `references/tools/` -- der Ordner gehoert ihm
# vollstaendig, siehe `write_tool_files()`.
TOOLS_DIR = SKILL_DIR / "references" / "tools"

# Referenzdateien ueber 100 Zeilen bekommen ein Inhaltsverzeichnis.
_TOC_SCHWELLE_ZEILEN = 100

_HEADER_TEMPLATE = """# Tool-Referenz: {domaene}

> **Erzeugt aus der Registry — nicht von Hand bearbeiten.**
> Quelle ist `cdp-agent/tools/registry.py`; erzeugt von
> `cdp-agent/tests/skill_reference.py`. Aenderungen an dieser Datei gehen beim
> naechsten Lauf verloren, und `test_skill_reference_echt.py` schlaegt fehl,
> solange sie von der Registry abweicht.

Jedes Tool steht hier unter seinem MCP-Namen. Der Name in Klammern ist der
CLI-Unterbefehl. **Veraendert** nennt die deklarierten Nebenwirkungen — was das
Tool am Zustand des Charts oder des Kontos anfasst. **Liefert** nennt, was im
`data`-Teil des Ergebnisses steht: lies es, bevor du einen zweiten Aufruf
machst, um einen Wert zu holen, den der erste schon zurueckgegeben hat.
"""

_NO_SIDE_EFFECT = "nichts"

# Der Vorgabewert von `ToolSpec.returns` -- er sagt nichts ueber die Rueckgabe
# und wird deshalb nicht gerendert (kein leerer Anhang, dieselbe Regel wie bei
# `side_effects`). Gemessen: kein Tool der Registry steht auf diesem Wert.
_NO_RETURN_INFO = "dict"


def _type_name(param_type: type) -> str:
    """Lesbarer Typname fuer die Parametertabelle."""
    return getattr(param_type, "__name__", str(param_type))


def _default_cell(spec_param) -> str:
    """Vorgabewert als Tabellenzelle — Pflichtparameter haben keinen."""
    if spec_param.required:
        return "—"
    if spec_param.default is None:
        return "`None`"
    return f"`{spec_param.default!r}`"


def _render_params(spec: ToolSpec) -> list[str]:
    # `effective_params()` statt `spec.params` -- der
    # Feldauswahl-Parameter `fields` gehoert keinem Tool, sondern dem
    # Mechanismus, und stuende sonst in keiner Zeile der Referenz.
    params = effective_params(spec)
    if not params:
        return ["Keine Parameter."]
    lines = [
        "| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |",
        "|---|---|---|---|---|",
    ]
    for param in params:
        pflicht = "ja" if param.required else "nein"
        beschreibung = param.description or "—"
        lines.append(
            f"| `{param.name}` | {_type_name(param.type)} | {pflicht} | "
            f"{_default_cell(param)} | {beschreibung} |"
        )
    return lines


def _render_tool(spec: ToolSpec) -> list[str]:
    side_effects = spec.side_effects.strip() or _NO_SIDE_EFFECT
    lines = [
        f"### `{spec.name}`",
        "",
        f"CLI: `{spec.name}`",
        "",
        spec.description,
        "",
        f"**Veraendert:** {side_effects}",
        "",
    ]
    lines.extend(_render_params(spec))
    # Rueckgabe mit rendern. Die Registry fuehrt `returns` bei jedem
    # Tool, der Renderer liess es bisher weg -- damit stand in der Referenz
    # zwar, was ein Tool tut und veraendert, aber nicht, was es zurueckgibt.
    # Gemessener Schaden (Skill-Erprobung 02.08.2026): der Agent holte sich die
    # Indikator-ID ueber einen zweiten Chart-Zugriff, weil er nicht sehen
    # konnte, dass `tv_indicator_search_add_chart` sie in `data.added` bereits
    # mitliefert.
    returns = spec.returns.strip()
    if returns and returns != _NO_RETURN_INFO:
        lines.extend(["", f"**Liefert:** {returns}"])
    lines.append("")
    return lines


def _domain_of(name: str) -> str:
    """Domaene eines Toolnamens -- das zweite Segment nach `tv_`.

    Bestimmt zugleich die Gruppierung und den Dateinamen unter
    `references/tools/` (z. B. `tv_layout_save` -> Domaene `layout` ->
    `layout.md`). Zwei Tests in `tests/test_registry.py` erzwingen das
    Namensschema `tv_<bereich>_<aktion>` -- diese Funktion setzt es voraus.
    """
    teile = name.split("_")
    if len(teile) < 2 or teile[0] != "tv":
        raise ValueError(f"Toolname ausserhalb des Schemas 'tv_<domaene>_...': {name!r}")
    return teile[1]


def group_by_domain(registry: Mapping[str, ToolSpec]) -> dict[str, list[ToolSpec]]:
    """Alle Tools der Registry, gruppiert nach Domaene und je Gruppe nach
    Namen sortiert -- Grundlage sowohl fuer den Generator als auch fuer den
    Waechter-Test."""
    gruppen: dict[str, list[ToolSpec]] = {}
    for spec in registry.values():
        gruppen.setdefault(_domain_of(spec.name), []).append(spec)
    for specs in gruppen.values():
        specs.sort(key=lambda spec: spec.name)
    return gruppen


def render_domain_reference(domain: str, specs: Sequence[ToolSpec]) -> str:
    """Die vollstaendige Referenz einer Domaene als Markdown — reine Funktion,
    kein Datei-IO. Enthaelt alle Tools von `tv_<domain>_*`, sortiert nach
    Namen. Ueberschreitet die Datei die 100-Zeilen-Schwelle, wird ihr ein
    Inhaltsverzeichnis vorangestellt."""
    specs = sorted(specs, key=lambda spec: spec.name)

    kopf = [
        _HEADER_TEMPLATE.format(domaene=domain),
        "",
        f"Enthalten: **{len(specs)} Tools** (`tv_{domain}_*`).",
        "",
    ]
    koerper: list[str] = []
    for spec in specs:
        koerper.extend(_render_tool(spec))

    ohne_verzeichnis = "\n".join(kopf + koerper).rstrip("\n") + "\n"
    if ohne_verzeichnis.count("\n") <= _TOC_SCHWELLE_ZEILEN:
        return ohne_verzeichnis

    verzeichnis = ["## Inhalt", ""]
    verzeichnis.extend(f"- `{spec.name}`" for spec in specs)
    verzeichnis.append("")
    return "\n".join(kopf + verzeichnis + koerper).rstrip("\n") + "\n"


def write_tool_files(
    registry: Optional[Mapping[str, ToolSpec]] = None, directory: Path = TOOLS_DIR
) -> list[Path]:
    """Schreibt je Domaene eine komplette Datei unter `references/tools/` und
    entfernt Dateien, deren Domaene es in der Registry nicht mehr gibt.

    `directory` gehoert dem Generator vollstaendig: jede `.md`-Datei darin
    stammt von ihm, und jede, die zu keiner aktuellen Domaene mehr passt, wird
    geloescht -- sonst bliebe eine Geisterdatei liegen. Handgeschriebene
    Dateien flach in `references/` liegen ausserhalb von `directory` und
    werden hier nie geoeffnet."""
    registry = REGISTRY if registry is None else registry
    gruppen = group_by_domain(registry)
    directory.mkdir(parents=True, exist_ok=True)

    geschrieben: list[Path] = []
    for domain, specs in gruppen.items():
        pfad = directory / f"{domain}.md"
        pfad.write_text(render_domain_reference(domain, specs), encoding="utf-8", newline="\n")
        geschrieben.append(pfad)

    aktuelle_namen = {pfad.name for pfad in geschrieben}
    for vorhanden in directory.glob("*.md"):
        if vorhanden.name not in aktuelle_namen:
            vorhanden.unlink()

    return sorted(geschrieben)


def main() -> int:
    # Import ueber die Huelle: er loest die Registrierung aller Tools aus.
    # Steht bewusst hier und nicht am Dateikopf -- als Modulimport wuerde er
    # die REGISTRY auch dann fuellen, wenn nur `render_domain_reference()` fuer
    # einen isolierten Test gebraucht wird.
    from cli import main as cli_main  # noqa: F401

    pfade = write_tool_files()
    print(f"{len(pfade)} Tool-Dateien unter {TOOLS_DIR} geschrieben ({len(REGISTRY)} Tools)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
