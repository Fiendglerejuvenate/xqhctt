# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Sanitizing vor jeder JS-Injektion (Aequivalente zu `safeString`/`requireFinite`).

Beide Funktionen sind Pflicht-Durchgangsstelle fuer alles, was als Parameter in
einen `Runtime.evaluate`-Ausdruck wandert. Der Grund ist nicht nur Syntax:
NaN/Infinity koennen ueber TradingViews Cloud dauerhaft persistieren.
"""

from __future__ import annotations

import json
import math
from typing import Union

Number = Union[int, float]


def safe_string(value: str) -> str:
    """Wandelt einen Python-String in ein JS-String-Literal inklusive Anfuehrungszeichen.

    `json.dumps` mit `ensure_ascii=True` escapet neben Anfuehrungszeichen und
    Backslashes auch die JS-Zeilentrenner U+2028/U+2029, die ein naives
    Quoting in JavaScript zerreissen wuerden.
    """
    if not isinstance(value, str):
        raise TypeError(f"safe_string erwartet str, bekam {type(value).__name__}")
    return json.dumps(value, ensure_ascii=True)


def require_finite(value: Number) -> float:
    """Prueft eine Zahl auf Endlichkeit und liefert sie als float zurueck.

    `bool` wird abgewiesen, obwohl es in Python eine Zahl ist — als JS-Zahl
    gemeint ist es nie, und stillschweigend zu 0/1 zu werden verschleiert einen
    Aufruferfehler.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"require_finite erwartet eine Zahl, bekam {type(value).__name__}")
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"require_finite lehnt {value!r} ab (NaN/Infinity)")
    return number
