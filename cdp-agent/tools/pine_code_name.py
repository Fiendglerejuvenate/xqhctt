# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Liest und ersetzt den **Code-Namen** eines Pine-Quelltexts -- den Titel im
`indicator("...")`/`strategy("...")`/`library("...")`-Aufruf.

Abzugrenzen vom **Editor-Namen**: so heisst das Skript in TradingViews
Bibliothek (der Eintrag im Oeffnen-Dialog). Beide duerfen auseinanderlaufen,
TradingView erlaubt das ausdruecklich -- der Chart zeigt den Code-Namen, der
Oeffnen-Dialog den Editor-Namen.

Reine Textoperation, kein Editor-/Browserzugriff.

**Die Deklaration wird GESUCHT, nicht an einer Zeilennummer erwartet**
(gemessen 02.08.2026): der Vorgaenger griff starr auf Zeile 2 zu und scheiterte
damit an jedem Skript, das TradingViews eigenem Template folgt -- dort stehen
Lizenzzeile, Copyright, Leerzeile und `//@version=6` davor, die Deklaration
sitzt in Zeile 5. Betroffen war damit praktisch jedes Skript.

**Der Titel wird in allen Schreibweisen gefunden, die
Pine erlaubt** -- in einfachen wie in doppelten Anfuehrungszeichen und als
benannter Parameter `title=` an beliebiger Stelle der Argumentliste. Vorher
verlangte das Muster hart ein doppeltes Anfuehrungszeichen an erster Position;
`strategy('Titel', ...)` (18.08.2026) und `strategy(title="Titel", ...)`
(16.08.2026) brachen deshalb mit `code_name_not_found` ab, obwohl beide einen
String-Titel tragen. Die Meldung war dabei doppelt irrefuehrend: sie schickte
den Leser in den fremden Quelltext statt ins Werkzeug.

**Was weiterhin NICHT gefunden wird:** eine ueber mehrere Zeilen umgebrochene
Deklaration -- der Titel muss auf derselben Zeile wie der Aufruf beginnen und
enden. Das ist bisher nicht aufgetreten; wichtig ist, dass die Meldung es
benennt, statt eine fehlende Deklaration zu behaupten.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

# Der Aufruf selbst -- am Zeilenanfang, damit eine auskommentierte Deklaration
# nicht getroffen wird (sonst schriebe das Tool in einen Kommentar).
_DECLARATION_HEAD = re.compile(r"^\s*(?:strategy|indicator|library)\s*\(")

# Titel als erstes, positionales Argument: der String steht direkt hinter der
# oeffnenden Klammer. Beide Anfuehrungszeichen-Arten sind in Pine gleichwertig.
_POSITIONAL_TITLE = re.compile(r"^\s*(?:strategy|indicator|library)\s*\(\s*([\"'])")

# Titel als benannter Parameter -- er darf an beliebiger Stelle der
# Argumentliste stehen (`strategy(overlay = true, title = '...')`). Die
# Rueckschau haelt `shorttitle=` und qualifizierte Namen wie `foo.title=`
# heraus, die sonst mitgetroffen wuerden.
_NAMED_TITLE = re.compile(r"(?<![\w.])title\s*=\s*([\"'])")


class _Title(NamedTuple):
    """Fundstelle eines Titels: Zeile, Zeichenbereich des Titel-INHALTS
    (ohne die Anfuehrungszeichen) und das verwendete Anfuehrungszeichen."""

    line_index: int
    start: int
    end: int
    quote: str


def escape_pine_string(value: str, quote: str = '"') -> str:
    """Escapt Backslash und das verwendete Anfuehrungszeichen fuer ein
    Pine-String-Literal. Das jeweils andere Anfuehrungszeichen bleibt
    unangetastet -- in `'...'` ist ein `"` ein gewoehnliches Zeichen."""
    return value.replace("\\", "\\\\").replace(quote, "\\" + quote)


def _string_end(line: str, start: int, quote: str) -> Optional[int]:
    """Index des schliessenden Anfuehrungszeichens, von `start` an gesucht --
    `None`, wenn der String auf dieser Zeile nicht schliesst (mehrzeilige
    Deklaration). Escape-Sequenzen (`\\"`, `\\\\`) zaehlen nicht als Ende."""
    index = start
    while index < len(line):
        char = line[index]
        if char == "\\":
            index += 2
            continue
        if char == quote:
            return index
        index += 1
    return None


def _scan_line(line: str) -> Optional[_Title]:
    """Titel-Fundstelle in EINER Zeile (ohne Zeilenende) oder `None`.
    Positional hat Vorrang: steht direkt hinter der Klammer ein String, ist
    das der Titel -- `title=` kann dann gar nicht mehr gemeint sein."""
    if not _DECLARATION_HEAD.match(line):
        return None

    match = _POSITIONAL_TITLE.match(line) or _NAMED_TITLE.search(line)
    if match is None:
        return None

    quote = match.group(1)
    start = match.end(1)
    end = _string_end(line, start, quote)
    if end is None:
        return None
    return _Title(0, start, end, quote)


def _find_declaration(source: str) -> Optional[tuple[_Title, list[str]]]:
    """Erste Zeile, die als Deklaration mit String-Titel lesbar ist --
    `(fundstelle, zeilen)` oder `None`.

    Das Zeilenende wird VOR dem Scannen abgetrennt und beim Ersetzen wieder
    angehaengt: es gehoert nicht zum durchsuchten Text, wuerde sonst aber
    verschluckt und die Deklarationszeile mit der folgenden verschmelzen
    (Defekt des Vorgaengers)."""
    lines = source.splitlines(keepends=True)
    for index, line in enumerate(lines):
        found = _scan_line(line.rstrip("\r\n"))
        if found is not None:
            return found._replace(line_index=index), lines
    return None


def read_code_name(source: str) -> Optional[str]:
    """Der Titel aus dem `indicator()`/`strategy()`/`library()`-Aufruf --
    gleich ob in einfachen oder doppelten Anfuehrungszeichen, positional oder
    als `title=`. `None`, wenn der Quelltext keine solche Deklaration traegt
    oder der Titel ueber mehrere Zeilen umgebrochen ist."""
    found = _find_declaration(source)
    if found is None:
        return None
    title, lines = found
    return lines[title.line_index].rstrip("\r\n")[title.start : title.end]


def declaration_line(source: str) -> Optional[int]:
    """1-basierte Zeilennummer der Deklaration -- `None`, wenn keine da ist.
    Nur zur Diagnose in den Rueckgaben; die Tools verlassen sich nicht
    darauf, dass sie an einer bestimmten Stelle steht."""
    found = _find_declaration(source)
    return None if found is None else found[0].line_index + 1


def replace_code_name(source: str, new_name: str) -> Optional[str]:
    """Ersetzt AUSSCHLIESSLICH den Titel in der ersten Deklarationszeile --
    alle anderen Zeilen und der Rest jener Zeile (Anfuehrungszeichen-Art,
    weitere Parameter, Zeilenende) bleiben zeichengleich. `None`, wenn keine
    Deklaration gefunden wurde."""
    found = _find_declaration(source)
    if found is None:
        return None
    title, lines = found
    line = lines[title.line_index]
    stripped = line.rstrip("\r\n")
    ending = line[len(stripped) :]
    escaped = escape_pine_string(new_name, title.quote)
    lines[title.line_index] = stripped[: title.start] + escaped + stripped[title.end :] + ending
    return "".join(lines)
