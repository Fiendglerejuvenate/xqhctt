# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tab_list`, `tab_open_new_and_activate`, `tab_set_active_for_tools`, `tab_close`.

Die eigentliche Mine dieser Tool-Gruppe: der CDP-Client haelt eine Verbindung
zu GENAU EINEM Target (`reconnectTo(targetId)` im Altcode). Ein neuer Tab
ist ein neues Target -- ohne bewussten Wechsel arbeiten alle Folge-Tools
(`chart_set_symbol` & Co.) stumm im alten Tab weiter. Diese Datei
ist die einzige Stelle, die das Browser-Target-Domain direkt anspricht
(`Target.createTarget`/`Target.closeTarget`) -- alle anderen Tool-Gruppen
bleiben bei `resolve_chart_client()`/`pick_active_chart()`
(`tools/chart_common.py`), die die hier gesetzte Zielwahl (`tools/tab_state.py`)
automatisch beachten.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import connection, discovery
from cdp.client import PAGE_PING
from config import BrowserConfig, ConfigError, load_config

from . import tab_state
from .chart_common import pick_active_chart
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import Param, SmokeCall, tool
from .tab_targets import collect_tabs, other_tabs_warning, tab_payload

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# Feldauswahl --
# nur `tv_tab_list`: `tab_open_new_and_activate`/`tab_set_active_for_tools`/
# `tab_close` bleiben unveraendert bei "alle" (bereits erledigt). `other_tabs`
# (die fremden Browser-Tabs mit Titel und URL) nur auf Anforderung; `count`
# und `other_count` bleiben Standard, weil `other_tabs_warning()` auf ihnen
# aufbaut und ein stiller Filter genau das ist, was `tab_targets.py` vermeiden
# will (s. dortiger Modulkopf) -- die Anzahl bleibt deshalb immer sichtbar.
TAB_LIST_FIELDS = FieldSpec(
    fields=(
        Field("tabs", standard=True),
        Field("count", standard=True),
        Field("other_tabs"),
        Field("other_count", standard=True),
    ),
)


def _resolve_config(overrides: Optional[dict]) -> tuple[Optional[BrowserConfig], Optional[dict]]:
    try:
        return load_config(overrides), None
    except ConfigError as exc:
        return None, build_result(False, "config_error", data={"detail": str(exc)})


async def _wait_for_target(
    config: BrowserConfig, target_id: str, *, sleep: _Sleep, attempts: int = 20, interval: float = 0.2
) -> Optional[dict]:
    """Pollt `/json/list`, bis `target_id` auftaucht -- `Target.createTarget`s
    Antwort kann vor der Auflistung des Targets zurueckkommen."""
    sleeper = sleep or asyncio.sleep
    for _ in range(attempts):
        targets = await discovery.fetch_targets(config.debug_port)
        for target in targets:
            if target.get("id") == target_id:
                return target
        await sleeper(interval)
    return None


@tool(
    name="tv_tab_list",
    description=(
        "Listet den offenen Tab-Bestand in zwei Mengen: Chart-Tabs (tabs/count, "
        "mit tab_index, Target-ID, URL, Titel, Aktiv-Status) und alle übrigen "
        "Seiten-Tabs (other_tabs/other_count, ohne tab_index -- über ihre "
        "Target-ID ansprechbar). Kein stiller Filter: was offen ist, steht in "
        "der Ausgabe. Der tab_index zählt die CDP-Zielliste ab, nicht die "
        "Reiterleiste des Browsers: zuletzt geöffnete oder aktivierte Reiter "
        "stehen vorn. Ein neuer Reiter (tv_tab_open_new_and_activate) bekommt "
        "deshalb Index 0 und schiebt alle übrigen nach hinten -- der Index gilt "
        "nur bis zur nächsten Bestandsänderung, ein bestimmter Reiter wird über "
        "seine target_id angesprochen. Liefert ohne weitere Angabe tabs und "
        "count sowie other_count; other_tabs (die fremden Browser-Tabs mit "
        "Titel und URL) kommt nur auf Anforderung (fields, z. B. "
        "['+other_tabs'] oder ['alles'])."
    ),
    side_effects="keine (reiner Lesezugriff)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt tabs (tab_index/id/url/title/active), "
        "count, other_tabs (id/url/title), other_count. Standard-Set: tabs, "
        "count, other_count. Nur auf Anforderung: other_tabs. Diagnosefelder "
        "hat dieses Tool keine"
    ),
    params=_BROWSER_PARAMS,
    fields=TAB_LIST_FIELDS,
)
async def tab_list(overrides: Optional[dict] = None, *, config: Optional[BrowserConfig] = None) -> dict:
    if config is None:
        config, failure = _resolve_config(overrides)
        if failure is not None:
            return failure

    charts, others, failure = await collect_tabs(config)
    if failure is not None:
        return failure

    return build_result(True, "ok", data=tab_payload(charts, others), warnings=other_tabs_warning(others))


