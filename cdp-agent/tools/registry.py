# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Tool-Registry — ein Tool meldet sich hier einmal an, beide Huellen lesen daraus.

Jede Funktion in `tools/` (und in `launcher/`, das denselben Kern-Status hat)
registriert sich per `@tool(...)`-Dekorator direkt an ihrer Definition. Erfasst
werden Name, Parameter (Typ und Vorgabewert), eine Kurzbeschreibung, die
Rueckgabeform, die deklarierten Nebenwirkungen und -- sofern das Tool eine
Feldauswahl fuehrt -- seine abfragbaren Felder. MCP-Server und CLI lesen
ausschliesslich `REGISTRY` — wie daraus ein Schema bzw. ein Unterbefehl wird,
steht in `registry_adapters.py`.

Bewusst **keine** Abstraktion ueber das hier Beschriebene hinaus: kein
Plugin-System, keine Laufzeit-Erweiterbarkeit, keine Schema-Versionierung
(Simplicity First).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Sequence, Union

from .field_selection import FIELDS_PARAM_NAME, FieldSpec


@dataclass(frozen=True)
class Param:
    """Ein Parameter, wie er in CLI und MCP-Schema gleichermassen auftaucht."""

    name: str
    type: type
    required: bool = False
    default: Any = None
    description: str = ""
    #: Nur fuer die CLI: bietet zusaetzlich `--<name>-file <pfad>` an, das den
    #: Wert aus einer Datei liest. Gedacht fuer Parameter, die laengeren Text
    #: tragen koennen -- Windows begrenzt die Kommandozeile auf rund 32.767
    #: Zeichen, und ein Pine-Quelltext darueber bricht den Aufruf ab, bevor
    #: irgendetwas passiert (gemessen 20.08.2026 mit 38.017 Zeichen:
    #: "python.exe: Invalid argument", ein Fehlertext, der die Ursache nicht
    #: nennt und wie ein kaputter Aufruf aussieht).
    #:
    #: Das Feld beschreibt eine Eigenschaft der KOMMANDOZEILE, nicht des Tools
    #: -- der MCP-Weg kennt keine Laengengrenze und bleibt unberuehrt. Es steht
    #: hier statt im Adapter, weil nur das Tool weiss, welcher seiner Parameter
    #: ueberhaupt lange Texte traegt; die Umsetzung liegt an einer einzigen
    #: Stelle in `registry_adapters.py`, wie bei `_cli_flag()`.
    from_file: bool = False


@dataclass(frozen=True)
class SmokeCall:
    """Rauchtest-Aufruf: Beispielparameter, mit denen der Live-Konformitaetslauf
    das Tool tatsaechlich aufruft — dieselben Overrides, die auch
    `dispatch_cli()` an das Tool durchreicht."""

    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SmokeSkip:
    """Ausdrueckliche Abmeldung vom Rauchtest-Aufruf, mit Begruendung.

    Fuer Tools, deren Aufruf im Konformitaetslauf selbst eine unerwuenschte
    Nebenwirkung haette (z. B. `tv_system_launch_browser` wuerde bei jedem Testlauf ein
    Fenster oeffnen)."""

    reason: str


@dataclass(frozen=True)
class ToolSpec:
    """Alles, was eine Huelle braucht, um ein Tool anzubieten — ohne selbst zu entscheiden."""

    name: str
    description: str
    side_effects: str
    smoke: Union[SmokeCall, SmokeSkip]
    params: tuple[Param, ...] = field(default_factory=tuple)
    returns: str = "dict"
    module: str = ""
    attr: str = ""
    #: Abfragbare Felder samt Standard-Set -- `None` heisst: dieses Tool kennt
    #: keine Feldauswahl und liefert immer alles (s. `field_selection.py`).
    fields: Optional[FieldSpec] = None


REGISTRY: dict[str, ToolSpec] = {}

# Der Feldauswahl-Parameter taucht nicht in `ToolSpec.params` auf: er gehoert
# keinem Tool, sondern dem Mechanismus. Beide Huellen holen ihn ueber
# `effective_params()` dazu -- so kann ihn kein Tool vergessen und keines
# abweichend benennen.
FIELDS_PARAM = Param(
    FIELDS_PARAM_NAME,
    list,
    description=(
        "Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set "
        "plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste "
        "von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive "
        "und explizite Angaben lassen sich nicht mischen."
    ),
)


def effective_params(spec: ToolSpec) -> tuple[Param, ...]:
    """Die Parameter, die eine Huelle anbieten muss -- Tool-Parameter plus
    `fields`, sofern das Tool eine Feldauswahl fuehrt."""
    if spec.fields is None:
        return spec.params
    return spec.params + (FIELDS_PARAM,)


def tool(
    *,
    name: str,
    description: str,
    side_effects: str,
    smoke: Union[SmokeCall, SmokeSkip],
    params: Sequence[Param] = (),
    returns: str = "dict",
    fields: Optional[FieldSpec] = None,
    registry: Optional[dict[str, ToolSpec]] = None,
) -> Callable[[Callable], Callable]:
    """Registriert die dekorierte Funktion unter `name`.

    `side_effects` hat bewusst **keinen** Vorgabewert — das Nebenwirkungsfeld
    ist Pflicht („Wenn das Feld in der Registrierung
    fehlen darf, wird es fehlen.“). `smoke` traegt dasselbe Prinzip weiter:
    entweder ein `SmokeCall` mit Beispielparametern fuer den
    Live-Konformitaetslauf, oder ein begruendetes `SmokeSkip` — ohne
    Vorgabewert, damit ein neu registriertes Tool nicht still an der Abnahme
    vorbeirutscht. `fields` ist dagegen freiwillig: ein Tool ohne Feldauswahl
    liefert weiterhin alles (s. `field_selection.py`). `registry` ist nur fuer
    isolierte Tests gedacht (fiktive
    Tools, die nicht in den echten Huellen auftauchen sollen); im Betrieb
    bleibt es unbenannt und trifft die globale `REGISTRY`.
    """
    target = REGISTRY if registry is None else registry

    def decorator(func: Callable) -> Callable:
        if name in target:
            raise ValueError(f"Tool '{name}' ist bereits registriert")
        target[name] = ToolSpec(
            name=name,
            description=description,
            side_effects=side_effects,
            smoke=smoke,
            params=tuple(params),
            returns=returns,
            fields=fields,
            module=func.__module__,
            attr=func.__name__,
        )
        return func

    return decorator


def resolve_tool(spec: ToolSpec) -> Callable[..., Any]:
    """Loest die registrierte Funktion ueber Modul und Attributname neu auf.

    Gespeichert wird nicht die Funktion selbst, sondern wo sie zu finden ist —
    damit ein `monkeypatch.setattr(health, "system_get_health", ...)` in Tests auch
    ueber die Registry sichtbar wird, egal ob der Aufruf ueber CLI, MCP oder
    direkt erfolgt.
    """
    module = sys.modules[spec.module]
    return getattr(module, spec.attr)
