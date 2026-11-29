# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test für `tv_watchlist_list_all_lists` -- reines Lesen, ohne den
Zustandsschutz aus `watchlist_state_guard.py`: das Tool legt nichts an,
ändert nichts und löscht nichts, es gibt also nichts wiederherzustellen.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann:
dass der "Watchlisten"-Dialog in der echten Seite Symbol- und Abschnittszahl
tatsächlich getrennt liefert (`watchlist_dialog_rows.js`), dass genau eine
Zeile als aktiv erkannt wird und mit `tv_watchlist_get_active_list_symbols` übereinstimmt, dass
der System-Eintrag als solcher erkennbar bleibt, und dass der Aufruf das
Konto unverändert lässt -- roh gegen einen zweiten, unabhängigen Lesezugriff
über denselben geteilten Baustein verglichen.

Ein normaler Testlauf überspringt diese Datei. Manuell anstoßen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_watchlist_lists_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

import watchlist_state_guard
from cdp import connection
from tools import watchlist_get, watchlist_lists
from tools.chart_common import resolve_chart_client
from tools.contract import has_contract_fields

pytestmark = pytest.mark.live


async def _scenario() -> dict:
    before_rows = await watchlist_state_guard._snapshot_cycle()
    if before_rows is None:
        pytest.skip("Watchlist-Inventar vor dem Nachweis nicht lesbar -- Live-Voraussetzung fehlt")

    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        result = await watchlist_lists.watchlist_list_all_lists({})
        get_result = await watchlist_get.watchlist_get_active_list_symbols({})
    finally:
        await connection.close_all()

    after_rows = await watchlist_state_guard._snapshot_cycle()
    return {
        "before_rows": before_rows,
        "result": result,
        "get_result": get_result,
        "after_rows": after_rows,
    }


def test_live_watchlist_lists_trennt_symbole_und_abschnitte_ohne_nebenwirkung() -> None:
    protokoll = asyncio.run(_scenario())
    before_rows = protokoll["before_rows"]
    result = protokoll["result"]
    get_result = protokoll["get_result"]
    after_rows = protokoll["after_rows"]

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    rows = result["data"]["lists"]
    assert result["data"]["count"] == len(rows) == len(before_rows), (result, before_rows)

    # Jede Zeile trägt die volle öffentliche Form -- Symbole und Abschnitte
    # als getrennte Felder, nicht die zusammengezählte Badge-Zahl.
    for row in rows:
        assert set(row) == {"id", "name", "symbols", "sections", "active", "is_system"}, row
        assert row["symbols"] is None or isinstance(row["symbols"], int), row
        assert row["sections"] is None or isinstance(row["sections"], int), row

    # Genau eine aktive Zeile, und sie stimmt mit `tv_watchlist_get_active_list_symbols` überein.
    active_rows = [r for r in rows if r["active"]]
    assert len(active_rows) == 1, rows
    assert get_result["ok"] is True, get_result
    assert active_rows[0]["name"] == get_result["data"]["list_name"], (active_rows, get_result)
    assert active_rows[0]["symbols"] == get_result["data"]["count"], (active_rows, get_result)

    # Der System-Eintrag ist als solcher erkennbar, keine Nutzerliste.
    for row in rows:
        assert row["is_system"] == (row["id"] in watchlist_lists.SYSTEM_LIST_IDS), row

    # Nebenwirkungsfreiheit: roh gegen einen unabhängigen zweiten Lesezugriff
    # über denselben geteilten Baustein verglichen -- aktive Liste und jede
    # Symbolzahl unverändert.
    assert after_rows is not None, "Watchlist-Inventar nach dem Aufruf nicht lesbar"
    before_sorted = sorted(before_rows, key=lambda r: str(r.get("id")))
    after_sorted = sorted(after_rows, key=lambda r: str(r.get("id")))
    assert before_sorted == after_sorted, (before_sorted, after_sorted)
