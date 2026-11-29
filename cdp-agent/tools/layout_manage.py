# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`layout_list`, `layout_switch` -- die API-Wege der Layout-Gruppe.
`layout_save` und `layout_new_and_activate` sitzen in eigenen Dateien
(`layout_save.py`, `layout_new.py`) -- dieses Modul ueberschritt sonst die
350-Zeilen-Grenze.

`layout_list`/`layout_switch` laufen ueber die interne API (`TradingViewApi
.getSavedCharts()`/`.loadChartFromServer()`, `source: internal_api`, gemessen
21./22.07.2026: 32 Layouts, Wechsel bleibt im selben Tab). Der UI-Anlegepfad
samt Wirkungsnachweis steht in `layout_new.py`.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import wait
from cdp.errors import CdpError
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import Param, SmokeCall, tool

LAYOUT_LIST_EXPRESSION = load_js("layout_list_get")

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)


# Feldauswahl. Alle sechs Angaben je Anordnung beschreiben den
# GEGENSTAND (die gespeicherte Anordnung), nicht den Vorgang -- dieses Tool hat
# deshalb KEIN Diagnosefeld, und `+diagnose` liefert hier das Standard-Set mit
# einem Hinweis in `warnings` (s. `field_selection.py`). `count` steht im
# Standard-Set und bleibt dort auch dann, wenn die Liste selbst abgewaehlt ist:
# es beantwortet "wie viele" unabhaengig von den Eintraegen.
LAYOUT_LIST_FIELDS = FieldSpec(
    fields=(
        Field("id", standard=True, in_list="layouts"),
        Field("name", standard=True, in_list="layouts"),
        Field("url", standard=True, in_list="layouts"),
        Field("resolution", in_list="layouts"),
        Field("favorite", in_list="layouts"),
        Field("modified", in_list="layouts"),
        Field("count", standard=True),
    ),
)


@tool(
    name="tv_layout_list",
    description=(
        "Listet gespeicherte TradingView-Layouts -- über die interne API "
        "(TradingViewApi.getSavedCharts()), kein DOM-Scraping. Liefert ohne "
        "weitere Angabe je Layout nur id, name und url-Slug, dazu count; "
        "resolution, favorite und modified kommen nur auf Anforderung "
        "(fields, z. B. ['+modified'] oder ['alles']). Das Symbol "
        "eines Layouts steht bewusst NICHT drin: TradingViews Summary-Feld "
        "trägt den Zustand vom Anlegen und wird beim Speichern nicht "
        "fortgeschrieben (gemessen 18.08.2026 über fünf Layouts: viermal "
        "leer, einmal ein anderes als das geladene). Welches Symbol ein "
        "Layout zeigt, sagt erst chart_get_state nach layout_switch."
    ),
    side_effects="keine (reiner Lesezugriff über die interne API)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt layouts (Liste) und count. Standard-Set "
        "je Layout: id, name, url -- dazu count. Nur auf Anforderung: resolution, "
        "favorite, modified. Diagnosefelder hat dieses Tool keine"
    ),
    params=_BROWSER_PARAMS,
    fields=LAYOUT_LIST_FIELDS,
)
async def layout_list(overrides: Optional[dict] = None, *, config=None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    result = await client.evaluate(LAYOUT_LIST_EXPRESSION, await_promise=True)
    if not result.get("ok"):
        return build_result(False, "layout_list_failed", data={"detail": result.get("error", "")})

    layouts = result.get("layouts", [])
    return build_result(True, "ok", data={"layouts": layouts, "count": len(layouts)})


@tool(
    name="tv_layout_switch",
    description=(
        "Lädt ein gespeichertes Layout per Name, URL-Slug oder ID -- über die "
        "interne API (TradingViewApi.loadChartFromServer()). Bleibt im selben "
        "Tab (kein neues CDP-Ziel, anders als layout_new_and_activate). Verifiziert per "
        "chart_get_state nach dem Wechsel."
    ),
    side_effects="wechselt Symbol/Auflösung/Studies des gemeinsamen Chart-Zustands auf das Ziel-Layout",
    smoke=SmokeCall(params={"identifier": "ZZZ_NICHT_VORHANDEN_XYZ_123"}),
    returns="Kontrakt-Ergebnis; data trägt layout (id/name/url/resolution), symbol und resolution (beide aus dem gemessenen Chart-Zustand nach dem Wechsel), wait",
    params=(
        Param(
            "identifier",
            str,
            required=True,
            description=(
                "Layoutname, URL-Slug oder ID (aus layout_list) -- EXAKTER Vergleich, "
                "kein Teilstring: 'Strategie' trifft nie 'Strategie_2'"
            ),
        ),
        *_BROWSER_PARAMS,
    ),
)
async def layout_switch(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    identifier = overrides.get("identifier")
    if not isinstance(identifier, str) or not identifier.strip():
        return build_result(False, "invalid_parameter", data={"detail": "identifier ist Pflicht (nicht-leerer str)"})
    identifier = identifier.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        expression = render_js("layout_switch", IDENTIFIER=safe_string(identifier))
        # Grosszuegigerer Timeout als der CDP-Standard (10s, `cdp/client.py`):
        # `loadChartFromServer()` laedt Layout-Inhalt (Studies, Zeichnungen) vom
        # Server nach -- bei umfangreichen Layouts gemessen laenger als 10s.
        #
        # Bounded Retry auf Transport-Ebene (gemessen, langer Live-Testlauf ueber
        # mehrere Tool-Gruppen 22.07.2026): ein `Runtime.evaluate(awaitPromise)`
        # kann mit "Promise was collected" (CDP-Fehler, kein JS-Fehler) oder
        # einem Timeout scheitern, wenn die Seite gerade parallel stark belastet
        # ist -- derselbe Grundsatz wie `CdpClient.call()`s eigener
        # Retry-bei-Verbindungsabbruch (`cdp/client.py`), hier auf die
        # protokollseitige Variante dieser Stoerung uebertragen.
        result: dict = {"ok": False}
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                result = await client.evaluate(expression, await_promise=True, timeout=30.0)
                last_error = None
                break
            except CdpError as exc:
                last_error = exc
                if attempt == 0:
                    await (sleep or asyncio.sleep)(1.0)
        if last_error is not None:
            return build_result(
                False,
                "layout_switch_disrupted",
                data={"requested": identifier, "detail": str(last_error)},
            )
        if not result.get("ok"):
            status = "layout_not_found" if result.get("error") == "not_found" else "layout_switch_failed"
            return build_result(
                False, status, data={"requested": identifier, "detail": result.get("error", "")}
            )

        wait_state = await wait.wait_for_chart_ready(client, sleep=sleep)
        state = await read_chart_state(client)
        if not state.get("ok"):
            return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})

        return build_result(
            True,
            "ok",
            data={
                "layout": result.get("layout"),
                "symbol": state.get("symbol"),
                "resolution": state.get("resolution"),
                "wait": wait_state,
            },
            side_effects=["layout_gewechselt"],
        )

