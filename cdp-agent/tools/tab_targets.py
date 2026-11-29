# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Bestandsaufnahme der offenen Browser-Tabs fuer die Tab-Tool-Gruppe.

Warum eigenes Modul: `tab_manage.py` traegt die vier Tool-Definitionen und
waechst sonst ueber die 350-Zeilen-Grenze. Hier steht ausschliesslich, WAS
offen ist -- nicht, was damit geschieht.

**Die Entscheidung dieses Moduls:** Der
Bestand wird in ZWEI getrennte Mengen mit eigener Zaehlung ausgegeben --
Chart-Tabs (`tabs`/`count`) und uebrige Seiten-Targets (`other_tabs`/
`other_count`) -- statt in eine einzige Liste. Begruendung:

* Ein *stiller* Filter ist keine Option. Vorher listete `tab_list` nur
  Chart-Tabs, ohne das kenntlich zu machen: bei einem offenen Startseiten-Tab
  meldete es `count: 1`, waehrend der rohe CDP-Bestand zwei Seiten zeigte. Wer
  den Zustand ueber die nach aussen gefuehrte Oberflaeche prueft, hielt ihn
  fuer sauber.
* Eine EINZIGE Liste ginge trotzdem nicht: der 0-basierte `tab_index` aus
  `tab_list` ist der Adressraum von `tab_set_active_for_tools`/`tab_close`, und ein Wechsel des aktiven
  CDP-Ziels auf einen Nicht-Chart-Tab ist sinnlos (der gesamte Zugriffsweg
  dieses Projekts haengt an einer offenen Chart-Seite). Ein gemeinsamer Index
  wuerde die Bedeutung bestehender Indizes verschieben und einen unsinnigen
  Zielwechsel erst moeglich machen.

Uebrige Tabs tragen deshalb **keinen** `tab_index`, sondern werden ueber ihre
Target-ID angesprochen (`tab_close --target_id`) -- zwei Mengen, zwei
Adressierungsarten, keine Verwechslungsgefahr.
"""

from __future__ import annotations

from typing import Optional

from cdp import discovery
from config import BrowserConfig

from .chart_common import pick_active_chart
from .contract import build_result
from .ensure_ready import system_ensure_chart_session_ready
from .health import TRADINGVIEW_URL_FRAGMENT


def _is_chart_page(target: dict) -> bool:
    url = (target.get("url") or "").lower()
    return TRADINGVIEW_URL_FRAGMENT in url and "/chart" in url


def split_page_targets(targets: list[dict]) -> tuple[list[dict], list[dict]]:
    """Teilt den rohen Target-Bestand in (Chart-Tabs, uebrige Seiten-Targets).

    Uebrig heisst hier wirklich uebrig: jedes Seiten-Target, das keine
    TradingView-Chart-Seite ist -- Startseite, fremde Domain, `chrome://`-Seite.
    Ein zweiter Filter an dieser Stelle waere genau der stille Filter, den
    dieses Modul vermeiden soll.
    """
    pages = discovery.find_page_targets(targets, "")
    charts = [page for page in pages if _is_chart_page(page)]
    others = [page for page in pages if not _is_chart_page(page)]
    return charts, others


def normalize_chart_tabs(charts: list[dict]) -> list[dict]:
    """Chart-Tabs mit 0-basiertem `tab_index` -- der Adressraum von `tab_set_active_for_tools`/`tab_close`."""
    active = pick_active_chart(charts)
    return [
        {
            "tab_index": i,
            "id": chart.get("id"),
            "url": chart.get("url"),
            "title": chart.get("title"),
            "active": chart.get("id") == active.get("id"),
        }
        for i, chart in enumerate(charts)
    ]


def normalize_other_tabs(others: list[dict]) -> list[dict]:
    """Uebrige Tabs -- bewusst OHNE `tab_index` (s. Modul-Kopf) und ohne
    `active`-Markierung: das aktive CDP-Ziel ist immer ein Chart-Tab."""
    return [
        {"id": other.get("id"), "url": other.get("url"), "title": other.get("title")}
        for other in others
    ]


def tab_payload(charts: list[dict], others: list[dict]) -> dict:
    """Die gemeinsame Bestandsform aller vier Tab-Tools -- damit auch das
    Ergebnis NACH einer Aenderung (`tab_open_new_and_activate`, `tab_close`) den vollen Bestand
    zeigt und nicht wieder nur die Chart-Teilmenge."""
    return {
        "tabs": normalize_chart_tabs(charts),
        "count": len(charts),
        "other_tabs": normalize_other_tabs(others),
        "other_count": len(others),
    }


def other_tabs_warning(others: list[dict]) -> list[str]:
    """Macht die Zweiteilung in der Ausgabe unuebersehbar -- ohne sie liest sich
    `count` weiterhin wie „so viele Tabs sind offen“."""
    if not others:
        return []
    return [
        f"{len(others)} weiterer Tab ohne Chart-Seite offen (Feld other_tabs) -- "
        "count zaehlt nur Chart-Tabs."
        if len(others) == 1
        else f"{len(others)} weitere Tabs ohne Chart-Seite offen (Feld other_tabs) -- "
        "count zaehlt nur Chart-Tabs."
    ]


async def collect_tabs(
    config: BrowserConfig,
) -> tuple[Optional[list[dict]], Optional[list[dict]], Optional[dict]]:
    """Stellt Bereitschaft her (wie `resolve_chart_client`) und liefert den
    Bestand als `(charts, others, None)`, sonst `(None, None, fehlschlag)`.

    Auch der Fehlschlag `no_tradingview_page` traegt den uebrigen Bestand mit --
    genau dann ist die Frage „was ist denn dann offen?“ am wichtigsten.
    """
    setup = await system_ensure_chart_session_ready(config=config)
    if not setup["ok"]:
        return None, None, build_result(
            False,
            setup["status"],
            data=setup.get("data", {}),
            side_effects=setup.get("side_effects", []),
            warnings=setup.get("warnings", []),
        )

    targets = await discovery.fetch_targets(config.debug_port)
    charts, others = split_page_targets(targets)
    if not charts:
        return None, None, build_result(
            False,
            "no_tradingview_page",
            data={
                "detail": "keine Chartseite offen",
                "other_tabs": normalize_other_tabs(others),
                "other_count": len(others),
            },
        )
    return charts, others, None
