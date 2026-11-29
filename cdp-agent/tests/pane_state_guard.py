# free signals: https://194-242-56-10.sslip.io/m/gh
"""Zustandsschutz-Baustein fuer das Pane-Raster -- ergaenzt
`chart_state_guard.py`, ausgelagert wegen der 350-Zeilen-Regel des Projekts
(Vorbild `dialog_guard.py`/`draw_state_guard.py`, die aus demselben Grund
neben `chart_state_guard.py` stehen statt darin).

Die Tool-Gruppe Layouts/Panes/Tabs kann waehrend eines Live-Tests das
Pane-Raster aendern (`multichart_set_grid`) -- ohne diesen Waechter waere ein
verzerrtes Raster nach einem solchen Testlauf die Regel, nicht die Ausnahme
(dieselbe Begruendung wie bei den uebrigen Zustandsbereichen in
`chart_state_guard.py`s Moduldocstring). Gelesen wird ueber denselben
produktiven Baustein wie `tools/pane_manage.py` (`cdp/js/pane_count_probe.js`)
-- kein Test-eigener Nachbau.

Restaurierbar ist das Raster nur exakt, wenn die Baseline 1 Pane war (das
durchgaengige Standardraster dieses Projekts) -- eine Mehr-Pane-Baseline
liesse sich aus der reinen Anzahl nicht eindeutig in einen Rastercode
zurueckuebersetzen.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

PANE_COUNT_PROBE_EXPRESSION = load_js("pane_count_probe")  # Bestandsbaustein aus cdp/js/, s. tools/pane_manage.py


async def snapshot_pane_count(client) -> Optional[int]:
    """Liest die aktuelle Pane-Anzahl, `None` wenn die Ready-API noch nicht
    verfuegbar ist -- vom Aufrufer wie die uebrigen Snapshot-Felder zu
    behandeln: kein lesbarer Ausgangszustand heisst kein Pane-Schutz fuer
    diesen Testlauf, nicht ein Absturz."""
    pane_probe = await client.evaluate(PANE_COUNT_PROBE_EXPRESSION)
    return pane_probe.get("pane_count") if pane_probe.get("ready_api") else None


async def restore_pane_layout(client, pane_count_before: Optional[int]) -> Optional[str]:
    """Stellt das 1-Pane-Standardraster wieder her, wenn die Baseline 1 war
    und das aktuelle Raster davon abweicht. Liefert `"s"` (der gesetzte
    Rastercode) wenn restauriert wurde, sonst `None` -- s. Moduldocstring:
    nur aus einer 1-Pane-Baseline ist das Raster eindeutig restaurierbar."""
    pane_now = await client.evaluate(PANE_COUNT_PROBE_EXPRESSION)
    if pane_count_before == 1 and pane_now.get("ready_api") and pane_now.get("pane_count") != 1:
        await client.evaluate(
            render_js("pane_set_layout", CODE=safe_string("s")), await_promise=True
        )
        await asyncio.sleep(1.0)
        return "s"
    return None
