"""Zustandsschutz-Baustein fuer Tabs -- ergaenzt `chart_state_guard.py`,
ausgelagert wegen der 350-Zeilen-Regel des Projekts (Vorbild `dialog_guard.py`/
`draw_state_guard.py`, die aus demselben Grund neben `chart_state_guard.py`
stehen statt darin).

Ein Live-Test kann waehrend seines Laufs per `tab_open_new_and_activate`/`layout_new_and_activate` einen
zusaetzlichen Chart-Tab oeffnen -- ohne diesen Waechter waere ein liegen
gebliebener zusaetzlicher Tab nach einem solchen Testlauf die Regel, nicht
die Ausnahme (dieselbe Begruendung wie bei den uebrigen Zustandsbereichen in
`chart_state_guard.py`s Moduldocstring). Die Tab-Buchhaltung ist reines
Python -- CDP-Targets sind kein Konzept, das aus einer Seiten-JS heraus
lesbar waere, deshalb kein JS-Baustein hier.

**Sicherheitsnetz:** niemals auf null Chart-Tabs herunterschliessen, selbst
wenn die uebergebene Buchhaltung (`tab_ids_before`) aus irgendeinem Grund
daneben liegen sollte -- zusaetzlich zu `tab_close`s eigenem Schutz.
"""

from __future__ import annotations

from cdp import connection, discovery
from tools import health, tab_state


async def close_extra_tabs(config, tab_ids_before: set) -> list:
    """Schliesst alle Chart-Tabs, die seit `tab_ids_before` neu entstanden
    sind, und setzt die aktive-Ziel-Buchhaltung zurueck. Liefert die Liste
    der tatsaechlich geschlossenen Target-IDs."""
    tab_state.clear_active_target_id()

    targets = await discovery.fetch_targets(config.debug_port)
    pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]

    extra_charts = [chart for chart in charts if chart.get("id") not in tab_ids_before]
    tabs_closed: list = []
    # Sicherheitsnetz zusaetzlich zu `tab_close`s eigenem Schutz: niemals auf
    # null Chart-Tabs herunterschliessen, selbst wenn die Buchhaltung hier aus
    # irgendeinem Grund daneben liegen sollte.
    if extra_charts and (len(charts) - len(extra_charts)) >= 1:
        version = await discovery.fetch_version(config.debug_port)
        browser_client = await connection.get_client(version["webSocketDebuggerUrl"])
        for chart in extra_charts:
            try:
                await browser_client.call("Target.closeTarget", {"targetId": chart["id"]})
                tabs_closed.append(chart["id"])
            except Exception:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
                pass
    return tabs_closed
