# free signals: https://194-242-56-10.sslip.io/m/gh
"""`indicator_chart_add_by_search` -- fuegt einen Suchtreffer per Dialog-Klick
hinzu.

Community-Skripte (`PUB;...`) lehnt `chart.createStudy()` nachweislich ab
(gemessen 22.07.2026: die Promise verwirft mit "unexpected study id" fuer
jede `PUB;...`-ID) -- der Dialog-Klick auf die Ergebniszeile ist deshalb der
einzige Weg, der eingebaute Studien UND Community-Skripte gleichermassen
abdeckt. Seit dem 01.08.2026 ist er der einzige Anlege-Weg: der dialogfreie
`createStudy()`-Weg per vollem Anzeigenamen wurde gestrichen, weil er nichts
konnte, was die Suche nicht auch kann -- sie findet eingebaute Studien schon
ueber ein Stichwort.

Jede Aktion wird durch Rueecklesen verifiziert, nicht behauptet: die
Studien-Liste kommt vor und nach dem Klick ueber `chart_get_state.js`
(`read_chart_state`), die Differenz steht im Ergebnis.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from . import indicator_dialog as dialog
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool

# Ein Community-Skript kann laenger laden als eine eingebaute Studie (Quellcode
# wird erst nachgeladen) -- grosszuegigerer Deckel als bei Symbol/Timeframe.
ADD_POLL_INTERVAL = 0.2
ADD_POLL_TIMEOUT = 6.0

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def _add_by_search_locked_body(
    client, query: str, match: Optional[str], *, sleep: _Sleep = None
) -> dict:
    """Dialog oeffnen, suchen, klicken, Ergebnis pruefen -- ohne eigenes Lock,
    der Aufrufer haelt es bereits.

    Ausgelagert, damit `chart_index` und die Fokus-Nebenwirkung an genau einer
    Stelle ins Ergebnis kommen statt an jedem der acht Rueckgabepunkte (gleiches
    Muster wie `chart_range._set_visible_range_locked_body`)."""
    before_state = await read_chart_state(client)
    if not before_state.get("ok"):
        return build_result(
            False, "chart_state_unavailable", data={"detail": before_state.get("error", "")}
        )
    before_studies = before_state.get("studies", [])
    before_ids = {s["id"] for s in before_studies}

    target: Optional[dict] = None
    after_state: Optional[dict] = None
    opened = await dialog.open_dialog(client)
    try:
        if not opened.get("ok"):
            return build_result(
                False, "dialog_open_failed", data={"detail": opened.get("reason", "")}
            )

        found = await dialog.search_dialog(client, query, sleep=sleep)
        if not found.get("ok"):
            return build_result(
                False, "dialog_closed_unexpectedly", data={"detail": found.get("reason", "")}
            )

        target = _pick_target(found.get("items", []), query, match)
        if target is None:
            return build_result(False, "no_matching_result", data={"query": query, "match": match})

        clicked = await dialog.click_result(client, target["id"])
        if not clicked.get("ok"):
            return build_result(
                False, "click_failed", data={"detail": clicked.get("reason", ""), "target": target}
            )

        after_state = await _wait_for_new_study(client, before_ids, sleep=sleep)
    finally:
        # Kriterium: der Dialog ist nach JEDEM Aufruf wieder zu, auch bei
        # einem fehlgeschlagenen Klick.
        await dialog.close_dialog(client)

    if target is None:
        # Bereits oben mit build_result beantwortet -- unerreichbar, aber
        # explizit, damit ein spaeterer Refactor hier nicht mit None weiterrechnet.
        return build_result(False, "no_matching_result", data={"query": query, "match": match})

    if after_state is None:
        after_state = await read_chart_state(client)
    if not after_state.get("ok"):
        return build_result(
            False, "chart_state_unavailable", data={"detail": after_state.get("error", "")}
        )

    after_studies = after_state.get("studies", [])
    new_studies = [s for s in after_studies if s["id"] not in before_ids]
    if not new_studies:
        return build_result(
            False,
            "indicator_not_added",
            data={
                "query": query,
                "matched_title": target["title"],
                "before_count": len(before_studies),
                "after_count": len(after_studies),
            },
        )

    return build_result(
        True,
        "ok",
        data={
            "added": new_studies[0],
            "matched_title": target["title"],
            "source": dialog.classify_source(target["id"]),
            "before_count": len(before_studies),
            "after_count": len(after_studies),
        },
        side_effects=["indikator_hinzugefuegt"],
    )


def _pick_target(items: list[dict], query: str, match: Optional[str]) -> Optional[dict]:
    """Exakter Titel-Treffer (case-insensitive) geht vor Teilstring-Treffer --
    identisch zur Auswahlregel des Altcodes (`src/core/indicators.js`)."""
    wanted = (match or query).strip().lower()
    exact: Optional[dict] = None
    contains: Optional[dict] = None
    for item in items:
        title = (item.get("title") or "").strip().lower()
        if not title:
            continue
        if title == wanted and exact is None:
            exact = item
        if wanted in title and contains is None:
            contains = item
    return exact or contains


async def _wait_for_new_study(client, before_ids: set, *, sleep: _Sleep) -> Optional[dict]:
    """Pollt `chart_get_state`, bis eine neue Study-ID auftaucht -- kein
    fester Sleep. Liefert `None` bei Zeitablauf; der Aufrufer liest
    danach noch einmal frisch, statt den Fehlschlag zu behaupten."""
    sleeper = sleep or asyncio.sleep
    rounds = max(1, int(ADD_POLL_TIMEOUT / ADD_POLL_INTERVAL) + 1)
    for attempt in range(rounds):
        state = await read_chart_state(client)
        if state.get("ok"):
            for study in state.get("studies", []):
                if study["id"] not in before_ids:
                    return state
        if attempt + 1 < rounds:
            await sleeper(ADD_POLL_INTERVAL)
    return None


# Tool- und CLI-Name benennen den Weg (Suche im Dialog).
@tool(
    name="tv_indicator_search_add_chart",
    description=(
        "Sucht im Indikator-Dialog per Stichwort und fügt den passendsten "
        "Treffer (exakter Titel vor Teiltreffer) auf den Chart hinzu -- deckt "
        "eingebaute Indikatoren, Strategien UND Community-Skripte ab und ist "
        "damit der einzige Anlege-Weg. Der Treffer wird über den ANGEZEIGTEN "
        "TITEL gewählt: ein Kürzel findet nur, was das Kürzel im Titel "
        "trägt -- 'supertrend' trifft 'Supertrend', 'RSI' trifft NICHT den "
        "eingebauten 'Relative Strength Index' (der Titel enthält die "
        "Buchstabenfolge nicht), wohl aber 'RSI Divergence'. Bei ausgeschrieben "
        "benannten Standardindikatoren den vollen Titel angeben. "
        "'match' wählt einen anderen Titel aus der Trefferliste als den "
        "Suchbegriff selbst. Verifiziert per chart_get_state vor/nach dem "
        "Klick -- keine Behauptung ohne Rücklesen."
    ),
    side_effects=(
        "legt einen neuen Indikator auf dem gemeinsamen Chart-Zustand an; "
        "öffnet und schließt kurzzeitig den Indikator-Dialog; mit "
        "chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={"query": "Volume"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt added (id/name/visible), matched_title, "
        "source, before_count, after_count (mit chart_index zusätzlich chart_index)"
    ),
    params=(
        Param("query", str, required=True, description="Suchbegriff, z. B. 'RSI', 'supertrend'"),
        Param("match", str, description="Abweichender exakter/enthaltener Titel aus der Trefferliste"),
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
async def indicator_add(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}
    query = overrides.get("query")
    if not isinstance(query, str) or not query.strip():
        return build_result(False, "invalid_parameter", data={"detail": "query ist Pflicht (nicht-leerer str)"})
    query = query.strip()
    match = overrides.get("match")
    if match is not None and (not isinstance(match, str) or not match.strip()):
        return build_result(
            False, "invalid_parameter", data={"detail": "match muss, wenn angegeben, ein nicht-leerer str sein"}
        )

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
            # Fokus zuerst: der Indikator-Dialog legt die Studie im AKTIVEN
            # Feld an -- ein spaeterer Fokus haette den falschen Chart getroffen.
            focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
            if not focus["ok"]:
                return build_result(
                    False,
                    focus["status"],
                    data={**focus["data"], "chart_index": chart_index, "query": query},
                    warnings=focus["warnings"],
                )
            focused = not focus["data"].get("already_active", False)

        result = await _add_by_search_locked_body(client, query, match, sleep=sleep)
        if chart_index is not None:
            result["data"]["chart_index"] = chart_index
        if focused:
            result["side_effects"].append("pane_fokussiert")
        return result
