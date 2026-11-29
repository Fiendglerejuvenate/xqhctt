# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Gemeinsame Strategy-Tester-Mechanik.

Bündelt, was `data_get_strategy_results`, `data_get_strategy_trades` und
`data_get_strategy_equity_curve` alle drei brauchen: Strategie-Erkennung, Ziel-Study
auflösen, sichtbar stellen falls nötig, Panel öffnen (best-effort), auf einen
fertigen Report pollen. Einmal gebaut statt drei Mal (Simplicity First).

**Strategie-Erkennung ausschliesslich über `isTVScriptStrategy`**
(`_is_strategy_source()`) -- rein pythonische, mock-testbare Funktion, kein
JS-String-Test. `is_price_study` wird NICHT gelesen (Altprojekt-Bugs
#48/#173/#181, gemessen: auf einer echten Strategie UND auf
Dividends/Splits/Earnings gleichermassen `true`). `is_strategy` ist auf
gemessenen Quellen nie gesetzt und dient hier nur als
optionaler Fallback, falls `isTVScriptStrategy` einmal fehlen sollte.

**Kein Chart-Lock in diesem Modul** -- die Lock-Entscheidung trifft jedes der
drei Tools selbst (das Unsichtbar-Machen einer Study ist Chart-Zustand,
das Panel-Öffnen ist es nicht, s. `tools/ui_panel.py`). Die Funktionen hier
sind lockfreie Bausteine (Tool-ruft-Tool-Muster wie
`chart_control.set_symbol_locked_body`), damit kein verschachtelter
`asyncio.Lock`-Erwerb entsteht.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import ui_panel

SOURCES_EXPRESSION = load_js("chart_strategy_sources_get")

# Gemessen (23.07.2026): ~130 ms bis der Report nach frischem Auflegen
# befuellt ist (1049 Bars/4h). Untergrenze, kein Beleg fuer eine Obergrenze
# bei mehr Bars -- Deckel uebernommen vom Vorbild `ensureStrategyTesterReady()`
# (`data.js:28-83`): bis 6 s.
REPORT_POLL_INTERVAL = 0.1
REPORT_POLL_TIMEOUT = 6.0

_Sleep = Optional[Callable[[float], Awaitable[None]]]


def _is_strategy_source(source: dict) -> bool:
    """Reine Klassifikationsfunktion -- der Kern des Erkennungs-Kriteriums
    (mock-getestet: zieht `is_price_study` ausdruecklich NICHT heran).

    `isTVScriptStrategy` ist primaer und entscheidet allein, sobald es
    gesetzt ist (True ODER False). Nur wenn es komplett fehlt (`None` --
    JS-`undefined`), greift der optionale `is_strategy`-Fallback (bislang
    nie gemessen, aber verlangt)."""
    flag = source.get("is_tv_script_strategy")
    if flag is not None:
        return flag is True
    return source.get("is_strategy") is True


async def list_strategy_sources(client) -> dict:
    """Liest alle Chart-Quellen und liefert `{ok, sources}` mit den rohen
    Erkennungsfeldern (Klassifikation passiert separat, s. `_is_strategy_source`)."""
    return await client.evaluate(SOURCES_EXPRESSION)


async def resolve_target_strategy(client, indicator_id: Optional[str]) -> tuple[Optional[dict], Optional[dict]]:
    """Findet die Ziel-Strategie-Quelle.

    Liefert `(source, None)` bei Erfolg, `(None, fehlschlags_grund)` sonst --
    `fehlschlags_grund` ist ein `{"reason": ..., "detail": ...}`-Dict, kein
    fertiges `build_result` (der Aufrufer kennt den passenden Kontrakt-Status
    seines eigenen Tools)."""
    listed = await list_strategy_sources(client)
    if not listed.get("ok"):
        return None, {"reason": listed.get("reason", "sources_unavailable"), "detail": listed.get("error", "")}

    sources = listed.get("sources", [])
    strategies = [s for s in sources if _is_strategy_source(s)]

    if indicator_id:
        match = next((s for s in sources if s.get("id") == indicator_id), None)
        if match is None:
            return None, {"reason": "study_not_found", "detail": indicator_id}
        if not _is_strategy_source(match):
            return None, {"reason": "not_a_strategy", "detail": indicator_id}
        return match, None

    if not strategies:
        return None, {"reason": "no_strategy_on_chart", "detail": "keine Quelle mit isTVScriptStrategy=true"}
    if len(strategies) > 1:
        return None, {
            "reason": "ambiguous_study",
            "detail": [s["id"] for s in strategies],
        }
    return strategies[0], None


