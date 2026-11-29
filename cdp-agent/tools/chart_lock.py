# free signals: https://194-242-56-10.sslip.io/m/gh
"""Chart-Lock: eine Warteschlange fuer alle Zugriffe auf den gemeinsamen Chart-Zustand.

Es gibt einen Chart-Zustand, nicht zwei. Ein Tool, das Symbol, Timeframe
oder Sichtbereich aendert -- auch scheinbar lesend wie
`data_get_symbol_quote_by_chart_switch`, das bei Fremdsymbolen real das
Symbol wechselt und im `finally` zurueckstellt -- nimmt dieses Lock, bevor
es den Chart anfasst, und gibt es in jedem Fall wieder frei.

Bewusst keine Nebenlaeufigkeits-Architektur:
eine Warteschlange, kein Scheduler, keine Prioritaeten. Backtests laufen
seriell und gedrosselt -- akzeptiert, nicht hier zu optimieren.

Warum das Tool selbst sperrt, nicht die Dispatch-Schicht: `side_effects` in
der Registry ist Freitext ("keine", "dict mit Status ..."). Prosa in
Kontrollfluss zu uebersetzen bricht still bei jeder Formulierungsvariante.
Automatisch ginge zudem nur in `registry_adapters.py`, die umgangen wird,
sobald ein Tool ein anderes direkt aufruft
(`data_get_symbol_quote_by_chart_switch`). Wirksam wird die
Deklaration stattdessen dadurch, dass die tatsaechlich eingetretenen
Nebenwirkungen im Ergebnis stehen (`tools/contract.py`) und damit gegen
die deklarierten pruefbar sind.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import AsyncIterator

_lock = asyncio.Lock()


@contextlib.asynccontextmanager
async def chart_lock() -> AsyncIterator[None]:
    """Serialisiert alle Chart-veraendernden Zugriffe.

    `async with` gibt das Lock in jedem Fall frei, auch wenn der Block mit
    einer Ausnahme abbricht -- entspricht einem impliziten try/finally, ohne
    dass ein eigenes noetig ist.
    """
    async with _lock:
        yield
