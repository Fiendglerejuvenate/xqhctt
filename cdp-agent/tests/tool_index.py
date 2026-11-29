# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Erzeugt die Werkzeug-Uebersicht fuer den Skill und die READMEs aus `daten.js`.

`documentation/project/daten.js` ist die interne Tool-Uebersicht des Projekts
(eine Zeile JSON je Tool, gitignored). Sie fuehrt neben den gebauten auch die
geplanten Werkzeuge -- die Registry kennt nur die gebauten. Aus ihr entstehen
drei Ausgaben, alle nur mit den fuenf oeffentlichen Feldern Gruppe, Name,
Status, "was es tut" und Eigenschaften; die Arbeitsspalten (Aenderung,
Namensvorschlag, gleicher Vorgang, Feldauswahl) bleiben intern:

- `references/tool-index.md` im globalen Skill -- die Antwort auf "gibt es
  dafuer schon ein Werkzeug?", ohne Tool-Aufruf und ohne Umgebungsvariable.
- Der Tabellenblock in `README.md` (deutsch) und `README.en.md` (englisch,
  Uebersetzungen aus `tool_index_en.py`; fehlt eine, bleibt der deutsche Text
  und der Lauf meldet es).

Nur Tools mit Status `gebaut` oder `geplant` erscheinen; `entfernt` und
`verworfen` sind Projektgeschichte. `test_tool_index_echt.py` haelt die
abgelegten Dateien gegen diesen Generator und die gebauten Namen gegen die
Registry.

Neu erzeugen (Windows-nativ, aus dem Projektwurzel-Verzeichnis):
    cdp-agent\\.venv\\Scripts\\python.exe cdp-agent\\tests\\tool_index.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Sequence

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent))

from skill_reference import SKILL_DIR  # noqa: E402
from tool_index_en import GRUPPEN_EN, STATUS_EN, WAS_ES_TUT_EN  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATEN_JS = PROJECT_ROOT / "documentation" / "project" / "daten.js"
SKILL_INDEX = SKILL_DIR / "references" / "tool-index.md"
README_DE = PROJECT_ROOT / "README.md"
README_EN = PROJECT_ROOT / "README.en.md"

OEFFENTLICHE_STATUS = ("gebaut", "geplant")
_DATEN_BLOCK = re.compile(r"window\.TOOL_DATEN\s*=\s*(\[.*?\])\s*;", re.DOTALL)

MARKER = {
    "de": (
        "<!-- TOOL-TABELLE START — erzeugt aus der Tool-Übersicht des Projekts, nicht von Hand pflegen -->",
        "<!-- TOOL-TABELLE ENDE -->",
    ),
    "en": (
        "<!-- TOOL-TABLE START — generated from the project's tool overview, do not edit by hand -->",
        "<!-- TOOL-TABLE END -->",
    ),
}


def load_entries(path: Path = DATEN_JS) -> list[dict]:
    """Die oeffentlichen Eintraege aus `daten.js`, in Gruppen- und Zeilenreihenfolge."""
    treffer = _DATEN_BLOCK.search(path.read_text(encoding="utf-8"))
    if not treffer:
        raise ValueError(f"In {path} steht keine Zuweisung `window.TOOL_DATEN = [...]`")
    eintraege = [e for e in json.loads(treffer.group(1)) if e.get("status") in OEFFENTLICHE_STATUS]
    eintraege.sort(key=lambda e: (e["gruppe_nr"], e["status"] != "gebaut", e["nr"]))
    return eintraege


