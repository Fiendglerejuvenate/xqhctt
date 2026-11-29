"""Feldauswahl: der Aufrufer sagt, welche Rueckgabefelder er braucht.

Die Tools lieferten ihre Rueckgabe bisher vollstaendig, ohne dass der Aufrufer
etwas abwaehlen konnte. Gemessen am 20.08.2026 ueber die Session-Transkripte:
1.242.273 Zeichen in 571 Aufrufen, einzelne Antworten ueber 46.000 Zeichen --
ein grosser Teil davon wird nie gelesen. Der Parameter `fields` schneidet das
zu, und zwar **an genau dieser einen Stelle**: `registry_adapters._invoke_tool()`
wendet ihn an, nachdem das Tool geantwortet hat. Weder `mcp_server/` noch
`cli/` tragen dafuer eigene Logik ("ein Kern, zwei Huellen").

## Die fuenf Formen und warum es genau diese sind

| `fields` | Ergebnis | Warum |
|---|---|---|
| nicht angegeben | das Standard-Set | Der Normalfall darf keine Angabe kosten. |
| `["+feld"]` | Standard-Set **plus** dieses Feld | Die im Betrieb haeufigste Frage: das Uebliche plus eine Kleinigkeit. Ohne die additive Form muesste man das ganze Standard-Set abtippen, nur um ein Feld anzuhaengen. |
| `["+diagnose"]` | Standard-Set plus alle Diagnosefelder | Beim Fehlersuchen will man den Vorgang sehen, ohne die Diagnosefelder des jeweiligen Tools auswendig zu kennen. |
| `["feld_a", "feld_b"]` | genau diese Felder | Fuer den engen Zugriff, wenn nur ein Wert gebraucht wird. |
| `["alles"]` | wirklich alles, Diagnose eingeschlossen | Wer beim Fehlersuchen `alles` sagt, kann nicht wissen, was gerade nicht mitkaeme -- deshalb kommt dort nichts weg. |

Drei Festlegungen zur Auslegung:

- **Additiv und explizit mischen geht nicht.** `["+bar_count", "symbol"]` ist
  `ok: false`. Es gaebe zwei Lesarten und keine davon ist offensichtlich -- ein
  klarer Fehler ist besser als eine Konvention, die man nachschlagen muss.
  Dasselbe gilt fuer `alles` in Gesellschaft: das Wort steht allein.
- **Fehlerantworten kennen keine Feldauswahl.** Ein `ok: false` kommt
  vollstaendig, mit `detail` und allem, was das Tool sonst mitgibt. Wer einen
  Fehlschlag vor sich hat, will alles sehen.
- **Ein unbekannter Feldname ist ein Fehler**, keine stille leere Antwort --
  und er faellt auf, BEVOR das Tool den Chart anfasst.

## Fachdatum oder Diagnose

**Fachdaten** beantworten die Frage, die gestellt wurde. **Diagnosefelder**
beschreiben den **Vorgang**, nicht den Gegenstand: Wartezeiten und
Poll-Verlaeufe, was das Tool tun musste, um lesen zu koennen, der Zustand
vorher als Wirkungsnachweis, wie der Treffer zustande kam.

**Gegenprobe:** Ein Feld, dessen Fehlen zu einer falschen Deutung der Fachdaten
fuehrt, ist Fachdatum -- auch wenn es technisch klingt (`truncated`, `capped`,
`visible`, `replay_active`). Die Einordnung steht deshalb hier im Code, an
`Field.kind`, und nicht in einer Tabelle daneben: das Tool wendet sie an,
eine externe Uebersicht bildet sie nur ab.

Hat ein Tool keine Diagnosefelder, liefert `+diagnose` das Standard-Set und
**sagt das** -- `ok: true` mit einem Eintrag in `warnings`, damit es nicht wie
ein Fehlschlag aussieht.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .contract import build_result

#: Name des Parameters -- in Registry, MCP-Schema und (kebab-case) auf der CLI.
FIELDS_PARAM_NAME = "fields"

#: Gruppenname fuer alle Diagnosefelder eines Tools.
GROUP_DIAGNOSTIC = "diagnose"
#: Schluesselwort fuer die ungefilterte Rueckgabe.
KEYWORD_ALL = "alles"

#: Die beiden Einordnungen eines Feldes (s. Modulkopf).
FACT = "fachdatum"
DIAGNOSTIC = "diagnose"


@dataclass(frozen=True)
class Field:
    """Ein abfragbares Feld eines Tools.

    `in_list` benennt die Liste im `data`-Teil, in deren Eintraegen das Feld
    steht (`tv_layout_list`: `layouts`); leer heisst, das Feld liegt direkt in
    `data`. Damit bleibt der Feldname flach -- der Aufrufer schreibt `url`, nicht
    `layouts[].url`.
    """

    name: str
    kind: str = FACT
    standard: bool = False
    in_list: str = ""


@dataclass(frozen=True)
class FieldSpec:
    """Alle abfragbaren Felder eines Tools, in der Reihenfolge der Rueckgabe."""

    fields: tuple[Field, ...]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields)

    @property
    def standard_names(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields if field.standard)

    @property
    def diagnostic_names(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields if field.kind == DIAGNOSTIC)


@dataclass(frozen=True)
class Selection:
    """Das aufgeloeste Ergebnis einer `fields`-Angabe.

    `names is None` heisst `alles` -- die Rueckgabe wird nicht angefasst.
    """

    names: Optional[tuple[str, ...]]
    warnings: tuple[str, ...] = ()


_SELECT_ALL = Selection(names=None)


def _entries(requested: Any) -> list[str]:
    """Normalisiert die Angabe auf eine Liste nicht-leerer Zeichenketten.

    Eine einzelne Zeichenkette wird als einelementige Liste gelesen: ueber MCP
    kommt `"alles"` sonst als Folge einzelner Buchstaben an und erzeugt eine
    Fehlermeldung, die niemand deuten kann.
    """
    if requested is None:
        return []
    if isinstance(requested, str):
        requested = [requested]
    if not isinstance(requested, (list, tuple)):
        return []
    return [str(entry).strip() for entry in requested if str(entry).strip()]


def _no_diagnostic_warning(spec: FieldSpec) -> str:
    return (
        f"Dieses Tool hat keine Diagnosefelder -- {GROUP_DIAGNOSTIC!r} liefert nichts "
        f"zusaetzlich. Abfragbar sind: {', '.join(spec.names)}."
    )


def resolve_selection(
    spec: Optional[FieldSpec], requested: Any
) -> tuple[Selection, Optional[dict]]:
    """Loest eine `fields`-Angabe gegen die Felder eines Tools auf.

    Liefert `(Selection, None)` oder `(Selection, Fehlerergebnis)`. Der Fehler
    ist ein fertiges Kontrakt-Ergebnis (`ok: false`) und wird von der aufrufenden
    Stelle zurueckgegeben, **ohne** das Tool ueberhaupt aufzurufen: ein Tippfehler
    im Feldnamen soll den Chart nicht anfassen.
    """
    if spec is None:
        return _SELECT_ALL, None

    entries = _entries(requested)
    if not entries:
        return Selection(names=spec.standard_names), None

    if KEYWORD_ALL in entries:
        if len(entries) > 1:
            return _SELECT_ALL, build_result(
                False,
                "fields_mixed_form",
                data={
                    "detail": (
                        f"{KEYWORD_ALL!r} steht allein und laesst sich nicht mit anderen "
                        f"Angaben mischen -- entweder {KEYWORD_ALL!r} oder eine Feldliste."
                    ),
                    "requested": entries,
                },
            )
        return _SELECT_ALL, None

    additive = [entry for entry in entries if entry.startswith("+")]
    if additive and len(additive) != len(entries):
        return _SELECT_ALL, build_result(
            False,
            "fields_mixed_form",
            data={
                "detail": (
                    "Additive (+feld) und explizite Feldnamen lassen sich nicht mischen: "
                    "entweder Standard-Set plus Zusatzfelder oder genau die genannten "
                    "Felder. Beides zugleich haette zwei Lesarten."
                ),
                "requested": entries,
                "additive": additive,
                "explicit": [entry for entry in entries if not entry.startswith("+")],
            },
        )

    selected: list[str] = list(spec.standard_names) if additive else []
    warnings: list[str] = []
    for entry in entries:
        name = entry[1:].strip() if entry.startswith("+") else entry
        if name == GROUP_DIAGNOSTIC:
            if not spec.diagnostic_names:
                warnings.append(_no_diagnostic_warning(spec))
            selected.extend(spec.diagnostic_names)
            continue
        if name not in spec.names:
            return _SELECT_ALL, build_result(
                False,
                "unknown_field",
                data={
                    "detail": (
                        f"Unbekanntes Feld {name!r}. Abfragbar sind: "
                        f"{', '.join(spec.names)} -- dazu {GROUP_DIAGNOSTIC!r} als Gruppe "
                        f"und {KEYWORD_ALL!r}."
                    ),
                    "requested": entries,
                    "known_fields": list(spec.names),
                },
            )
        selected.append(name)

    # Reihenfolge der Deklaration, keine Doppelung -- die Rueckgabe soll bei
    # gleicher Auswahl immer gleich aussehen, egal wie der Aufrufer sortiert.
    ordered = tuple(name for name in spec.names if name in set(selected))
    return Selection(names=ordered, warnings=tuple(warnings)), None


def apply_selection(result: dict, spec: Optional[FieldSpec], selection: Selection) -> dict:
    """Schneidet den `data`-Teil eines Kontrakt-Ergebnisses auf die Auswahl zu.

    Eine Fehlerantwort (`ok: false`) geht unveraendert durch -- s. Modulkopf.
    """
    if spec is None or selection.names is None:
        return result
    if not isinstance(result, dict) or not result.get("ok"):
        return result

    data = result.get("data")
    if not isinstance(data, dict):
        return result

    chosen = set(selection.names)
    projected: dict = {}
    for field in spec.fields:
        if field.name not in chosen:
            continue
        if not field.in_list:
            if field.name in data:
                projected[field.name] = data[field.name]
            continue
        entries = data.get(field.in_list)
        if not isinstance(entries, list):
            continue
        target = projected.setdefault(field.in_list, [{} for _ in entries])
        for slot, entry in zip(target, entries):
            if isinstance(entry, dict) and field.name in entry:
                slot[field.name] = entry[field.name]

    trimmed = dict(result)
    trimmed["data"] = projected
    if selection.warnings:
        trimmed["warnings"] = list(result.get("warnings") or []) + list(selection.warnings)
    return trimmed
