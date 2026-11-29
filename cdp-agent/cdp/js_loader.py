# free signals: https://194-242-56-10.sslip.io/m/gh
"""Laedt injizierte JS-Bausteine aus Dateien.

Die Bausteine liegen als eigene `.js`-Dateien unter `cdp/js/` -- lesbar,
diffbar, einzeln gegen einen laufenden Browser messbar. Kein mehrzeiliges
JavaScript mehr als Python-Zeichenkette im Code.

`render_js` ersetzt `__NAME__`-Platzhalter durch fertige JS-Literale. Diese
Funktion sanitisiert selbst nichts -- die Werte muessen bereits durch
`sanitize.safe_string()` bzw. `str(sanitize.require_finite(...))` gelaufen
sein, BEVOR sie hier ankommen. Das ist die einzige Stelle, an der ein
JS-Baustein ueberhaupt einen Parameter bekommt, und macht sichtbar, dass
dieser Weg immer ueber die Sanitizer fuehrt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

JS_DIR = Path(__file__).resolve().parent / "js"


def load_js(name: str, *, js_dir: Optional[Path] = None) -> str:
    """Liest einen JS-Baustein unveraendert aus `cdp/js/<name>.js`."""
    directory = js_dir if js_dir is not None else JS_DIR
    return (directory / f"{name}.js").read_text(encoding="utf-8")


def render_js(name: str, *, js_dir: Optional[Path] = None, **placeholders: str) -> str:
    """Setzt bereits sanitisierte JS-Literale fuer `__NAME__`-Platzhalter ein.

    Kein Baustein braucht das (beide Poller sind parameterlose
    Schnappschuesse) -- die Funktion steht bereit fuer Stufe B/C, die
    parametrisierte Bausteine braucht, und wird hier gegen den Sanitisierungs-
    Zwang getestet (`tests/test_js_loader.py`).
    """
    source = load_js(name, js_dir=js_dir)
    for key, value in placeholders.items():
        source = source.replace(f"__{key.upper()}__", value)
    return source