def _zelle(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().replace("|", "\\|") or "—"


def _gruppen(eintraege: Sequence[dict]) -> list[tuple[str, list[dict]]]:
    reihenfolge: dict[str, list[dict]] = {}
    for e in eintraege:
        reihenfolge.setdefault(e["gruppe"], []).append(e)
    return list(reihenfolge.items())


def _uebersicht(eintraege: Sequence[dict], lang: str, mit_tabelle: bool = True) -> list[str]:
    """Kopfzeile und -- fuer den Skill -- die Gruppentabelle mit den Zaehlungen."""
    zaehler = Counter(e["status"] for e in eintraege)
    gruppen = _gruppen(eintraege)
    if lang == "de":
        zeilen = [
            f"**{len(eintraege)} Werkzeuge in {len(gruppen)} Gruppen — "
            f"{zaehler['gebaut']} gebaut, {zaehler['geplant']} geplant.**",
            "",
        ]
        tabelle_kopf = "| Gruppe | gebaut | geplant |"
    else:
        zeilen = [
            f"**{len(eintraege)} tools in {len(gruppen)} groups — "
            f"{zaehler['gebaut']} built, {zaehler['geplant']} planned.**",
            "",
        ]
        tabelle_kopf = "| Group | built | planned |"
    if not mit_tabelle:
        return zeilen
    zeilen += [tabelle_kopf, "|---|---|---|"]
    for gruppe, tools in gruppen:
        c = Counter(e["status"] for e in tools)
        name = gruppe if lang == "de" else GRUPPEN_EN.get(gruppe, gruppe)
        zeilen.append(f"| {name} | {c['gebaut']} | {c['geplant']} |")
    zeilen.append("")
    return zeilen


def render_skill_index(eintraege: Sequence[dict]) -> str:
    """Die Werkzeug-Uebersicht fuer den Skill -- deutsch, mit Eigenschaften."""
    zeilen = [
        "# Werkzeug-Übersicht: gebaut und geplant",
        "",
        "> **Erzeugt aus der Tool-Übersicht des Projekts — nicht von Hand bearbeiten.**",
        "> Erzeugt von `cdp-agent/tests/tool_index.py`; `test_tool_index_echt.py`",
        "> schlägt fehl, solange diese Datei von der Quelle abweicht.",
        "",
        "Die Antwort auf „gibt es dafür schon ein Werkzeug?\". `gebaut` ist umgesetzt",
        "und steht in `references/tools/`; `geplant` ist ein Vorhaben ohne Code —",
        "eine andere Antwort als „gibt es nicht\". Such nach mehr als einem Wort,",
        "bevor du einen Mangel daraus machst: die Fähigkeit kann anders heißen.",
        "",
    ]
    zeilen.extend(_uebersicht(eintraege, "de"))
    for gruppe, tools in _gruppen(eintraege):
        zeilen += [f"## {gruppe}", "", "| Tool | Status | Was es tut | Eigenschaften |", "|---|---|---|---|"]
        for e in tools:
            zeilen.append(
                f"| `{e['name_heute']}` | {e['status']} | {_zelle(e['was_es_tut'])} | "
                f"{_zelle(e['eigenschaften'])} |"
            )
        zeilen.append("")
    return "\n".join(zeilen).rstrip("\n") + "\n"


def render_readme_block(eintraege: Sequence[dict], lang: str) -> tuple[str, list[str]]:
    """Der Block zwischen den README-Markern. Liefert daneben die Toolnamen,
    fuer die (nur englisch) keine Uebersetzung vorliegt.

    Seit 16.09.2026: eine durchgehende Tabelle statt einer je Gruppe --
    je Gruppe eine fette Kopfzeile mit Zaehlung, darunter die Spaltennamen
    fett wiederholt, dann die Tools (Status ganz rechts), dann eine Leerzeile;
    keine Gruppentabelle davor, nur die Summenzeile. Getrennte Tabellen mit
    Zwischenueberschriften ergaben im Rendering versetzte Spalten."""
    start, ende = MARKER[lang]
    de = lang == "de"
    kopf = ("Tool", "Was es tut", "Status") if de else ("Tool", "What it does", "Status")
    fehlend: list[str] = []
    zeilen = [start, ""]
    zeilen.extend(_uebersicht(eintraege, lang, mit_tabelle=False))
    zeilen += [f"| {kopf[0]} | {kopf[1]} | {kopf[2]} |", "|---|---|---|"]
    gruppen = _gruppen(eintraege)
    for i, (gruppe, tools) in enumerate(gruppen):
        c = Counter(e["status"] for e in tools)
        name = gruppe if de else GRUPPEN_EN.get(gruppe, gruppe)
        zaehlung = (
            f"{c['gebaut']} gebaut" + (f", {c['geplant']} geplant" if c["geplant"] else "")
            if de
            else f"{c['gebaut']} built" + (f", {c['geplant']} planned" if c["geplant"] else "")
        )
        zeilen.append(f"| **{name}** ({zaehlung}) | | |")
        zeilen.append(f"| **{kopf[0]}** | **{kopf[1]}** | **{kopf[2]}** |")
        for e in tools:
            tool = e["name_heute"]
            if de:
                status, text = e["status"], e["was_es_tut"]
            else:
                status = STATUS_EN[e["status"]]
                text = WAS_ES_TUT_EN.get(tool)
                if text is None:
                    fehlend.append(tool)
                    text = e["was_es_tut"]
            zeilen.append(f"| `{tool}` | {_zelle(text)} | {status} |")
        if i < len(gruppen) - 1:
            zeilen.append("| | | |")
    zeilen += ["", ende]
    return "\n".join(zeilen), fehlend


def replace_block(text: str, lang: str, block: str) -> str:
    start, ende = MARKER[lang]
    a, b = text.index(start), text.index(ende) + len(ende)
    return text[:a] + block + text[b:]


def write_all() -> list[str]:
    eintraege = load_entries()
    SKILL_INDEX.parent.mkdir(parents=True, exist_ok=True)
    SKILL_INDEX.write_text(render_skill_index(eintraege), encoding="utf-8", newline="\n")
    fehlend_gesamt: list[str] = []
    for pfad, lang in ((README_DE, "de"), (README_EN, "en")):
        block, fehlend = render_readme_block(eintraege, lang)
        pfad.write_text(replace_block(pfad.read_text(encoding="utf-8"), lang, block), encoding="utf-8", newline="\n")
        fehlend_gesamt += fehlend
    return fehlend_gesamt


def main() -> int:
    if not DATEN_JS.is_file():
        print(f"FEHLER: {DATEN_JS} nicht gefunden -- die Quelle liegt nur beim Autor")
        return 1
    fehlend = write_all()
    print(f"{SKILL_INDEX} und beide README-Bloecke geschrieben ({len(load_entries())} Tools)")
    if fehlend:
        print("Ohne englische Uebersetzung (deutscher Text uebernommen):", ", ".join(fehlend))
    return 0


if __name__ == "__main__":
    sys.exit(main())
