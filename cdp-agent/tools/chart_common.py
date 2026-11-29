"""Gemeinsamer Aufbau fuer die Tool-Gruppe Chart.

Jedes der neun Tools braucht denselben ersten Schritt: Browser/Chartseite
sicherstellen (`tv_system_ensure_chart_session_ready`, kein Nachbau), dann einen
verbundenen CDP-Client zur tatsaechlich offenen Chartseite holen (dasselbe
Muster wie `chart_state_guard.py`). Hier einmal gebaut, statt in
vier Modulen dupliziert.
"""

from __future__ import annotations

from typing import Optional

from cdp import connection, discovery
from cdp.client import PAGE_PING, CdpClient
from cdp.errors import CdpConnectionError
from config import BrowserConfig, ConfigError, load_config

from . import tab_state
from .contract import build_result
from .ensure_ready import system_ensure_chart_session_ready
from .health import TRADINGVIEW_URL_FRAGMENT


def pick_active_chart(charts: list[dict]) -> dict:
    """Waehlt den per `tab_state` aktiven Chart-Tab, sonst den ersten.

    Bestandsverhalten (vormals immer `charts[0]`) bleibt der Vorgabefall --
    nur wenn `tab_set_active_for_tools`/`tab_open_new_and_activate`/`layout_new_and_activate` eine Ziel-Target-ID gesetzt haben
    UND diese noch unter den offenen Chart-Tabs auftaucht, wird sie genommen. Ist
    das gemerkte Ziel verschwunden (z. B. extern geschlossen), faellt die Wahl
    zurueck auf `charts[0]` UND die tote Ziel-ID wird nicht weiter mitgeschleppt --
    sonst wuerde jeder Folgeaufruf denselben toten Verweis erneut pruefen."""
    active_id = tab_state.get_active_target_id()
    if active_id is not None:
        for page in charts:
            if page.get("id") == active_id:
                return page
        tab_state.clear_active_target_id()
    return charts[0]


async def resolve_chart_client(
    overrides: Optional[dict],
    *,
    config: Optional[BrowserConfig] = None,
    require_stable_bars: bool = True,
) -> tuple[Optional[CdpClient], Optional[BrowserConfig], Optional[dict]]:
    """Stellt Bereitschaft her und liefert einen verbundenen Chart-Client.

    Liefert bei Erfolg `(client, config, None)`. Bei Fehlschlag `(None, config
    oder None, fehlschlags_ergebnis)` -- der Aufrufer reicht das dritte Element
    unveraendert als eigenes Tool-Ergebnis weiter (bestehender Kontrakt),
    ohne den Grund zu verlieren und ohne eine Ausnahme durchzureichen.

    `require_stable_bars=False` reicht die abgesenkte Bereitschaftsstufe an
    `system_ensure_chart_session_ready()` durch -- ausschliesslich fuer
    Werkzeuge, die eine laufende Bewegung ANHALTEN sollen und deshalb nicht auf
    eine ruhende Bar-Reihe warten koennen (Begruendung und Messwerte dort).
    """
    if config is None:
        try:
            config = load_config(overrides)
        except ConfigError as exc:
            return None, None, build_result(False, "config_error", data={"detail": str(exc)})

    setup = await system_ensure_chart_session_ready(config=config, require_stable_bars=require_stable_bars)
    if not setup["ok"]:
        return None, config, build_result(
            False,
            setup["status"],
            data=setup.get("data", {}),
            side_effects=setup.get("side_effects", []),
            warnings=setup.get("warnings", []),
        )

    try:
        targets = await discovery.fetch_targets(config.debug_port)
    except CdpConnectionError as exc:
        return None, config, build_result(False, "no_tradingview_page", data={"detail": str(exc)})

    pages = discovery.find_page_targets(targets, TRADINGVIEW_URL_FRAGMENT)
    charts = [page for page in pages if "/chart" in (page.get("url") or "")]
    if not charts:
        return None, config, build_result(
            False, "no_tradingview_page", data={"detail": "keine Chartseite offen"}
        )

    client = await connection.get_client(pick_active_chart(charts)["webSocketDebuggerUrl"], ping=PAGE_PING)
    return client, config, None