async def _set_visible(client, indicator_id: str, visible: bool) -> dict:
    """Direkter JS-Aufruf (kein Tool-Aufruf ueber `indicator_chart_set_visibility`
    -- das wuerde ein zweites Chart-Lock vom selben Task aus erwerben und sich
    aufhaengen, s. Moduldocstring)."""
    expression = render_js(
        "chart_indicator_set_visible", STUDY_ID=safe_string(indicator_id), VISIBLE="true" if visible else "false"
    )
    return await client.evaluate(expression)


async def _poll_report(client, indicator_id: str, *, sleep: _Sleep) -> dict:
    """Pollt `reportData()`, bis ein Report da ist oder der Deckel greift --
    kein fester Sleep, identisches Muster zu `indicator_add.py::_wait_for_new_study`."""
    sleeper = sleep or asyncio.sleep
    rounds = max(1, int(REPORT_POLL_TIMEOUT / REPORT_POLL_INTERVAL) + 1)
    last: dict = {}
    for attempt in range(rounds):
        expression = render_js("chart_strategy_report_get", STUDY_ID=safe_string(indicator_id))
        last = await client.evaluate(expression)
        if last.get("ok"):
            return last
        if last.get("reason") not in ("report_not_ready",):
            # Ein harter Fehler (study_not_found/not_a_strategy/exception) wird
            # nicht weiter bepollt -- er wird durchs erneute Fragen nicht besser.
            return last
        if attempt + 1 < rounds:
            await sleeper(REPORT_POLL_INTERVAL)
    return last


async def ensure_strategy_report_ready(
    client, overrides: dict, *, sleep: _Sleep = None
) -> dict:
    """Bereitet eine Strategie fuer den Report-Zugriff vor und wartet ab
    (Vorbild `ensureStrategyTesterReady()`, `data.js:28-83`).

    Ablauf: Ziel-Strategie aufloesen -> falls ausgeblendet: sichtbar stellen
    (deklariert als `unhidden_strategies`) -> Panel best-effort oeffnen
    (deklariert als `panel_opened`) -> auf `reportData()` pollen (Deckel 6 s).

    Liefert bei Erfolg `{"ok": True, "indicator_id", "description", "report",
    "unhidden_strategies", "panel_opened"}`; bei Fehlschlag `{"ok": False,
    "reason", "detail", "unhidden_strategies", "panel_opened"}` -- die
    Nebenwirkungen stehen auch im Fehlschlag drin, falls sie schon eintraten
    (Kriterium: ALLE eingetretenen Nebenwirkungen im Ergebnis)."""
    indicator_id = overrides.get("indicator_id")
    if indicator_id is not None and (not isinstance(indicator_id, str) or not indicator_id.strip()):
        return {"ok": False, "reason": "invalid_parameter", "detail": "indicator_id muss ein nicht-leerer str sein"}
    indicator_id = indicator_id.strip() if indicator_id else None

    source, failure = await resolve_target_strategy(client, indicator_id)
    if failure is not None:
        return {"ok": False, "unhidden_strategies": [], "panel_opened": False, **failure}

    target_id = source["id"]
    unhidden: list[str] = []
    if source.get("visible") is False:
        toggled = await _set_visible(client, target_id, True)
        if toggled.get("ok"):
            unhidden.append(target_id)

    panel_result = await ui_panel.ensure_strategy_tester_open(client)
    panel_opened = bool(panel_result.get("ok")) and panel_result.get("before_open") is False and panel_result.get("after_open") is True

    report_result = await _poll_report(client, target_id, sleep=sleep)
    if not report_result.get("ok"):
        return {
            "ok": False,
            "reason": report_result.get("reason", "strategy_report_unavailable"),
            "detail": report_result.get("error", ""),
            "indicator_id": target_id,
            "unhidden_strategies": unhidden,
            "panel_opened": panel_opened,
        }

    return {
        "ok": True,
        "indicator_id": target_id,
        "description": source.get("description"),
        "report": report_result.get("report", {}),
        "unhidden_strategies": unhidden,
        "panel_opened": panel_opened,
    }