@tool(
    name="tv_tab_open_new_and_activate",
    description=(
        "Öffnet einen neuen Chart-Tab (Vorgabe: dieselbe URL wie der aktuell "
        "aktive Tab) und wechselt das aktive CDP-Ziel automatisch dorthin -- "
        "Folgeaufrufe (chart_set_symbol & Co.) arbeiten danach im NEUEN Tab, "
        "nicht mehr stumm im alten (die Ziel-Frage dieser Tool-Gruppe). "
        "Verschiebt den Adressraum: der neue Reiter steht danach an Index 0 der "
        "CDP-Zielliste und schiebt alle übrigen tab_index-Werte um eins nach "
        "hinten -- zuvor abgelesene Indizes zeigen danach auf einen anderen "
        "Reiter, also vor jeder weiteren Index-Nutzung tv_tab_list neu lesen."
    ),
    side_effects="öffnet einen neuen Browser-Tab und wechselt das aktive CDP-Ziel darauf",
    smoke=SmokeCall(params={"url": "nicht-http-oder-https"}),
    returns="Kontrakt-Ergebnis; data trägt target_id, url, tabs, count",
    params=(
        Param("url", str, description="Ziel-URL (Vorgabe: URL des aktuell aktiven Chart-Tabs); muss mit http(s):// beginnen"),
        *_BROWSER_PARAMS,
    ),
)
async def tab_open_new_and_activate(
    overrides: Optional[dict] = None, *, config: Optional[BrowserConfig] = None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    url = overrides.get("url")
    if url is not None:
        if not isinstance(url, str) or not url.strip() or not url.strip().lower().startswith(("http://", "https://")):
            return build_result(
                False, "invalid_parameter", data={"detail": "url muss, falls angegeben, mit http:// oder https:// beginnen"}
            )
        url = url.strip()

    if config is None:
        config, failure = _resolve_config(overrides)
        if failure is not None:
            return failure

    async with chart_lock():
        charts, _others, failure = await collect_tabs(config)
        if failure is not None:
            return failure
        target_url = url or pick_active_chart(charts).get("url")

        version = await discovery.fetch_version(config.debug_port)
        browser_client = await connection.get_client(version["webSocketDebuggerUrl"])
        created = await browser_client.call("Target.createTarget", {"url": target_url})
        new_target_id = created.get("targetId")
        if not new_target_id:
            return build_result(False, "tab_new_failed", data={"detail": "Target.createTarget lieferte keine targetId"})

        new_page = await _wait_for_target(config, new_target_id, sleep=sleep)
        if new_page is None:
            return build_result(
                False,
                "tab_new_failed",
                data={"detail": "neuer Tab nach Target.createTarget nicht gefunden", "target_id": new_target_id},
            )

        tab_state.set_active_target_id(new_target_id)

        charts_after, others_after, _failure_after = await collect_tabs(config)
        bestand = tab_payload(charts_after or [], others_after or [])

        return build_result(
            True,
            "ok",
            data={"target_id": new_target_id, "url": new_page.get("url"), **bestand},
            side_effects=["neuer_tab_geoeffnet", "aktives_ziel_gewechselt"],
        )


@tool(
    name="tv_tab_set_active_for_tools",
    description=(
        "Wechselt das aktive CDP-Ziel auf den Tab am gegebenen 0-basierten "
        "Index (Reihenfolge wie tab_list) -- rein bei diesem Prozess gemerkt, "
        "keine Browser-Aktion. Verifiziert per Liveness-Ping, dass das neue "
        "Ziel tatsächlich antwortet. Der Index stammt aus der CDP-Zielliste, "
        "nicht aus der Reiterleiste des Browsers, und verschiebt sich nach "
        "tv_tab_open_new_and_activate -- vor dem Wechsel frisch aus tv_tab_list "
        "lesen."
    ),
    side_effects="wechselt das aktive CDP-Ziel für alle Folgeaufrufe (keine TradingView-Änderung)",
    smoke=SmokeCall(params={"tab_index": 9999}),
    returns="Kontrakt-Ergebnis; data trägt tab_index, target_id, url, responsive, tabs",
    params=(
        Param("tab_index", int, required=True, description="0-basierter Tab-Index (aus tab_list)"),
        *_BROWSER_PARAMS,
    ),
)
async def tab_set_active_for_tools(overrides: Optional[dict] = None, *, config: Optional[BrowserConfig] = None) -> dict:
    overrides = overrides or {}
    index = overrides.get("tab_index")
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        return build_result(False, "invalid_parameter", data={"detail": "tab_index ist Pflicht (nicht-negativer int)"})

    if config is None:
        config, failure = _resolve_config(overrides)
        if failure is not None:
            return failure

    charts, others, failure = await collect_tabs(config)
    if failure is not None:
        return failure
    if index >= len(charts):
        return build_result(False, "tab_index_out_of_range", data={"requested": index, "count": len(charts)})

    target = charts[index]
    tab_state.set_active_target_id(target.get("id"))

    client = await connection.get_client(target["webSocketDebuggerUrl"], ping=PAGE_PING)
    responsive = await client.ping()

    return build_result(
        True,
        "ok",
        data={
            "tab_index": index,
            "target_id": target.get("id"),
            "url": target.get("url"),
            "responsive": responsive,
            **tab_payload(charts, others),
        },
        side_effects=["aktives_ziel_gewechselt"],
    )


def _last_chart_tab_protected(count: int) -> dict:
    return build_result(
        False,
        "last_tab_protected",
        data={"count": count},
        warnings=[
            "Der letzte verbliebene Chart-Tab wird nicht geschlossen -- der Zugriffsweg "
            "dieses Projekts haengt an einer offenen Chart-Seite."
        ],
    )


def _pick_close_target(
    charts: list[dict], others: list[dict], *, index: Optional[int], target_id: Optional[str]
) -> tuple[Optional[dict], Optional[int], Optional[dict]]:
    """Waehlt den zu schliessenden Tab. Liefert `(target, index, None)` oder
    `(None, None, fehlschlag)`.

    Der Schutz gilt dem CHART-Bestand, nicht dem Tab-Bestand: ein Nicht-Chart-Tab
    darf immer geschlossen werden -- er ist nie der Zugriffsweg.
    `closed_tab_index` bleibt bei diesen Tabs `None`; sie haben keinen `tab_index`.
    """
    if target_id is not None:
        for i, chart in enumerate(charts):
            if chart.get("id") == target_id:
                if len(charts) <= 1:
                    return None, None, _last_chart_tab_protected(len(charts))
                return chart, i, None
        for other in others:
            if other.get("id") == target_id:
                return other, None, None
        return None, None, build_result(
            False, "tab_target_not_found", data={"requested": target_id, "count": len(charts), "other_count": len(others)}
        )

    if index is not None and index >= len(charts):
        return None, None, build_result(False, "tab_index_out_of_range", data={"requested": index, "count": len(charts)})

    if len(charts) <= 1:
        return None, None, _last_chart_tab_protected(len(charts))

    if index is None:
        active = pick_active_chart(charts)
        index = next(i for i, chart in enumerate(charts) if chart.get("id") == active.get("id"))
    return charts[index], index, None


@tool(
    name="tv_tab_close",
    description=(
        "Schließt den aktuellen Tab (oder einen anderen per 0-basiertem Index "
        "aus tabs, oder einen beliebigen Tab per target_id -- nur so sind die "
        "Nicht-Chart-Tabs aus other_tabs erreichbar). Schließt NIEMALS den "
        "letzten verbliebenen Chart-Tab -- der Zugriffsweg dieses Projekts "
        "hängt an einer offenen Chart-Seite -- und meldet das ausdrücklich "
        "statt stillschweigend nichts zu tun. Ist ein bestimmter Reiter "
        "gemeint, adressiere ihn über target_id: der tab_index stammt aus der "
        "CDP-Zielliste, nicht aus der Reiterleiste, und verschiebt sich nach "
        "tv_tab_open_new_and_activate -- ein veralteter Index trifft hier "
        "unwiderruflich den falschen Reiter."
    ),
    side_effects="schließt einen Browser-Tab (nie den letzten verbliebenen Chart-Tab)",
    smoke=SmokeCall(params={"tab_index": 9999}),
    returns="Kontrakt-Ergebnis; data trägt closed_tab_index, closed_target_id, closed_url, tabs, count, other_tabs, other_count",
    params=(
        Param("tab_index", int, description="0-basierter Index eines Chart-Tabs aus tv_tab_list (Vorgabe: der aktuell aktive Tab) -- verschiebt sich nach tv_tab_open_new_and_activate; für einen bestimmten Reiter target_id verwenden"),
        Param("target_id", str, description="Der verlässliche Weg zu einem bestimmten Reiter: die Target-ID bezeichnet immer denselben Tab, während sich tab_index verschieben kann. Aus tabs oder other_tabs -- nur so sind die Nicht-Chart-Tabs erreichbar. Alternative zu tab_index"),
        *_BROWSER_PARAMS,
    ),
)
async def tab_close(overrides: Optional[dict] = None, *, config: Optional[BrowserConfig] = None) -> dict:
    overrides = overrides or {}
    index = overrides.get("tab_index")
    target_id = overrides.get("target_id")
    if index is not None and (not isinstance(index, int) or isinstance(index, bool) or index < 0):
        return build_result(False, "invalid_parameter", data={"detail": "tab_index muss, falls angegeben, ein nicht-negativer int sein"})
    if target_id is not None and (not isinstance(target_id, str) or not target_id.strip()):
        return build_result(False, "invalid_parameter", data={"detail": "target_id muss, falls angegeben, eine nicht-leere Zeichenkette sein"})
    if index is not None and target_id is not None:
        # Zwei Adressraeume, zwei Bedeutungen -- eine stille Vorrangregel waere
        # genau die Verwechslung, die hier vermieden werden soll.
        return build_result(False, "invalid_parameter", data={"detail": "tab_index und target_id schliessen einander aus"})

    if config is None:
        config, failure = _resolve_config(overrides)
        if failure is not None:
            return failure

    async with chart_lock():
        charts, others, failure = await collect_tabs(config)
        if failure is not None:
            return failure

        target, index, failure = _pick_close_target(charts, others, index=index, target_id=target_id)
        if failure is not None:
            return failure

        version = await discovery.fetch_version(config.debug_port)
        browser_client = await connection.get_client(version["webSocketDebuggerUrl"])
        await browser_client.call("Target.closeTarget", {"targetId": target["id"]})

        was_active = tab_state.get_active_target_id() == target.get("id")
        if was_active:
            tab_state.clear_active_target_id()

        charts_after, others_after, _failure_after = await collect_tabs(config)

        side_effects = ["tab_geschlossen"]
        if was_active:
            side_effects.append("aktives_ziel_zurueckgesetzt")

        return build_result(
            True,
            "ok",
            data={
                "closed_tab_index": index,
                "closed_target_id": target.get("id"),
                "closed_url": target.get("url"),
                **tab_payload(charts_after or [], others_after or []),
            },
            side_effects=side_effects,
        )
