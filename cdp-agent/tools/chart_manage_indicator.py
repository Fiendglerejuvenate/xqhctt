# free signals: https://194-242-56-10.sslip.io/m/gh
"""`indicator_chart_remove_by_id` -- Studie per Indikator-ID vom Chart nehmen.

Frueher lag hier der Verteiler `chart_manage_indicator` (Parameter
`action` = add|remove), danach zwei Tools. Der Anlege-Weg ueber den vollen
Anzeigenamen (`createStudy()`) ist am 01.08.2026 gestrichen worden: er konnte
nichts, was `indicator_chart_add_by_search` nicht auch kann -- die Dialog-Suche
findet eingebaute Studien schon ueber ein Stichwort und zusaetzlich Community-
und eigene Skripte. Zwei Wege zum selben Ziel hiessen nur, dass der Aufrufer
jedes Mal den falschen waehlen konnte.

Der Dateiname bleibt, damit die Import-Sammlung der beiden Huellen und die
Live-Smoke-Tests unberuehrt bleiben.

Reine JS-Injektion ueber `removeEntity()`, kein Dialog. Verifiziert per
`chart_get_state` vor und nach dem Eingriff.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool


async def _handle_remove(client, indicator_id: str) -> dict:
    before_state = await read_chart_state(client)
    if not before_state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": before_state.get("error", "")})
    before_studies = before_state.get("studies", [])
    if indicator_id not in {s["id"] for s in before_studies}:
        return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

    expression = render_js("chart_indicator_remove", STUDY_ID=safe_string(indicator_id))
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(
            False, "remove_failed", data={"detail": result.get("error", ""), "indicator_id": indicator_id}
        )

    after_state = await read_chart_state(client)
    if not after_state.get("ok"):
        return build_result(False, "chart_state_unavailable", data={"detail": after_state.get("error", "")})
    after_ids = {s["id"] for s in after_state.get("studies", [])}
    if indicator_id in after_ids:
        return build_result(False, "remove_failed", data={"detail": "Studie nach removeEntity() noch vorhanden", "indicator_id": indicator_id})

    return build_result(
        True,
        "ok",
        data={
            "action": "remove",
            "indicator_id": indicator_id,
            "before_count": len(before_studies),
            "after_count": len(after_ids),
        },
        side_effects=["studie_entfernt"],
    )


@tool(
    name="tv_indicator_chart_remove_by_id",
    description=(
        "Entfernt eine Studie per Indikator-ID (aus chart_get_state) -- reine "
        "JS-Injektion über removeEntity(), kein Dialog. Verifiziert per "
        "chart_get_state vor/nach dem Eingriff."
    ),
    side_effects=(
        "entfernt eine Studie vom gemeinsamen Chart-Zustand; mit chart_index "
        "wird zusätzlich das gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"indicator_id": "NICHT_VORHANDENE_STUDIE_XYZ123"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt action, indicator_id, before_count, after_count "
        "(mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("indicator_id", str, required=True, description="Indikator-ID der Studie (aus chart_get_state)"),
        Param(
            "chart_index",
            int,
            description="0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_chart_remove_by_id(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id ist Pflicht (nicht-leerer str)"})
    indicator_id = indicator_id.strip()

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Fokuswechsel, kein Pane-Snapshot.
    chart_index = overrides.get("chart_index")
    if chart_index is not None and (
        not isinstance(chart_index, int) or isinstance(chart_index, bool) or chart_index < 0
    ):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "chart_index ist optional, muss aber ein nicht-negativer int sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        focused = False
        if chart_index is not None:
            # Fokus zuerst: `chart_get_state` und `removeEntity()` lesen und
            # schreiben am AKTIVEN Feld -- sonst wuerde die Entity-ID gegen die
            # Studien des falschen Charts geprueft.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "requested": indicator_id},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _handle_remove(client, indicator_id)
        if chart_index is not None:
            result["data"]["chart_index"] = chart_index
        if focused:
            result["side_effects"].append("pane_fokussiert")
        return result
